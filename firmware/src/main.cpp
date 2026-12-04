// ClaudeGotchi — a Claude Code desk pet for the ESP32 "Cheap Yellow Display".
// The PC-side bridge streams state over USB serial; this firmware only draws.

#include <Arduino.h>
#include <SPI.h>
#include <TFT_eSPI.h>
#include <XPT2046_Touchscreen.h>
#include <Preferences.h>

#include "config.h"
#include "i18n.h"
#include "link.h"
#include "pet.h"
#include "scene.h"
#include "state.h"
#include "ui.h"

AppState S;

static TFT_eSPI tft;
static SPIClass touchSpi(VSPI);
static XPT2046_Touchscreen ts(TOUCH_CS, TOUCH_IRQ);

static constexpr int BL_CH = 3, SPK_CH = 4;
static uint32_t lastTouch = 0, beepUntil = 0, ledBlueUntil = 0, ledGreenUntil = 0;
static bool touching = false;
static Mood shownMood = MOOD_SLEEP;
static uint32_t ateSeen = 0;
static bool gameSeen = false;
static const uint16_t *tune = nullptr;
static uint8_t tuneLen = 0, tuneStep = 0;
static uint32_t tuneNext = 0;
static uint8_t backlight = 0;
static Preferences prefs;
static bool inverted = true;
static uint32_t pressStart = 0, releaseAt = 0;
static bool longDone = false, wasDim = false;
static int startX, startY, lastX, lastY;
static int calXMin = TOUCH_X_MIN, calXMax = TOUCH_X_MAX, calYMin = TOUCH_Y_MIN, calYMax = TOUCH_Y_MAX;

static void setBacklight(uint8_t v) {
  if (v != backlight) ledcWrite(BL_CH, v);
  backlight = v;
}

static void beep(uint16_t freq, uint16_t ms) {
  ledcWriteTone(SPK_CH, freq);
  beepUntil = millis() + ms;
}

// Tiny non-blocking jingles: pairs of (frequency, ms).
static const uint16_t TUNE_CLEAN[] = {1800, 50, 2400, 70};
static const uint16_t TUNE_COMMON[] = {1200, 70, 1600, 90};
static const uint16_t TUNE_RARE[] = {1200, 70, 1600, 70, 2000, 110};
static const uint16_t TUNE_EPIC[] = {1047, 80, 1319, 80, 1568, 80, 2093, 160};
static const uint16_t TUNE_LEGEND[] = {1047, 70, 1319, 70, 1568, 70, 2093, 70, 1568, 70, 2093, 70, 2637, 220};

static void play(const uint16_t *t, uint8_t pairs) {
  tune = t;
  tuneLen = pairs;
  tuneStep = 0;
  tuneNext = 0;
}

static void tuneTick() {
  if (!tune || millis() < tuneNext) return;
  if (tuneStep >= tuneLen) { tune = nullptr; return; }
  beep(tune[tuneStep * 2], tune[tuneStep * 2 + 1]);
  tuneNext = millis() + tune[tuneStep * 2 + 1] + 25;
  tuneStep++;
}

static void setLed(bool r, bool g, bool b) {   // active LOW
  digitalWrite(PIN_LED_R, !r);
  digitalWrite(PIN_LED_G, !g);
  digitalWrite(PIN_LED_B, !b);
}

// Raw touch point averaged over several samples while the finger stays down.
static bool rawPoint(int &rx, int &ry) {
  long sx = 0, sy = 0;
  int n = 0;
  for (int i = 0; i < 8; i++) {
    if (!ts.touched()) break;
    TS_Point p = ts.getPoint();
    sx += p.x;
    sy += p.y;
    n++;
    delay(4);
  }
  if (n < 4) return false;
  rx = sx / n;
  ry = sy / n;
  return true;
}

