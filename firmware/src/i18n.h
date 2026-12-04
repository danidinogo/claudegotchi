#pragma once
#include <stdint.h>

// On-screen text. Every language is built in and the bridge picks one at
// runtime ("lang" in its messages), so one firmware serves everyone and the
// PC and the board always speak the same language. The built-in fonts are
// ASCII-only: write translations without accents.
//
// To add a language: add it to Lang, add a column of strings in i18n.cpp and
// teach the bridge its code (bridge/claudegotchi/i18n.py).

enum Lang : uint8_t { LANG_EN, LANG_ES, LANG_COUNT };

enum Str : uint8_t {
  S_TAB_PET, S_TAB_USAGE, S_TAB_TODAY, S_TAB_CODES, S_TAB_GACHA,
  S_TITLE_LIMITS,
  S_COINS, S_NO_LINK, S_WAITING_BRIDGE,
  S_SCOPED_LEFT,          // "%s: %.0f%% left"
  S_LEFT, S_RESETS_IN,    // "resets in %s"
  S_SESSION_5H, S_WEEKLY,
  S_READING, S_API_VALUE, S_IN_OUT, S_CACHE, S_PROMPTS, S_CONTEXT,
  S_NO_CODES, S_NO_CODES_2, S_NO_CODES_3, S_CODE_AGO,
  S_NOT_FOUND, S_YOUR_PET, S_COLLECTED, S_USE, S_ROLL,
  S_DUPLICATE, S_NEW_PET, S_NO_ANSWER, S_CLEANED, S_NO_COINS, S_COPYING, S_REFRESHING,
  S_CALIBRATE,
  S_COUNT
};

void i18nSet(const char *code);   // "en", "es"...; unknown codes fall back to English
Lang i18nLang();
const char *T(Str s);
const char *tierName(int tier);
