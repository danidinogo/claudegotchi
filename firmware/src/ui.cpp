#include "ui.h"
#include "config.h"
#include "i18n.h"
#include "link.h"
#include "pet.h"
#include "scene.h"
#include "state.h"

namespace {

TFT_eSPI *tft;
Screen screen = SCR_PET;
bool full = true;                 // whole screen must be redrawn
uint32_t lastMinute = 0;
uint32_t toastShown = 0;

const Str TAB_LABELS[SCR_COUNT] = {S_TAB_PET, S_TAB_USAGE, S_TAB_TODAY, S_TAB_CODES, S_TAB_GACHA};
const Str TITLES[SCR_COUNT] = {S_TAB_PET, S_TITLE_LIMITS, S_TAB_TODAY, S_TAB_CODES, S_TAB_GACHA};

// roll / collection screen
int browseIdx = 0;
bool rolling = false;
uint32_t rollStart = 0, lastSpin = 0;
uint16_t rollSeen = 0;

// ---- formatting --------------------------------------------------------------
void fmtTok(double v, char *out, size_t n) {
  if (v >= 1e9) snprintf(out, n, "%.2fB", v / 1e9);
  else if (v >= 1e6) snprintf(out, n, "%.1fM", v / 1e6);
  else if (v >= 1e3) snprintf(out, n, "%.0fk", v / 1e3);
  else snprintf(out, n, "%.0f", v);
}

void fmtDur(int32_t s, char *out, size_t n) {
  if (s < 0) s = 0;
  int d = s / 86400, h = (s % 86400) / 3600, m = (s % 3600) / 60;
  if (d) snprintf(out, n, "%dd %dh", d, h);
  else if (h) snprintf(out, n, "%dh %02dm", h, m);
  else snprintf(out, n, "%dm", m);
}

uint16_t levelColor(float usedPct) {
  if (usedPct >= 85) return C_RED;
  if (usedPct >= 60) return C_AMBER;
  return C_GREEN;
}

void text(const char *s, int x, int y, int font, uint16_t fg, uint8_t datum = TL_DATUM, int pad = 0) {
  tft->setTextDatum(datum);
  tft->setTextColor(fg, C_BG);
  tft->setTextPadding(pad);
  tft->drawString(s, x, y, font);
  tft->setTextPadding(0);
}

void bar(int x, int y, int w, int h, float usedPct, uint16_t bg) {
  float left = 100.0f - usedPct;
  if (left < 0) left = 0;
  int fw = (int)(w * left / 100.0f);
  tft->fillRoundRect(x, y, w, h, h / 2, bg);
  if (fw > 0) tft->fillRoundRect(x, y, max(fw, h), h, h / 2, levelColor(usedPct));
}

void drawCoin(int cx, int cy, int r) {
  tft->fillCircle(cx, cy, r, C_YELLOW);
  tft->drawCircle(cx, cy, r - 2, 0xC4A0);
  tft->fillRect(cx - 1, cy - r / 2, 2, r, 0xC4A0);
}

void drawFoodIcon(int x, int y) {          // drumstick, (x, y) = top-left of 14x12
  tft->fillEllipse(x + 5, y + 5, 5, 4, 0xA2A6);
  tft->fillRect(x + 8, y + 6, 4, 2, C_WHITE);
  tft->fillCircle(x + 12, y + 5, 1, C_WHITE);
  tft->fillCircle(x + 12, y + 8, 1, C_WHITE);
}

void drawHeartIcon(int x, int y) {
  tft->fillCircle(x + 3, y + 3, 3, C_PINK);
  tft->fillCircle(x + 9, y + 3, 3, C_PINK);
  tft->fillTriangle(x, y + 4, x + 12, y + 4, x + 6, y + 10, C_PINK);
}

void needBar(int x, int y, int w, uint8_t v) {
  uint16_t c = v > 50 ? C_GREEN : v > 20 ? C_AMBER : C_RED;
  tft->fillRoundRect(x, y, w, 6, 3, C_PANEL);
  int fw = w * v / 100;
  if (fw > 0) tft->fillRoundRect(x, y, max(fw, 6), 6, 3, c);
}

// ---- chrome ------------------------------------------------------------------
void drawTabs() {
  int w = SCR_W / SCR_COUNT;
  tft->fillRect(0, TABBAR_Y, SCR_W, TABBAR_H, C_PANEL);
  for (int i = 0; i < SCR_COUNT; i++) {
    bool on = i == screen;
    if (on) tft->fillRect(i * w + 8, TABBAR_Y, w - 16, 3, C_CLAUDE);
    tft->setTextDatum(MC_DATUM);
    tft->setTextColor(on ? C_CREAM : C_MUTED, C_PANEL);
    tft->drawString(T(TAB_LABELS[i]), i * w + w / 2, TABBAR_Y + TABBAR_H / 2 + 1, 2);
    if (i == SCR_CODES && S.codes.count && screen != SCR_CODES)
      tft->fillCircle(i * w + w - 8, TABBAR_Y + 9, 4, C_BLUE);
    if (i == SCR_ROLL && S.game.valid && S.game.coins >= S.game.rollCost && screen != SCR_ROLL)
      tft->fillCircle(i * w + w - 8, TABBAR_Y + 9, 4, C_YELLOW);
  }
}

void drawClock() {
  char b[12];
  uint32_t now = S.now();
  if (now) {
    uint32_t local = now + S.tzOffset;
    snprintf(b, sizeof b, "%02lu:%02lu", (unsigned long)(local / 3600) % 24, (unsigned long)(local / 60) % 60);
  } else {
    strcpy(b, "--:--");
  }
  text(b, SCR_W - 16, 5, 2, C_CREAM, TR_DATUM, 40);
  tft->fillCircle(SCR_W - 7, 12, 3, S.linked ? C_GREEN : C_RED);
}

void drawTopBar() {
  tft->fillRect(0, 0, SCR_W - 60, TOPBAR_H, C_BG);
  if (screen == SCR_PET) {
    char b[8];
    const UsageState &u = S.usage;
    text("5h", 6, 5, 2, C_MUTED);
    bar(26, 9, 70, 8, u.valid ? u.h5 : 100, C_PANEL);
    snprintf(b, sizeof b, u.valid ? "%.0f%%" : "--", 100 - u.h5);
    text(b, 100, 5, 2, C_CREAM);
    text("7d", 136, 5, 2, C_MUTED);
    bar(156, 9, 70, 8, u.valid ? u.wk : 100, C_PANEL);
    snprintf(b, sizeof b, u.valid ? "%.0f%%" : "--", 100 - u.wk);
    text(b, 230, 5, 2, C_CREAM);
  } else {
    text(T(TITLES[screen]), 8, 2, 4, C_CREAM);
    if (screen == SCR_ROLL) {
      char b[16];
      snprintf(b, sizeof b, "%u", S.game.coins);
      drawCoin(110, 13, 6);
      text(b, 120, 6, 2, C_CREAM, TL_DATUM, 50);
      text(T(S_COINS), 124 + tft->textWidth(b, 2), 6, 2, C_MUTED);
    }
    if (screen == SCR_USAGE && S.usage.scValid && S.usage.scName[0]) {
      char b[32];
      snprintf(b, sizeof b, T(S_SCOPED_LEFT), S.usage.scName, 100 - S.usage.sc);
      text(b, 120, 6, 2, C_MUTED);
    }
  }
  drawClock();
}

void drawToast() {
  tft->fillRoundRect(40, 0, 240, TOPBAR_H - 2, 6, C_CLAUDE);
  tft->setTextDatum(MC_DATUM);
  tft->setTextColor(C_BG, C_CLAUDE);
  tft->drawString(S.toast, 160, TOPBAR_H / 2, 2);
}

// ---- screens -----------------------------------------------------------------
void drawStatus() {
  const ActivityState &a = S.activity;
  uint16_t c = C_CREAM;
  switch (a.mood) {
    case MOOD_WAITING: c = C_RED; break;
    case MOOD_WORKING: c = C_CLAUDE; break;
    case MOOD_THINKING: c = C_AMBER; break;
    case MOOD_DONE: c = C_GREEN; break;
    case MOOD_SLEEP: c = C_MUTED; break;
    default: break;
  }
  tft->fillRect(0, STATUS_Y, SCR_W, TABBAR_Y - STATUS_Y, C_BG);
  char msg[48];
  strlcpy(msg, S.linked ? a.text : S.lastRx ? T(S_NO_LINK) : T(S_WAITING_BRIDGE), sizeof msg);
  const int maxW = S.game.valid ? 178 : SCR_W - 16;
  size_t n = strlen(msg);
  while (n > 3 && tft->textWidth(msg, 2) > maxW) {   // trim to fit, end with ..
    msg[--n] = 0;
    msg[n - 1] = msg[n - 2] = '.';
  }
  text(msg, 8, STATUS_Y + 2, 2, S.linked ? c : C_MUTED);
  if (!S.game.valid) return;
  const GameState &g = S.game;
  const int x0 = SCR_W - 132, y = STATUS_Y + 3;
  drawFoodIcon(x0, y);
  needBar(x0 + 16, y + 4, 24, g.hunger);
  drawHeartIcon(x0 + 46, y + 1);
  needBar(x0 + 61, y + 4, 24, g.happy);
  drawCoin(x0 + 98, y + 6, 6);
  char b[8];
  snprintf(b, sizeof b, "%u", g.coins);
  text(b, x0 + 107, STATUS_Y + 2, 2, C_CREAM);
}

void drawGauge(int cx, int cy, float used, uint32_t reset, const char *label) {
  const int r = 56, ir = 44;
  bool valid = S.usage.valid;
  float left = valid ? 100.0f - used : 0;
  if (left < 0) left = 0;
  tft->drawSmoothArc(cx, cy, r, ir, 30, 330, C_PANEL, C_BG, true);
  if (left > 0.5f) tft->drawSmoothArc(cx, cy, r, ir, 30, 30 + (uint32_t)(300 * left / 100), levelColor(used), C_BG, true);
  char b[24];
  snprintf(b, sizeof b, valid ? "%.0f%%" : "--", left);
  text(b, cx, cy - 6, 4, C_CREAM, MC_DATUM, 70);
  text(T(S_LEFT), cx, cy + 16, 2, C_MUTED, MC_DATUM);
  text(label, cx, cy + r + 6, 2, C_CREAM, TC_DATUM);
  char d[16];
  if (valid && reset && S.now()) {
    fmtDur((int32_t)(reset - S.now()), d, sizeof d);
    snprintf(b, sizeof b, T(S_RESETS_IN), d);
  } else {
    strcpy(b, " ");
  }
  text(b, cx, cy + r + 22, 2, C_MUTED, TC_DATUM, 150);
}

void drawUsage() {
  drawGauge(80, 96, S.usage.h5, S.usage.h5Reset, T(S_SESSION_5H));
  drawGauge(240, 96, S.usage.wk, S.usage.wkReset, T(S_WEEKLY));
}

void drawToday() {
  const TodayState &t = S.today;
  tft->fillRect(0, TOPBAR_H, SCR_W, TABBAR_Y - TOPBAR_H, C_BG);
  if (!t.valid) {
    text(T(S_READING), SCR_W / 2, 110, 2, C_MUTED, MC_DATUM);
    return;
  }
  char b[40], x[12], y[12];
  double total = t.tokIn + t.tokOut + t.cacheRead + t.cacheWrite;
  fmtTok(total, x, sizeof x);
  text(x, 8, 30, 4, C_CREAM);
  text("tokens", 8 + tft->textWidth(x, 4) + 6, 38, 2, C_MUTED);
  snprintf(b, sizeof b, "$%.2f", t.cost);
  text(b, SCR_W - 8, 30, 4, C_CLAUDE, TR_DATUM);
  text(T(S_API_VALUE), SCR_W - 8 - tft->textWidth(b, 4) - 6, 38, 2, C_MUTED, TR_DATUM);

  fmtTok(t.tokIn, x, sizeof x);
  fmtTok(t.tokOut, y, sizeof y);
  snprintf(b, sizeof b, T(S_IN_OUT), x, y);
  text(b, 8, 62, 2, C_CREAM);
  fmtTok(t.cacheRead, x, sizeof x);
  fmtTok(t.cacheWrite, y, sizeof y);
  snprintf(b, sizeof b, T(S_CACHE), x, y);
  text(b, 8, 80, 2, C_CREAM);
  snprintf(b, sizeof b, T(S_PROMPTS), t.prompts, t.model);
  text(b, 8, 98, 2, C_CREAM);
  if (t.ctxTok) {
    fmtTok(t.ctxTok, x, sizeof x);
    snprintf(b, sizeof b, T(S_CONTEXT), x, t.ctxPct);
    text(b, 8, 116, 2, t.ctxPct > 80 ? C_AMBER : C_MUTED);
  }

  // last 7 days
  float mx = 1;
  for (float v : t.days) mx = max(mx, v);
  const int base = 186, hmax = 46, w = 30, gap = (SCR_W - 16 - 7 * w) / 6;
  for (int i = 0; i < 7; i++) {
    int h = (int)(hmax * t.days[i] / mx);
    int bx = 8 + i * (w + gap);
    tft->fillRect(bx, base - hmax, w, hmax - h, C_BG);
    if (h) tft->fillRect(bx, base - h, w, h, i == 6 ? C_CLAUDE : C_MUTED);
    tft->setTextDatum(TC_DATUM);
    tft->setTextColor(C_MUTED, C_BG);
    tft->drawString(t.dayLbl[i], bx + w / 2, base + 3, 1);
  }
}

constexpr int CODE_ROW_Y = TOPBAR_H + 4, CODE_ROW_H = 42;

void drawCodes() {
  tft->fillRect(0, TOPBAR_H, SCR_W, TABBAR_Y - TOPBAR_H, C_BG);
  const CodesState &c = S.codes;
  if (!c.count) {
    text(T(S_NO_CODES), SCR_W / 2, 100, 2, C_MUTED, MC_DATUM);
    text(T(S_NO_CODES_2), SCR_W / 2, 124, 2, C_MUTED, MC_DATUM);
    text(T(S_NO_CODES_3), SCR_W / 2, 142, 2, C_MUTED, MC_DATUM);
    return;
  }
  for (int i = 0; i < c.count; i++) {
    const OtpCode &o = c.items[i];
    int y = CODE_ROW_Y + i * CODE_ROW_H;
    tft->fillRoundRect(6, y, SCR_W - 12, CODE_ROW_H - 4, 6, C_PANEL);
    if (i == 0) tft->drawRoundRect(6, y, SCR_W - 12, CODE_ROW_H - 4, 6, C_CLAUDE);
    tft->setTextDatum(TL_DATUM);
    tft->setTextColor(C_CREAM, C_PANEL);
    tft->drawString(o.service, 14, y + 4, 2);
    char b[24], d[12];
    fmtDur((int32_t)(S.now() - o.ts), d, sizeof d);
    snprintf(b, sizeof b, T(S_CODE_AGO), d);
    tft->setTextColor(C_MUTED, C_PANEL);
    tft->drawString(b, 14, y + 21, 1);
    tft->setTextDatum(MR_DATUM);
    tft->setTextColor(i == 0 ? C_CLAUDE : C_CREAM, C_PANEL);
    tft->drawString(o.code, SCR_W - 16, y + (CODE_ROW_H - 4) / 2 + 1, 4);
  }
}

// ---- roll / collection ----------------------------------------------------------
constexpr int PV_X = 8, PV_Y = 32, PV = 144;                 // portrait box
constexpr int COL_X = 162, COL_W = SCR_W - 8 - COL_X;                 // right column
constexpr int BTN_Y = 98, BTN_H = 34, ROLL_Y = 140, ROLL_H = 42;
constexpr uint16_t C_SIL = 0x4A69;

void button(int x, int y, int w, int h, const char *label, bool enabled, uint16_t bg) {
  uint16_t b = enabled ? bg : C_PANEL;
  tft->fillRoundRect(x, y, w, h, 8, b);
  tft->setTextDatum(MC_DATUM);
  tft->setTextColor(enabled ? (bg == C_CLAUDE ? C_BG : C_CREAM) : C_MUTED, b);
  tft->drawString(label, x + w / 2, y + h / 2 + 1, 2);
}

void drawPortrait(int idx, bool reveal) {
  tft->fillRoundRect(PV_X, PV_Y, PV, PV, 10, C_PANEL);
  int t = petTier(idx);
  if (t >= 2) tft->drawRoundRect(PV_X, PV_Y, PV, PV, 10, petTierColor(t));
  bool owned = S.game.owns(idx) || reveal;
  petDrawPortrait(*tft, idx, PV_X + 8, PV_Y + 4, 8, !owned, C_SIL);
}

void drawRoll() {
  tft->fillRect(0, TOPBAR_H, SCR_W, TABBAR_Y - TOPBAR_H, C_BG);
  const GameState &g = S.game;
  const int idx = browseIdx;
  const bool owned = g.owns(idx);
  drawPortrait(idx, false);

  int t = petTier(idx);
  text(owned ? petName(idx) : "???", COL_X, PV_Y + 2, 2, C_CREAM);
  text(petTierName(t), COL_X, PV_Y + 22, 2, petTierColor(t));
  const char *st = !owned ? T(S_NOT_FOUND) : idx == g.active ? T(S_YOUR_PET) : T(S_COLLECTED);
  text(st, COL_X, PV_Y + 42, 2, C_MUTED);
  char b[16];
  snprintf(b, sizeof b, "%u/%d", g.ownedCount, petCount());
  text(b, SCR_W - 8, PV_Y + 42, 2, C_MUTED, TR_DATUM);

  button(COL_X, BTN_Y, 40, BTN_H, "<", true, C_PANEL);
  button(COL_X + 46, BTN_Y, COL_W - 92, BTN_H, T(S_USE), owned && idx != g.active, C_GREEN);
  button(COL_X + COL_W - 40, BTN_Y, 40, BTN_H, ">", true, C_PANEL);

  bool can = g.valid && g.coins >= g.rollCost && S.linked;
  uint16_t bg = can ? C_CLAUDE : C_PANEL;
  tft->fillRoundRect(COL_X, ROLL_Y, COL_W, ROLL_H, 10, bg);
  tft->setTextDatum(ML_DATUM);
  tft->setTextColor(can ? C_BG : C_MUTED, bg);
  tft->drawString(T(S_ROLL), COL_X + 12, ROLL_Y + ROLL_H / 2 + 1, 4);
  snprintf(b, sizeof b, "%u", g.rollCost);
  tft->setTextDatum(MR_DATUM);
  tft->drawString(b, COL_X + COL_W - 10, ROLL_Y + ROLL_H / 2 + 1, 2);
  drawCoin(COL_X + COL_W - 18 - tft->textWidth(b, 2), ROLL_Y + ROLL_H / 2, 6);
}

// Spinning portraits until the bridge answers, then the reveal.
void rollTick() {
  uint32_t ms = millis();
  if (S.game.rollSeq != rollSeen && ms - rollStart > 1400) {
    rollSeen = S.game.rollSeq;
    rolling = false;
    browseIdx = S.game.rollIdx;
    int t = petTier(browseIdx);
    if (S.game.rollDup) strlcpy(S.toast, T(S_DUPLICATE), sizeof S.toast);
    else snprintf(S.toast, sizeof S.toast, T(S_NEW_PET), petName(browseIdx));
    S.toastUntil = ms + 2500;
    S.sfx = 1 + t;
    if (screen == SCR_ROLL) drawRoll();
    return;
  }
  if (ms - rollStart > 7000) {          // no answer from the bridge
    rolling = false;
    strlcpy(S.toast, T(S_NO_ANSWER), sizeof S.toast);
    S.toastUntil = ms + 1500;
    if (screen == SCR_ROLL) drawRoll();
    return;
  }
  if (screen == SCR_ROLL && ms - lastSpin > 90) {
    lastSpin = ms;
    drawPortrait(random(petCount()), true);
  }
}

void drawContent() {
  switch (screen) {
    case SCR_PET: drawStatus(); break;
    case SCR_USAGE: drawUsage(); break;
    case SCR_TODAY: drawToday(); break;
    case SCR_CODES: drawCodes(); break;
    case SCR_ROLL: drawRoll(); break;
    default: break;
  }
}

}  // namespace