// Two-point calibration: tap the crosses near opposite corners.
static void calibrate() {
  petFlush();
  const int px[2] = {20, SCR_W - 20}, py[2] = {20, SCR_H - 20};
  int rx[2], ry[2];
  for (int i = 0; i < 2; i++) {
    tft.fillScreen(C_BG);
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(C_CREAM, C_BG);
    tft.drawString(T(S_CALIBRATE), SCR_W / 2, SCR_H / 2, 2);
    tft.drawFastHLine(px[i] - 12, py[i], 25, C_CLAUDE);
    tft.drawFastVLine(px[i], py[i] - 12, 25, C_CLAUDE);
    tft.drawCircle(px[i], py[i], 6, C_CLAUDE);
    while (ts.touched()) delay(10);              // wait for release
    delay(200);
    while (!(ts.tirqTouched() && ts.touched() && rawPoint(rx[i], ry[i]))) delay(10);
    beep(1500, 40);
    while (ts.touched()) delay(10);
    delay(100);
  }
  // extend the measured span out to the screen edges
  float kx = float(rx[1] - rx[0]) / (px[1] - px[0]), ky = float(ry[1] - ry[0]) / (py[1] - py[0]);
  calXMin = rx[0] - kx * px[0];
  calXMax = rx[1] + kx * (SCR_W - px[1]);
  calYMin = ry[0] - ky * py[0];
  calYMax = ry[1] + ky * (SCR_H - py[1]);
  prefs.putInt("cx0", calXMin);
  prefs.putInt("cx1", calXMax);
  prefs.putInt("cy0", calYMin);
  prefs.putInt("cy1", calYMax);
  uiRedraw();
}

static void toPoint(int rx, int ry, int &x, int &y) {
  x = constrain(map(rx, calXMin, calXMax, 0, SCR_W), 0, SCR_W - 1);
  y = constrain(map(ry, calYMin, calYMax, 0, SCR_H), 0, SCR_H - 1);
}

// Gestures: tap (acts on release), horizontal swipe (changes tab),
// 3 s hold on the top bar (panel inversion) or on the tab bar (calibration).
static void handleTouch() {
  uint32_t ms = millis();
  bool down = ts.tirqTouched() && ts.touched();
  int rx, ry, x, y;
  if (down) releaseAt = 0;

  if (down && !touching) {
    if (!rawPoint(rx, ry)) return;
    toPoint(rx, ry, x, y);
    touching = true;
    startX = lastX = x;
    startY = lastY = y;
    pressStart = ms;
    longDone = false;
    wasDim = backlight < 40;
    lastTouch = ms;
    return;
  }
  if (down && touching) {
    lastTouch = ms;
    if (rawPoint(rx, ry)) {
      toPoint(rx, ry, x, y);
      lastX = x;
      lastY = y;
    }
    bool still = abs(lastX - startX) < 25 && abs(lastY - startY) < 25;
    if (!longDone && still && ms - pressStart > 3000) {
      longDone = true;
      if (startY < TOPBAR_H) {
        inverted = !inverted;
        tft.invertDisplay(inverted);
        prefs.putBool("inv", inverted);
        beep(1200, 60);
      } else if (startY >= TABBAR_Y - 12) {
        beep(1200, 60);
        calibrate();
        touching = false;
      }
    }
    return;
  }
  if (!down && touching) {                       // debounce the release by 40 ms
    if (!releaseAt) { releaseAt = ms; return; }
    if (ms - releaseAt < 40) return;
    touching = false;
    releaseAt = 0;
    if (longDone || wasDim) return;              // a tap on a dim screen only wakes it
    int dx = lastX - startX, dy = lastY - startY;
    if (abs(dx) > 45 && abs(dx) > 2 * abs(dy)) uiSwipe(dx < 0 ? 1 : -1);
    else uiTouch(startX, startY);
  }
}

