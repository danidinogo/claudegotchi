#include "i18n.h"
#include <string.h>

namespace {

Lang lang = LANG_EN;

const char *const TEXT[S_COUNT][LANG_COUNT] = {
    // English                         Spanish
    {"Pet",                            "Mascota"},
    {"Usage",                          "Uso"},
    {"Today",                          "Hoy"},
    {"Codes",                          "Codigos"},
    {"Gacha",                          "Tirada"},
    {"Limits",                         "Limites"},
    {"coins",                          "monedas"},
    {"No connection to the PC",        "Sin conexion con el PC"},
    {"Waiting for the bridge...",      "Esperando al bridge..."},
    {"%s: %.0f%% left",                "%s: %.0f%% libre"},
    {"left",                           "libre"},
    {"resets in %s",                   "reinicia en %s"},
    {"5-hour session",                 "Sesion 5 h"},
    {"Weekly",                         "Semanal"},
    {"Reading transcripts...",         "Leyendo transcripciones..."},
    {"API value",                      "valor API"},
    {"Input %s   Output %s",           "Entrada %s   Salida %s"},
    {"Cache: read %s  written %s",     "Cache: leida %s  escrita %s"},
    {"Prompts %u   %s",                "Prompts %u   %s"},
    {"Current context %s (%u%%)",      "Contexto actual %s (%u%%)"},
    {"No recent codes",                "Sin codigos recientes"},
    {"Login codes that arrive",        "Los codigos de login que lleguen"},
    {"by email will show up here",     "por correo apareceran aqui"},
    {"%s ago - tap to copy",           "hace %s - toca para copiar"},
    {"Not found yet",                  "No la tienes"},
    {"Your pet",                       "Es tu mascota"},
    {"Collected",                      "Conseguida"},
    {"Use",                            "Usar"},
    {"Roll",                           "Tirar"},
    {"Duplicate: +10 coins",           "Repetida: +10 monedas"},
    {"New! %s",                        "Nueva! %s"},
    {"No answer from the PC",          "Sin respuesta del PC"},
    {"Clean! +2 coins",                "Limpio! +2 monedas"},
    {"Not enough coins",               "Te faltan monedas"},
    {"Copying to clipboard...",        "Copiando al portapapeles..."},
    {"Refreshing...",                  "Actualizando..."},
    {"Calibrating: tap the cross",     "Calibrando: toca la cruz"},
};

const char *const TIERS[5][LANG_COUNT] = {
    {"Common", "Comun"}, {"Rare", "Rara"}, {"Epic", "Epica"}, {"Legendary", "Legendaria"}, {"Mythic", "Mitica"},
};

}  // namespace

void i18nSet(const char *code) {
  lang = (code && !strncmp(code, "es", 2)) ? LANG_ES : LANG_EN;
}

Lang i18nLang() { return lang; }

const char *T(Str s) { return s < S_COUNT ? TEXT[s][lang] : ""; }

const char *tierName(int tier) { return (tier >= 0 && tier < 5) ? TIERS[tier][lang] : ""; }