void uiInit(TFT_eSPI *t) { tft = t; }

void uiRedraw() { full = true; }

void uiSwipe(int dir) {
  uiShow((Screen)((screen + SCR_COUNT + dir) % SCR_COUNT));
  linkSend("screen", "s", screen);
}

Screen uiScreen() { return screen; }

void uiShow(Screen s) {
  if (s == screen && !full) return;
  if (s == SCR_ROLL && screen != SCR_ROLL && !rolling) browseIdx = S.game.active;
  screen = s;
  full = true;
}

void uiUpdate() {
  uint32_t ms = millis();
  uint32_t minute = S.now() / 60;
  bool toastActive = S.toast[0] && ms < S.toastUntil;
  uint8_t d = S.dirty;
  bool minuteTick = minute != lastMinute;
  bool toastEnded = toastShown && !toastActive;
  bool toastNew = toastActive && toastShown != S.toastUntil;

  if (rolling) {
    petFlush();
    rollTick();
  }
  if (!full && !d && !minuteTick && !toastEnded && !toastNew) return;
  petFlush();                    // the panel bus must be idle before we draw

  if (full) {
    tft->fillScreen(C_BG);
    drawTabs();
    drawTopBar();
    drawContent();
    if (screen == SCR_PET) petInvalidate();
    full = false;
  } else {
    if (d & (D_USAGE | D_LINK)) drawTopBar();
    else if (minuteTick || (d & D_CLOCK)) drawClock();
    if (d & (D_CODES | D_GAME)) drawTabs();
    switch (screen) {
      case SCR_PET: if (d & (D_ACTIVITY | D_LINK | D_GAME)) drawStatus(); break;
      case SCR_ROLL:
        if ((d & (D_GAME | D_LINK)) && !rolling) drawRoll();
        if (d & D_GAME) drawTopBar();
        break;
      case SCR_USAGE: if ((d & D_USAGE) || minuteTick) drawUsage(); break;
      case SCR_TODAY: if (d & D_TODAY) drawToday(); break;
      case SCR_CODES: if ((d & D_CODES) || minuteTick) drawCodes(); break;
      default: break;
    }
  }
  if (toastNew) { drawToast(); toastShown = S.toastUntil; }
  else if (toastEnded) { toastShown = 0; drawTopBar(); }
  lastMinute = minute;
  S.dirty = 0;
}

