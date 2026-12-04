#include "link.h"
#include "state.h"
#include "i18n.h"
#include <ArduinoJson.h>
#include <mbedtls/base64.h>

extern "C" uint32_t g_tftReadFreq = 4000000;   // panel read-back clock: above ~8 MHz the CYD returns bad colours
static char lineBuf[2048];
static size_t lineLen = 0;
static uint32_t lastHello = 0;

static void copyStr(char *dst, size_t n, JsonVariantConst v) {
  const char *s = v.as<const char *>();
  strlcpy(dst, s ? s : "", n);
}

static Mood parseMood(const char *m) {
  if (!m) return MOOD_IDLE;
  if (!strcmp(m, "thinking")) return MOOD_THINKING;
  if (!strcmp(m, "working")) return MOOD_WORKING;
  if (!strcmp(m, "waiting")) return MOOD_WAITING;
  if (!strcmp(m, "done")) return MOOD_DONE;
  if (!strcmp(m, "sleep")) return MOOD_SLEEP;
  return MOOD_IDLE;
}

static void apply(JsonDocument &d) {
  const char *t = d["t"] | "";
  if (d["now"].is<uint32_t>()) {
    S.epochBase = d["now"];
    S.millisBase = millis();
    S.tzOffset = d["tz"] | S.tzOffset;
    S.dirty |= D_CLOCK;
  }

  if (d["lang"].is<const char *>()) {
    Lang before = i18nLang();
    i18nSet(d["lang"]);
    if (i18nLang() != before) S.langChanged = true;
  }

  if (!strcmp(t, "usage")) {
    UsageState &u = S.usage;
    u.valid = true;
    u.h5 = d["h5"] | 0.0f;
    u.wk = d["wk"] | 0.0f;
    u.h5Reset = d["h5r"] | 0u;
    u.wkReset = d["wkr"] | 0u;
    u.scValid = d["sc"].is<float>();
    u.sc = d["sc"] | 0.0f;
    u.scReset = d["scr"] | 0u;
    copyStr(u.scName, sizeof(u.scName), d["scn"]);
    u.extraOn = d["x"] | false;
    S.dirty |= D_USAGE;
  } else if (!strcmp(t, "act")) {
    ActivityState &a = S.activity;
    a.mood = parseMood(d["mood"]);
    copyStr(a.text, sizeof(a.text), d["txt"]);
    copyStr(a.project, sizeof(a.project), d["proj"]);
    a.sessions = d["n"] | 0;
    S.dirty |= D_ACTIVITY;
  } else if (!strcmp(t, "today")) {
    TodayState &td = S.today;
    td.valid = true;
    td.tokIn = d["in"] | 0.0;
    td.tokOut = d["out"] | 0.0;
    td.cacheRead = d["cr"] | 0.0;
    td.cacheWrite = d["cw"] | 0.0;
    td.cost = d["cost"] | 0.0f;
    td.prompts = d["msgs"] | 0;
    copyStr(td.model, sizeof(td.model), d["model"]);
    td.ctxPct = d["ctx"] | 0;
    td.ctxTok = d["ctxt"] | 0u;
    JsonArrayConst days = d["days"];
    JsonArrayConst lbl = d["lbl"];
    for (int i = 0; i < 7; i++) {
      td.days[i] = days[i] | 0.0f;
      copyStr(td.dayLbl[i], 3, lbl[i]);
    }
    S.dirty |= D_TODAY;
  } else if (!strcmp(t, "codes")) {
    CodesState &c = S.codes;
    uint16_t prevTop = c.count ? c.items[0].id : 0;
    JsonArrayConst list = d["list"];
    c.count = 0;
    for (JsonObjectConst o : list) {
      if (c.count >= 4) break;
      OtpCode &it = c.items[c.count++];
      it.id = o["id"] | 0;
      it.ts = o["ts"] | 0u;
      copyStr(it.service, sizeof(it.service), o["svc"]);
      copyStr(it.code, sizeof(it.code), o["code"]);
    }
    if (c.count && c.items[0].id != prevTop && (d["new"] | false)) S.newCodeId = c.items[0].id;
    S.dirty |= D_CODES;
  } else if (!strcmp(t, "game")) {
    GameState &g = S.game;
    g.valid = true;
    g.hunger = d["hu"] | 0;
    g.happy = d["ha"] | 0;
    g.poops = d["po"] | 0;
    g.coins = d["co"] | 0;
    g.rollCost = d["cost"] | 50;
    g.active = d["act"] | 0;
    g.ate = d["ate"] | 0u;
    memset(g.owned, 0, sizeof g.owned);
    g.ownedCount = 0;
    for (JsonVariantConst v : d["own"].as<JsonArrayConst>()) {
      int i = v | -1;
      if (i < 0 || i >= 64) continue;
      g.owned[i >> 3] |= 1 << (i & 7);
      g.ownedCount++;
    }
    S.dirty |= D_GAME;
  } else if (!strcmp(t, "roll")) {
    GameState &g = S.game;
    g.rollIdx = d["i"] | 0;
    g.rollDup = d["dup"] | false;
    g.rollSeq = d["seq"] | 0;
    S.dirty |= D_ROLL;
  } else if (!strcmp(t, "shot")) {
    S.shotPending = true;
    if (d["f"].is<uint32_t>()) g_tftReadFreq = d["f"];
  } else if (!strcmp(t, "show")) {
    S.showScreen = d["s"] | 0;
  } else if (!strcmp(t, "toast")) {
    copyStr(S.toast, sizeof(S.toast), d["txt"]);
    S.toastUntil = millis() + (uint32_t)(d["ms"] | 1500);
  }
}

