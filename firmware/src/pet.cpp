#include "pet.h"
#include "config.h"
#include "scene.h"
#include "pets_data.h"
#include "i18n.h"

// ---------------------------------------------------------------------------
// Rendering strategy
//  * Pets are 16x16 cell grids (pets_data.h, generated from pets/pets.json)
//    drawn as horizontal runs of PET_UNIT-px cells, so a pet costs a few dozen
//    fillRects. Poses (bob, lifted legs, raised arms, eye styles) are applied
//    while drawing: no per-pose bitmaps.
//  * It lives in a PET_SPR_W x PET_SPR_H sprite whose background equals the
//    screen background and whose margins exceed the max step per frame, so
//    moving the sprite overwrites its own trail: no full-screen clears.
//  * Two sprite buffers: while one is streamed to the panel by DMA the CPU
//    draws the next one into the other.
//  * Every tick builds a small Frame struct (pose + overlay phases). If it is
//    byte-identical to the last one nothing is drawn or sent, so an idle pet
//    costs a few hundred bytes of memcmp per tick.
// ---------------------------------------------------------------------------

namespace {

enum Eyes : uint8_t { EYES_OPEN, EYES_CLOSED, EYES_HAPPY, EYES_WIDE, EYES_SAD };
enum Overlay : uint16_t {
  OV_THINK = 1, OV_ALERT = 2, OV_ZZZ = 4, OV_HEARTS = 8, OV_SPARKS = 16, OV_SWEAT = 32, OV_HUNGRY = 64, OV_FOOD = 128,
};

struct Frame {
  int16_t x;
  uint16_t overlay;
  int8_t jump, bob, eyeDx, eyeDy;
  uint8_t eyes, legs, armsUp, pet;
  uint8_t thinkPh, alertPh, zzzPh, heartPh, sparkPh, sweatPh, foodPh, shimmerPh;
};

struct Pose {
  int8_t bob, eyeDx, eyeDy;
  uint8_t eyes;
  char lift;            // 'L' or 'R': that leg group is lifted (its foot cells hidden), 0 = none
  bool armsUp;
};

constexpr int U = PET_UNIT;
constexpr int LX = (PET_SPR_W - 16 * U) / 2;     // pet left edge inside sprite
constexpr int FEET = PET_SPR_H - 3;              // feet baseline inside sprite
constexpr uint32_t TICK_MS = 33;                 // ~30 fps logic

TFT_eSPI *tft;
TFT_eSprite *spr[2];
uint16_t *buf[2];
uint8_t cur = 0;
bool dmaOpen = false;
bool needClear = true;
bool force = true;

Frame last;
Mood mood = MOOD_SLEEP;
bool tired = false;
float posX = PET_X_MAX / 2, targetX = PET_X_MAX / 2;
bool hungry = false, sad = false;
bool walking = false;
uint32_t lastTick = 0, nextWalk = 0, nextBlink = 0, blinkEnd = 0;
uint32_t pokeStart = 0, pokeEnd = 0, celebrateEnd = 0, eatStart = 0, eatEnd = 0;
uint8_t petIdx = 0, topRow = 8;

// ---- catalogue pets --------------------------------------------------------
inline char cell(const PetDef &p, int x, int y) {
  return (x < 0 || x > 15 || y < 0 || y > 15) ? '.' : p.grid[y * 16 + x];
}

// The lowest L/R cell of each column is a foot: lifting a leg hides it.
inline bool isFoot(const PetDef &p, int x, int y) {
  char c = cell(p, x, y);
  return (c == 'L' || c == 'R') && cell(p, x, y + 1) != c;
}

uint16_t cellColor(const PetDef &p, const uint16_t *pal, char ch) {
  switch (ch) {
    case 'b': case 'L': case 'R': case 'e': return pal[0];   // eyes are drawn on top
    case 's': return pal[1];
    case 'h': return pal[2];
    case 'a': return pal[3];
    case 'c': return pal[4];
    default:
      for (const FixedColor &f : PET_FIXED)
        if (f.code == ch) return f.c;
      return pal[0];
  }
}

uint16_t hueRotate(uint16_t c, int deg) {     // CSS hue-rotate matrix
  float r = ((c >> 11) & 31) / 31.f, g = ((c >> 5) & 63) / 63.f, b = (c & 31) / 31.f;
  float a = deg * PI / 180, cs = cosf(a), sn = sinf(a);
  float nr = r * (.213f + cs * .787f - sn * .213f) + g * (.715f - cs * .715f - sn * .715f) + b * (.072f - cs * .072f + sn * .928f);
  float ng = r * (.213f - cs * .213f + sn * .143f) + g * (.715f + cs * .285f + sn * .140f) + b * (.072f - cs * .072f - sn * .283f);
  float nb = r * (.213f - cs * .213f - sn * .787f) + g * (.715f - cs * .715f + sn * .715f) + b * (.072f + cs * .928f + sn * .072f);
  auto q = [](float v, int m) { return (int)(constrain(v, 0.f, 1.f) * m + .5f); };
  return (q(nr, 31) << 11) | (q(ng, 63) << 5) | q(nb, 31);
}

void drawEyeCell(TFT_eSPI &g, int px, int py, int u, uint8_t style, bool top, bool bottom) {
  auto k = [u](int n) { return max(1, n * u / 8); };
  switch (style) {
    case EYES_CLOSED:
      if (bottom) g.fillRect(px - k(1), py + k(4), u + k(2), k(3), C_EYE);
      break;
    case EYES_HAPPY:   // ^
      if (bottom) {
        g.fillRect(px - k(1), py + k(5), k(3), k(3), C_EYE);
        g.fillRect(px + k(1), py + k(2), k(6), k(3), C_EYE);
        g.fillRect(px + k(6), py + k(5), k(3), k(3), C_EYE);
      }
      break;
    case EYES_SAD:     // heavy lids
      if (bottom) g.fillRect(px, py + k(3), u, u - k(3), C_EYE);
      break;
    case EYES_WIDE:
      g.fillRect(px, py, u, u, C_EYE);
      if (top) g.fillRect(px + k(1), py + k(1), k(3), k(3), C_WHITE);
      break;
    default:
      g.fillRect(px, py, u, u, C_EYE);
      break;
  }
}

// Draws pet `p` with its top-left cell at (ox, oy). `mono` != 0 paints a silhouette.
void drawGrid(TFT_eSPI &g, const PetDef &p, const uint16_t *pal, int ox, int oy, int u, const Pose &ps,
              uint16_t mono = 0) {
  const bool arms = ps.armsUp && (p.flags & PF_ARMS);
  const int armLift = u * 3 / 4;
  for (int y = 0; y < 16; y++) {
    int x = 0;
    while (x < 16) {
      char ch = cell(p, x, y);
      if (ch == '.' || (ps.lift && ch == ps.lift && isFoot(p, x, y))) { x++; continue; }
      const bool leg = ch == 'L' || ch == 'R';
      const bool arm = arms && !leg && (x < 2 || x > 13);
      const uint16_t c = mono ? mono : cellColor(p, pal, ch);
      int x1 = x + 1;   // extend the run while the cells look the same
      while (x1 < 16) {
        char c2 = cell(p, x1, y);
        if (c2 == '.' || (ps.lift && c2 == ps.lift && isFoot(p, x1, y))) break;
        bool leg2 = c2 == 'L' || c2 == 'R';
        bool arm2 = arms && !leg2 && (x1 < 2 || x1 > 13);
        if (leg2 != leg || arm2 != arm || (mono ? mono : cellColor(p, pal, c2)) != c) break;
        x1++;
      }
      int top = oy + y * u - (leg ? 0 : ps.bob) - (arm ? armLift : 0);
      g.fillRect(ox + x * u, top, (x1 - x) * u, u, c);
      x = x1;
    }
  }
  if (mono) return;
  for (int y = 0; y < 16; y++)
    for (int x = 0; x < 16; x++)
      if (cell(p, x, y) == 'e')
        drawEyeCell(g, ox + x * u + ps.eyeDx, oy + y * u - ps.bob + ps.eyeDy, u, ps.eyes,
                    cell(p, x, y - 1) != 'e', cell(p, x, y + 1) != 'e');
}

const uint8_t HEART[6] = {0b0110110, 0b1111111, 0b1111111, 0b0111110, 0b0011100, 0b0001000};

inline uint8_t tri(uint32_t t, uint32_t period, uint8_t height) {   // 0..height..0
  uint32_t p = t % period, h = period / 2;
  return (uint8_t)((p < h ? p : period - p) * height / h);
}

void drawHeart(TFT_eSprite &s, int x, int y, int k, uint16_t c) {
  for (int r = 0; r < 6; r++)
    for (int b = 0; b < 7; b++)
      if (HEART[r] & (1 << (6 - b))) s.fillRect(x + b * k, y + r * k, k, k, c);
}

void drawSpark(TFT_eSprite &s, int x, int y, uint16_t c) {
  s.fillRect(x - 1, y - 5, 3, 11, c);
  s.fillRect(x - 5, y - 1, 11, 3, c);
}

void drawEye(TFT_eSprite &s, int x, int y, uint8_t style) {
  switch (style) {
    case EYES_CLOSED: s.fillRect(x - 1, y + 10, U + 2, 4, C_EYE); break;
    case EYES_HAPPY:  // ^
      s.fillRect(x - 2, y + 9, 4, 5, C_EYE);
      s.fillRect(x + 1, y + 5, 6, 5, C_EYE);
      s.fillRect(x + 6, y + 9, 4, 5, C_EYE);
      break;
    case EYES_WIDE:
      s.fillRect(x - 1, y - 3, U + 2, 2 * U + 4, C_EYE);
      s.fillRect(x + 1, y - 1, 3, 3, C_WHITE);
      break;
    default: s.fillRect(x, y, U, 2 * U, C_EYE); break;
  }
}

void render(TFT_eSprite &s, const Frame &f) {
  sceneDraw(s, -f.x, -PET_SPR_Y);     // the backdrop slice behind the sprite

  const PetDef &p = PETS[f.pet];
  uint16_t pal[5];
  memcpy(pal, p.pal, sizeof pal);
  if (p.flags & PF_SHIMMER)
    for (int i = 0; i < 3; i++) pal[i] = hueRotate(pal[i], f.shimmerPh * 15);
  Pose ps = {f.bob, f.eyeDx, f.eyeDy, f.eyes, f.legs == 1 ? 'L' : f.legs == 2 ? 'R' : (char)0, (bool)f.armsUp};
  const int oy = FEET - 16 * U - f.jump;
  // legs stay on the ground while the body bobs: draw them stretched first
  if (f.bob)
    for (int y = 0; y < 16; y++)
      for (int x = 0; x < 16; x++) {
        char ch = cell(p, x, y);
        if ((ch == 'L' || ch == 'R') && cell(p, x, y - 1) != ch && !(ps.lift == ch && isFoot(p, x, y)))
          s.fillRect(LX + x * U, oy + y * U - f.bob, U, f.bob, pal[0]);
      }
  drawGrid(s, p, pal, LX, oy, U, ps);
  const int bodyTop = oy + topRow * U - f.bob;

  // ---- overlays ----
  if (f.overlay & OV_THINK) {
    s.fillEllipse(142, 22, 28, 18, C_CREAM);
    s.fillCircle(118, 50, 5, C_CREAM);
    s.fillCircle(108, 58, 3, C_CREAM);
    for (int i = 0; i < 3; i++)
      if (i < f.thinkPh) s.fillCircle(130 + i * 12, 22, 3, C_EYE);
  }
  if (f.overlay & OV_ALERT) {
    int ay = 4 + (f.alertPh ? 3 : 0) - f.jump / 2;
    s.fillRoundRect(LX + 8 * U - 4, ay, 9, 22, 3, C_RED);
    s.fillRoundRect(LX + 8 * U - 4, ay + 26, 9, 9, 3, C_RED);
  }
  if (f.overlay & OV_ZZZ) {
    s.setTextColor(sceneInk());
    if (f.zzzPh >= 1) s.drawString("z", 126, 40, 2);
    if (f.zzzPh >= 2) s.drawString("z", 140, 24, 2);
    if (f.zzzPh >= 3) s.drawString("Z", 152, 2, 4);
  }
  if (f.overlay & OV_HEARTS) {
    for (int i = 0; i < 3; i++) {
      int y = 44 - ((f.heartPh * 3 + i * 17) % 48);
      drawHeart(s, 18 + i * 56, y, 3, i == 1 ? C_RED : C_PINK);
    }
  }
  if (f.overlay & OV_SPARKS) {
    static const int16_t sp[4][2] = {{10, 34}, {164, 44}, {14, 92}, {162, 100}};
    for (int i = 0; i < 4; i++)
      if (((f.sparkPh + i) & 1) == 0) drawSpark(s, sp[i][0], sp[i][1], C_YELLOW);
  }
  if (f.overlay & OV_HUNGRY) {        // thought bubble with a drumstick
    s.fillEllipse(146, 22, 22, 17, C_CREAM);
    s.fillCircle(120, 46, 4, C_CREAM);
    s.fillCircle(111, 54, 2, C_CREAM);
    int dx = (f.foodPh & 1) ? 1 : 0;
    s.fillEllipse(140 + dx, 20, 9, 7, 0xA2A6);
    s.fillEllipse(138 + dx, 18, 5, 3, 0xCB8A);
    s.fillRect(148 + dx, 22, 9, 4, C_WHITE);
    s.fillCircle(157 + dx, 21, 3, C_WHITE);
    s.fillCircle(157 + dx, 26, 3, C_WHITE);
  }
  if (f.overlay & OV_FOOD) {          // a cookie that loses bites
    int cx = LX + 15 * U, cy = FEET - 5 * U - f.jump;
    int r = 11 - 3 * min<int>(f.foodPh, 3);    // shrinks with every chomp
    if (r > 1) {
      s.fillCircle(cx, cy, r, 0xCC27);
      s.fillCircle(cx - r / 3, cy - r / 4, max(1, r / 5), 0x6A02);
      s.fillCircle(cx + r / 3, cy + r / 3, max(1, r / 5), 0x6A02);
    }
    for (int i = 0; i < f.foodPh; i++)         // crumbs
      s.fillRect(cx - 6 + i * 5, cy + 8 + ((i * 7 + f.foodPh * 5) % 14), 3, 3, 0xCC27);
  }
  if (f.overlay & OV_SWEAT) {
    int x = LX + 15 * U + 2, y = bodyTop + 2 + f.sweatPh * 2;
    s.fillTriangle(x - 4, y, x + 4, y, x, y - 8, C_BLUE);
    s.fillCircle(x, y + 1, 4, C_BLUE);
  }
}

void closeDma() {
#if PET_DMA
  if (dmaOpen) {
    tft->dmaWait();
    tft->endWrite();
    dmaOpen = false;
  }
#endif
}

void push(int x) {
  closeDma();
#if PET_DMA
  tft->startWrite();
  tft->pushImageDMA(x, PET_SPR_Y, PET_SPR_W, PET_SPR_H, buf[cur]);
  dmaOpen = true;
#else
  spr[cur]->pushSprite(x, PET_SPR_Y);
#endif
  cur ^= 1;
}

Frame compute(uint32_t t) {
  Frame f;
  memset(&f, 0, sizeof f);
  const bool celebrating = t < celebrateEnd;
  const bool poked = t < pokeEnd;
  const bool eating = t < eatEnd;
  const float slow = (tired || sad) ? 0.5f : 1.0f;
  f.pet = petIdx;
  if (PETS[petIdx].flags & PF_SHIMMER) f.shimmerPh = (t / 90) % 24;

  // movement
  if (mood == MOOD_WORKING) {
    if (!walking) {
      targetX = posX < PET_X_MAX / 2 ? random(PET_X_MAX * 2 / 3, PET_X_MAX) : random(0, PET_X_MAX / 3);
      walking = true;
    }
  } else if (mood == MOOD_IDLE || mood == MOOD_DONE) {
    if (!walking && t > nextWalk && !poked && !celebrating && !eating) {
      targetX = random(0, PET_X_MAX);
      walking = true;
    }
    if (eating) walking = false;
  } else {
    walking = false;
  }
  int dir = 0;
  if (walking) {
    float speed = (mood == MOOD_WORKING ? 2.6f : 1.2f) * slow;
    float dx = targetX - posX;
    dir = dx > 0 ? 1 : -1;
    if (fabsf(dx) <= speed) {
      posX = targetX;
      walking = false;
      nextWalk = t + (sad ? random(12000, 30000) : random(4000, 12000));
    } else {
      posX += dir * speed;
    }
  }
  f.x = (int16_t)posX;

  if (walking) {
    f.legs = 1 + ((t / (mood == MOOD_WORKING ? 90 : 160)) & 1);
    f.eyeDx = dir * 2;
  }

  switch (mood) {
    case MOOD_SLEEP:
      f.eyes = EYES_CLOSED;
      f.bob = ((t / 1400) & 1) ? 2 : 0;
      f.overlay |= OV_ZZZ;
      f.zzzPh = (t / 500) % 4;
      break;
    case MOOD_THINKING:
      f.eyeDy = -3;
      f.eyeDx = 2;
      f.bob = ((t / 900) & 1) ? 2 : 0;
      f.overlay |= OV_THINK;
      f.thinkPh = (t / 350) % 4;
      break;
    case MOOD_WAITING:
      f.eyes = EYES_WIDE;
      f.jump = tri(t, 700, 12);
      f.armsUp = f.jump > 6;
      f.overlay |= OV_ALERT;
      f.alertPh = (t / 350) & 1;
      break;
    case MOOD_WORKING:
      f.bob = ((t / 180) & 1) ? 2 : 0;
      f.overlay |= OV_SPARKS;
      f.sparkPh = (t / 200) & 1;
      break;
    default:
      if (!walking) f.bob = ((t / (sad ? 1600 : 800)) & 1) ? 2 : 0;
      if (sad) f.eyes = EYES_SAD;
      if (hungry && !poked && !eating) {
        f.overlay |= OV_HUNGRY;
        f.foodPh = (t / 300) & 1;
      }
      break;
  }

  // blinking (not while asleep / alarmed)
  if (mood != MOOD_SLEEP && mood != MOOD_WAITING) {
    if (t > nextBlink) {
      blinkEnd = t + 130;
      nextBlink = t + random(2000, 6000);
    }
    if (t < blinkEnd) f.eyes = EYES_CLOSED;
  }

  if (celebrating) {
    f.eyes = EYES_HAPPY;
    f.jump = tri(t, 500, 14);
    f.armsUp = 1;
    f.overlay |= OV_SPARKS;
    f.sparkPh = (t / 150) & 1;
  }
  if (poked) {
    f.eyes = EYES_HAPPY;
    f.armsUp = 1;
    f.overlay = (f.overlay & ~(OV_ZZZ | OV_THINK)) | OV_HEARTS;
    f.heartPh = (uint8_t)((t - pokeStart) / 40);
    if (t - pokeStart < 400) f.jump = tri(t - pokeStart, 400, 10);
  }
  if (eating) {
    f.eyes = EYES_HAPPY;
    f.overlay = (f.overlay & ~(OV_ZZZ | OV_THINK | OV_HUNGRY)) | OV_FOOD;
    f.foodPh = (uint8_t)((t - eatStart) / 400);
    f.bob = ((t / 150) & 1) ? 3 : 0;
  }
  if (tired && mood != MOOD_SLEEP) {
    f.overlay |= OV_SWEAT;
    f.sweatPh = (t / 120) % 8;
  }
  return f;
}

}  // namespace

