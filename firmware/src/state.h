#pragma once
#include <Arduino.h>

// Everything the bridge tells us. Each block has a dirty bit so the UI only
// redraws what changed.

enum Mood : uint8_t { MOOD_IDLE, MOOD_THINKING, MOOD_WORKING, MOOD_WAITING, MOOD_DONE, MOOD_SLEEP };

struct UsageState {
  bool valid = false;
  float h5 = 0, wk = 0;          // % used
  uint32_t h5Reset = 0, wkReset = 0;  // epoch seconds
  bool scValid = false;
  char scName[16] = "";
  float sc = 0;                  // % used of the model-scoped weekly limit
  uint32_t scReset = 0;
  bool extraOn = false;
};

struct ActivityState {
  Mood mood = MOOD_SLEEP;
  char text[48] = "";
  char project[24] = "";
  uint8_t sessions = 0;
};

struct TodayState {
  bool valid = false;
  double tokIn = 0, tokOut = 0, cacheRead = 0, cacheWrite = 0;
  float cost = 0;
  uint16_t prompts = 0;
  char model[24] = "";
  uint8_t ctxPct = 0;
  uint32_t ctxTok = 0;
  float days[7] = {0};           // total tokens per day, oldest first
  char dayLbl[7][3] = {};
};

struct OtpCode {
  uint16_t id;
  char service[24];
  char code[12];
  uint32_t ts;                   // epoch seconds received
};

struct CodesState {
  uint8_t count = 0;
  OtpCode items[4];
};

// Tamagotchi needs and the collection; the rules run on the bridge.
struct GameState {
  bool valid = false;
  uint8_t hunger = 70, happy = 80, poops = 0;   // hunger: 100 = full
  uint16_t coins = 0, rollCost = 50;
  uint8_t active = 0;            // index into PETS
  uint8_t owned[8] = {1};        // bitset over PETS
  uint8_t ownedCount = 1;
  uint32_t ate = 0;              // bites eaten so far (eat animation when it grows)
  uint16_t rollSeq = 0;          // last roll result
  uint8_t rollIdx = 0;
  bool rollDup = false;

  bool owns(int i) const { return i >= 0 && i < 64 && (owned[i >> 3] >> (i & 7)) & 1; }
};

enum DirtyBits : uint8_t {
  D_USAGE = 1, D_ACTIVITY = 2, D_TODAY = 4, D_CODES = 8, D_CLOCK = 16, D_LINK = 32, D_GAME = 64, D_ROLL = 128,
};

struct AppState {
  UsageState usage;
  ActivityState activity;
  TodayState today;
  CodesState codes;
  GameState game;
  uint8_t dirty = 0xFF;
  uint32_t epochBase = 0, millisBase = 0;
  int32_t tzOffset = 0;          // seconds, local time = utc + tzOffset
  uint32_t lastRx = 0;           // millis of the last line from the bridge
  bool linked = false;
  uint16_t newCodeId = 0;        // set when a new code arrives (UI jumps to codes)
  char toast[32] = "";
  uint8_t sfx = 0;
  bool shotPending = false;      // PC asked for a screenshot
  int8_t showScreen = -1;        // PC asked to switch tab
  bool langChanged = false;      // full redraw in the new language               // UI asks main for a jingle: 1 + tier of a rolled pet
  uint32_t toastUntil = 0;

  uint32_t now() const {
    if (!epochBase) return 0;
    return epochBase + (millis() - millisBase) / 1000;
  }
};

extern AppState S;