void uiTouch(int x, int y) {
  petFlush();
  if (y >= TABBAR_Y - 12) {          // generous hit area for fingers
    uiShow((Screen)min(x / (SCR_W / SCR_COUNT), SCR_COUNT - 1));
    linkSend("screen", "s", screen);
    return;
  }
  switch (screen) {
    case SCR_PET: {
      int p = scenePoopAt(x, y);
      if (p >= 0 && S.game.poops) {
        linkSend("clean");
        S.game.poops--;                // optimistic; the bridge confirms
        sceneSetPoops(S.game.poops);
        strlcpy(S.toast, T(S_CLEANED), sizeof S.toast);
        S.toastUntil = millis() + 1200;
        S.sfx = 100;
        break;
      }
      if (petHit(x, y)) {
        petPoke();
        linkSend("pet");
      }
      break;
    }
    case SCR_ROLL: {
      if (rolling) break;
      const GameState &g = S.game;
      if (y >= BTN_Y && y < BTN_Y + BTN_H + 4 && x >= COL_X - 6) {
        if (x < COL_X + 44) browseIdx = (browseIdx + petCount() - 1) % petCount();
        else if (x > COL_X + COL_W - 44) browseIdx = (browseIdx + 1) % petCount();
        else if (g.owns(browseIdx) && browseIdx != g.active) {
          linkSend("use", "i", browseIdx);
          S.game.active = browseIdx;     // optimistic
          S.dirty |= D_GAME;
        }
        drawRoll();
      } else if (y >= ROLL_Y - 4 && y < ROLL_Y + ROLL_H + 4 && x >= COL_X - 6) {
        if (!(g.valid && g.coins >= g.rollCost && S.linked)) {
          strlcpy(S.toast, T(S_NO_COINS), sizeof S.toast);
          S.toastUntil = millis() + 1200;
          break;
        }
        linkSend("roll");
        rolling = true;
        rollStart = lastSpin = millis();
        rollSeen = g.rollSeq;
      } else if (x < PV_X + PV && y >= PV_Y) {   // tap the portrait: next one you own
        for (int k = 1; k <= petCount(); k++) {
          int i = (browseIdx + k) % petCount();
          if (g.owns(i)) { browseIdx = i; break; }
        }
        drawRoll();
      }
      break;
    }
    case SCR_CODES: {
      int i = (y - CODE_ROW_Y) / CODE_ROW_H;
      if (y >= CODE_ROW_Y && i >= 0 && i < S.codes.count) {
        linkSend("copy", "id", S.codes.items[i].id);
        strlcpy(S.toast, T(S_COPYING), sizeof S.toast);
        S.toastUntil = millis() + 1500;
      }
      break;
    }
    case SCR_USAGE:
      linkSend("refresh");     // tap to force a usage refresh
      strlcpy(S.toast, T(S_REFRESHING), sizeof S.toast);
      S.toastUntil = millis() + 1000;
      break;
    default: break;
  }
}
