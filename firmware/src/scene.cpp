#include "scene.h"
#include "config.h"

namespace {

struct Key {
  int16_t minute;
  uint32_t top, bottom, ground;  // RGB888
  uint8_t day;                   // 0 = night .. 255 = full day (clouds, stars, ink)
  uint8_t light;                 // backlight
};

// Keyframes over the day; colours are interpolated between them.
const Key KEYS[] = {
    {0, 0x0B1026, 0x1C2552, 0x151B2E, 0, 45},
    {330, 0x0B1026, 0x1C2552, 0x151B2E, 0, 45},
    {420, 0x3A4E8C, 0xF2A07B, 0x3B4A3A, 120, 150},   // dawn
    {510, 0x3F86D6, 0xA9D4F5, 0x4F8F3F, 255, 255},   // day
    {1050, 0x3F86D6, 0xA9D4F5, 0x4F8F3F, 255, 255},
    {1140, 0x2E2A5C, 0xF08A5D, 0x3F3D3A, 110, 170},  // dusk
    {1230, 0x0B1026, 0x1C2552, 0x151B2E, 0, 55},
    {1440, 0x0B1026, 0x1C2552, 0x151B2E, 0, 45},
};

constexpr int N_STARS = 26;
constexpr int N_CLOUDS = 3;

struct Star { int16_t x, y; uint8_t bright; };
struct Cloud { int16_t base, y; uint8_t size, speed; int16_t x; };

Star stars[N_STARS];
Cloud clouds[N_CLOUDS] = {{30, 44, 3, 4, 0}, {190, 62, 2, 6, 0}, {300, 36, 2, 5, 0}};

uint32_t skyTop, skyBottom, ground;
uint8_t dayness = 255, light = 255;
int minuteStep = -1;
bool themeChanged = true;
int16_t bodyX = -100, bodyY = 0;     // sun or moon centre
bool isSun = true;
uint32_t lastTwinkle = 0;
int poops = 0;
const int16_t POOP_X[3] = {40, 284, 160};

void drawPoop(TFT_eSPI &g, int x, int y) {   // (x, y) = bottom centre
  const uint16_t c = 0x8A87, d = 0x6185, l = 0xB409;
  g.fillRoundRect(x - 11, y - 7, 22, 7, 3, c);
  g.fillRoundRect(x - 8, y - 12, 16, 6, 3, c);
  g.fillRoundRect(x - 5, y - 16, 10, 5, 2, c);
  g.fillTriangle(x - 2, y - 16, x + 3, y - 16, x + 1, y - 20, c);
  g.drawFastHLine(x - 9, y - 7, 15, d);
  g.drawFastHLine(x - 6, y - 12, 10, d);
  g.fillRect(x - 6, y - 10, 2, 2, l);
  g.fillRect(x - 8, y - 5, 3, 2, l);
}

inline uint16_t c565(uint32_t c) {
  return ((c >> 8) & 0xF800) | ((c >> 5) & 0x07E0) | ((c & 0xFF) >> 3);
}

uint32_t mix(uint32_t a, uint32_t b, int t /*0..255*/) {
  uint32_t r = (((a >> 16) & 0xFF) * (255 - t) + ((b >> 16) & 0xFF) * t) / 255;
  uint32_t g = (((a >> 8) & 0xFF) * (255 - t) + ((b >> 8) & 0xFF) * t) / 255;
  uint32_t bl = ((a & 0xFF) * (255 - t) + (b & 0xFF) * t) / 255;
  return (r << 16) | (g << 8) | bl;
}

uint32_t skyAt(int y) {
  int t = (y - STAGE_Y0) * 255 / (GROUND_Y - STAGE_Y0);
  return mix(skyTop, skyBottom, constrain(t, 0, 255));
}

void initStars() {
  uint32_t seed = 0x2545F491;
  for (int i = 0; i < N_STARS; i++) {
    seed = seed * 1103515245 + 12345;
    stars[i].x = (seed >> 8) % SCR_W;
    seed = seed * 1103515245 + 12345;
    stars[i].y = STAGE_Y0 + 4 + (seed >> 8) % 100;
    stars[i].bright = (seed >> 20) & 1;
  }
}

void drawCloud(TFT_eSPI &g, int x, int y, int k, uint16_t c) {
  g.fillCircle(x + 6 * k, y, 6 * k, c);
  g.fillCircle(x + 13 * k, y - 3 * k, 7 * k, c);
  g.fillCircle(x + 20 * k, y + 1 * k, 5 * k, c);
  g.fillRoundRect(x, y, 26 * k, 6 * k, 3 * k, c);
}

Rect cloudRect(const Cloud &c) {
  int k = c.size;
  return {(int16_t)(c.x - 2), (int16_t)(c.y - 11 * k), (int16_t)(26 * k + 4), (int16_t)(18 * k)};
}

}  // namespace