void petInit(TFT_eSPI *t) {
  tft = t;
  for (int i = 0; i < 2; i++) {
    spr[i] = new TFT_eSprite(tft);
    spr[i]->setColorDepth(16);
    buf[i] = (uint16_t *)spr[i]->createSprite(PET_SPR_W, PET_SPR_H);
    spr[i]->setTextDatum(TL_DATUM);
  }
#if PET_DMA
  tft->initDMA();
#endif
  randomSeed(esp_random());
  memset(&last, 0, sizeof last);
  petSetPet(0);
}

void petSetMood(Mood m) {
  if (m == mood) return;
  if (m == MOOD_DONE) celebrateEnd = millis() + 2500;
  mood = m;
  if (m != MOOD_WORKING) walking = false;
  nextWalk = millis() + 1500;
}

void petSetTired(bool t) { tired = t; }

void petSetNeeds(bool h, bool s) {
  hungry = h;
  sad = s;
}

void petSetPet(int i) {
  if (i < 0 || i >= PET_COUNT) i = 0;
  petIdx = i;
  topRow = 15;
  for (int y = 0; y < 16 && topRow == 15; y++)
    for (int x = 0; x < 16; x++)
      if (cell(PETS[i], x, y) != '.') { topRow = y; break; }
  force = true;
}