void linkInit() {
  Serial.setRxBufferSize(4096);
  Serial.begin(115200);
}

void linkSend(const char *type, const char *key, long value) {
  Serial.print("{\"t\":\"");
  Serial.print(type);
  Serial.print('"');
  if (key) {
    Serial.print(",\"");
    Serial.print(key);
    Serial.print("\":");
    Serial.print(value);
  }
  Serial.print("}\n");
}

// Screenshot: every row is read back from the panel, run-length encoded as
// (count, colour hi, colour lo) triplets and sent as "#<row>:<base64>", then "#end".
// Flat UI rows shrink to a few bytes, so a full screen takes a few seconds.
void linkSendScreenshot(TFT_eSPI &tft) {
  static uint16_t row[320];
  static uint8_t rle[320 * 3];
  static unsigned char b64[320 * 4 + 8];
  const int w = tft.width(), h = tft.height();
  for (int y = 0; y < h; y++) {
    tft.readRect(0, y, w, 1, row);
    size_t n = 0;
    for (int x = 0; x < w;) {
      uint16_t c = row[x];
      int run = 1;
      while (x + run < w && run < 255 && row[x + run] == c) run++;
      rle[n++] = run;
      rle[n++] = c >> 8;
      rle[n++] = c & 0xFF;
      x += run;
    }
    size_t out = 0;
    mbedtls_base64_encode(b64, sizeof b64, &out, rle, n);
    Serial.printf("#%d:", y);
    Serial.write(b64, out);
    Serial.print('\n');
  }
  Serial.print("#end\n");
}

void linkPoll() {
  while (Serial.available()) {
    char ch = (char)Serial.read();
    if (ch == '\n') {
      lineBuf[lineLen] = 0;
      if (lineLen && lineBuf[0] == '{') {
        JsonDocument d;
        if (!deserializeJson(d, lineBuf, lineLen)) {
          apply(d);
          S.lastRx = millis();
          if (!S.linked) { S.linked = true; S.dirty |= D_LINK; }
        }
      }
      lineLen = 0;
    } else if (ch != '\r') {
      if (lineLen < sizeof(lineBuf) - 1) lineBuf[lineLen++] = ch;
      else lineLen = 0;  // overlong line: drop it
    }
  }

  uint32_t ms = millis();
  if (S.linked && ms - S.lastRx > 90000) { S.linked = false; S.dirty |= D_LINK; }
  // Until the bridge talks to us, say hello every 3 s so it sends a full state.
  if (!S.linked && ms - lastHello > 3000) { lastHello = ms; linkSend("hello"); }
}