void sceneSetClock(int minute) {
  if (stars[0].x == 0 && stars[0].y == 0) initStars();
  minute = ((minute % 1440) + 1440) % 1440;
  int step = minute / 10;
  if (step == minuteStep) return;
  minuteStep = step;
  int m = step * 10;

  int i = 0;
  while (KEYS[i + 1].minute < m) i++;
  const Key &a = KEYS[i], &b = KEYS[i + 1];
  int t = (m - a.minute) * 255 / max(1, b.minute - a.minute);
  skyTop = mix(a.top, b.top, t);
  skyBottom = mix(a.bottom, b.bottom, t);
  ground = mix(a.ground, b.ground, t);
  dayness = a.day + (b.day - a.day) * t / 255;
  light = a.light + (b.light - a.light) * t / 255;

  // Sun from 06:30 to 19:30, moon the rest of the night, both on an arc.
  const int rise = 390, set = 1170;
  float p;
  isSun = m >= rise && m <= set;
  if (isSun) p = float(m - rise) / (set - rise);
  else p = float((m - set + 1440) % 1440) / (1440 - (set - rise));
  bodyX = 24 + p * (SCR_W - 48);
  bodyY = 84 - sinf(p * PI) * 50;
  themeChanged = true;
}

bool sceneThemeChanged() {
  bool c = themeChanged;
  themeChanged = false;
  return c;
}

void sceneDraw(TFT_eSPI &g, int ox, int oy) {
  // Sky gradient in 2-px bands (visually smooth, half the calls).
  for (int y = STAGE_Y0; y < GROUND_Y; y += 2) g.fillRect(ox, y + oy, SCR_W, 2, c565(skyAt(y)));

  // Stars fade in as the day fades out.
  if (dayness < 140) {
    uint32_t dim = mix(0x8890B0, skyAt(80), dayness * 255 / 140);
    uint32_t bright = mix(0xFFFFFF, skyAt(80), dayness * 255 / 140);
    for (const Star &s : stars) {
      g.fillRect(s.x + ox, s.y + oy, 2, 2, c565(s.bright ? bright : dim));
      if (s.bright) {
        g.drawPixel(s.x + ox - 1, s.y + oy, c565(dim));
        g.drawPixel(s.x + ox + 2, s.y + oy + 1, c565(dim));
      }
    }
  }

  // Sun with a glow, or a crescent moon.
  int bx = bodyX + ox, by = bodyY + oy;
  if (isSun) {
    g.fillCircle(bx, by, 17, c565(mix(skyAt(bodyY), 0xFFE08A, 90)));
    g.fillCircle(bx, by, 12, c565(0xFFD34D));
  } else {
    g.fillCircle(bx, by, 11, c565(0xF2EED8));
    g.fillCircle(bx + 6, by - 4, 10, c565(skyAt(bodyY - 4)));
  }

  // Clouds: bright by day, faint by night.
  uint16_t cc = c565(mix(skyTop, 0xF4F6FA, 60 + dayness * 170 / 255));
  for (const Cloud &c : clouds) drawCloud(g, c.x + ox, c.y + oy, c.size, cc);

  // Ground with a few tufts.
  uint16_t gc = c565(ground), gd = c565(mix(ground, 0x000000, 70));
  g.fillRect(ox, GROUND_Y + oy, SCR_W, STAGE_Y1 - GROUND_Y, gc);
  for (int x = 6; x < SCR_W; x += 23) g.fillRect(x + ox, GROUND_Y - 2 + oy, 3, 2, gd);

  for (int i = 0; i < poops; i++) drawPoop(g, POOP_X[i] + ox, GROUND_Y + 3 + oy);
}

void sceneSetPoops(int n) {
  n = constrain(n, 0, 3);
  if (n == poops) return;
  poops = n;
  themeChanged = true;           // full stage redraw (rare)
}

int scenePoopAt(int x, int y) {
  if (y < GROUND_Y - 34 || y > STAGE_Y1 + 4) return -1;
  for (int i = poops - 1; i >= 0; i--)
    if (abs(x - POOP_X[i]) <= 24) return i;
  return -1;
}

void sceneDrawRegion(TFT_eSPI &tft, const Rect &r) {
  // Clouds and the sun can reach above the stage: never paint over the top bar
  // or the status line.
  int y0 = max<int>(r.y, STAGE_Y0), y1 = min<int>(r.y + r.h, STAGE_Y1);
  if (y1 <= y0 || r.w <= 0) return;
  tft.setViewport(r.x, y0, r.w, y1 - y0, false);
  sceneDraw(tft, 0, 0);
  tft.resetViewport();
}

int sceneTick(uint32_t ms, Rect *out) {
  int n = 0;
  uint32_t sec = ms / 1000;
  for (Cloud &c : clouds) {
    int span = SCR_W + 90;
    int nx = (int)((c.base + sec / c.speed) % span) - 80;
    if (nx != c.x) {
      Rect before = cloudRect(c);
      c.x = nx;
      Rect after = cloudRect(c);
      if (n < 4) {
        int x0 = min(before.x, after.x), x1 = max(before.x + before.w, after.x + after.w);
        out[n++] = {(int16_t)x0, after.y, (int16_t)(x1 - x0), after.h};
      }
    }
  }
  if (dayness < 140 && ms - lastTwinkle > 450 && n < 4) {
    lastTwinkle = ms;
    Star &s = stars[random(N_STARS)];
    s.bright ^= 1;
    out[n++] = {(int16_t)(s.x - 1), s.y, 4, 2};
  }
  return n;
}

uint8_t sceneBacklight() { return light; }

uint16_t sceneInk() { return dayness > 128 ? C_EYE : C_CREAM; }