void petEat() {
  eatStart = millis();
  eatEnd = eatStart + 1700;
}

int petCount() { return PET_COUNT; }
const char *petName(int i) { return i18nLang() == LANG_ES ? PETS[i].nameEs : PETS[i].name; }
int petTier(int i) { return PETS[i].tier; }
const char *petTierName(int t) { return tierName(t); }

uint16_t petTierColor(int t) {
  static const uint16_t C[TIER_COUNT] = {0xB5B5, 0x4C7B, 0x8B5A, 0xE547, 0xE289};
  return C[constrain(t, 0, TIER_COUNT - 1)];
}

void petDrawPortrait(TFT_eSPI &g, int i, int x, int y, int unit, bool silhouette, uint16_t silColor) {
  Pose ps = {0, 0, 0, EYES_OPEN, 0, false};
  drawGrid(g, PETS[i], PETS[i].pal, x, y, unit, ps, silhouette ? silColor : 0);
}

void petPoke() {
  pokeStart = millis();
  pokeEnd = pokeStart + 2500;
}

bool petHit(int x, int y) {
  return x >= last.x + LX && x <= last.x + LX + 16 * U && y >= PET_SPR_Y + 40 && y <= STATUS_Y;
}

void petInvalidate() {
  needClear = true;
  force = true;
}

void petFlush() { closeDma(); }

void petUpdate(bool visible) {
  uint32_t t = millis();
  if (t - lastTick < TICK_MS) return;
  lastTick = t;

  Frame f = compute(t);          // behaviour runs even off-screen
  if (!visible) return;

  if (sceneThemeChanged()) needClear = force = true;
  if (!needClear) {
    Rect dirty[4];
    int n = sceneTick(t, dirty);   // drifting clouds, twinkling stars
    for (int i = 0; i < n; i++) {
      const Rect &r = dirty[i];
      closeDma();
      sceneDrawRegion(*tft, r);
      if (r.x < last.x + PET_SPR_W && r.x + r.w > last.x && r.y + r.h > PET_SPR_Y) force = true;
    }
  }
  if (!force && memcmp(&f, &last, sizeof f) == 0) return;

  render(*spr[cur], f);          // draw while the previous DMA may still run
  if (needClear) {
    closeDma();
    sceneDrawRegion(*tft, {0, STAGE_Y0, SCR_W, STAGE_Y1 - STAGE_Y0});
    needClear = false;
  }
  push(f.x);
  last = f;
  force = false;
}