static void reactToState() {
  Mood m = S.linked ? S.activity.mood : MOOD_SLEEP;
  if (m != shownMood) {
    if (m == MOOD_WAITING) {
      beep(1760, 90);
      if (uiScreen() != SCR_PET) uiShow(SCR_PET);
    }
    if (m == MOOD_DONE) ledGreenUntil = millis() + 1500;
    shownMood = m;
    petSetMood(m);
    lastTouch = millis();                     // activity keeps the screen bright
  }
  petSetTired(S.usage.valid && S.usage.h5 >= 90);

  if (S.dirty & D_GAME) {
    const GameState &g = S.game;
    petSetPet(g.active);
    sceneSetPoops(g.poops);
    petSetNeeds(g.hunger < 25, g.happy < 25);
    if (gameSeen && g.ate > ateSeen) petEat();
    ateSeen = g.ate;
    gameSeen = true;
  }
  if (S.sfx) {
    switch (S.sfx) {
      case 100: play(TUNE_CLEAN, 2); break;
      case 1: play(TUNE_COMMON, 2); break;
      case 2: play(TUNE_RARE, 3); break;
      case 3: play(TUNE_EPIC, 4); ledGreenUntil = millis() + 2000; break;
      default: play(TUNE_LEGEND, 7); ledGreenUntil = millis() + 3000; ledBlueUntil = millis() + 3000; break;
    }
    S.sfx = 0;
  }

  if (S.newCodeId) {
    S.newCodeId = 0;
    uiShow(SCR_CODES);
    beep(2200, 70);
    ledBlueUntil = millis() + 10000;
    lastTouch = millis();
  }
}

static void housekeeping() {
  uint32_t ms = millis();
  if (beepUntil && ms > beepUntil) { ledcWriteTone(SPK_CH, 0); beepUntil = 0; }
  tuneTick();

  bool waiting = shownMood == MOOD_WAITING;
  bool blink = (ms / 400) & 1;
  setLed(waiting && blink, ms < ledGreenUntil, !waiting && ms < ledBlueUntil && blink);

  // Backlight follows the time of day; touching or Claude needing you lights it
  // up for 30 s, and it dims almost off when asleep and untouched for 5 min.
  if (S.now()) sceneSetClock((int)(((S.now() + S.tzOffset) / 60) % 1440));
  uint8_t base = S.now() ? sceneBacklight() : 255;
  uint8_t target = base;
  if (ms - lastTouch < 30000 || waiting) target = max<uint8_t>(base, 220);
  else if (shownMood == MOOD_SLEEP && ms - lastTouch > 300000) target = min<uint8_t>(base, 10);
  if (target != backlight) {                   // ease towards the target
    int step = target > backlight ? 8 : -2;
    int v = backlight + step;
    setBacklight((uint8_t)(step > 0 ? min<int>(v, target) : max<int>(v, target)));
  }
}

void setup() {
  linkInit();
  pinMode(PIN_LED_R, OUTPUT);
  pinMode(PIN_LED_G, OUTPUT);
  pinMode(PIN_LED_B, OUTPUT);
  setLed(false, false, false);

  tft.init();
  tft.setRotation(1);
  prefs.begin("gotchi", false);
  inverted = prefs.getBool("inv", true);
  calXMin = prefs.getInt("cx0", TOUCH_X_MIN);
  calXMax = prefs.getInt("cx1", TOUCH_X_MAX);
  calYMin = prefs.getInt("cy0", TOUCH_Y_MIN);
  calYMax = prefs.getInt("cy1", TOUCH_Y_MAX);
  tft.invertDisplay(inverted);
  tft.fillScreen(C_BG);
  sceneSetClock(12 * 60);
  ledcSetup(BL_CH, 5000, 8);
  ledcAttachPin(PIN_BACKLIGHT, BL_CH);
  setBacklight(255);
  ledcSetup(SPK_CH, 2000, 8);
  ledcAttachPin(PIN_SPEAKER, SPK_CH);

  touchSpi.begin(TOUCH_CLK, TOUCH_MISO, TOUCH_MOSI, TOUCH_CS);
  ts.begin(touchSpi);
  ts.setRotation(1);

  petInit(&tft);
  uiInit(&tft);
  uiShow(SCR_PET);
  lastTouch = millis();
  linkSend("hello");
}

void loop() {
  linkPoll();
  reactToState();
  handleTouch();
  housekeeping();
  petUpdate(uiScreen() == SCR_PET && backlight > 10);
  uiUpdate();
  if (S.langChanged) {
    S.langChanged = false;
    uiRedraw();
  }
  if (S.showScreen >= 0) {
    if (S.showScreen < SCR_COUNT) uiShow((Screen)S.showScreen);
    S.showScreen = -1;
  }
  if (S.shotPending) {
    S.shotPending = false;
    petFlush();
    linkSendScreenshot(tft);
  }
  delay(1);
}
