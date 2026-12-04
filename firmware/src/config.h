#pragma once
#include <stdint.h>

// ---- Screen geometry (landscape) -------------------------------------------
constexpr int SCR_W = 320;
constexpr int SCR_H = 240;
constexpr int TOPBAR_H = 26;
constexpr int TABBAR_Y = 200;
constexpr int TABBAR_H = SCR_H - TABBAR_Y;
constexpr int STATUS_Y = 182;            // activity line under the pet

// ---- Pet sprite --------------------------------------------------------------
constexpr int PET_UNIT = 8;              // one "pixel" of the pixel-art pet
constexpr int PET_SPR_W = 176;           // 16 units + margins so motion never leaves trails
constexpr int PET_SPR_H = 128;
constexpr int PET_SPR_Y = STATUS_Y - PET_SPR_H;
constexpr int PET_X_MAX = SCR_W - PET_SPR_W;

// ---- Board pins (ESP32-2432S028) --------------------------------------------
constexpr int PIN_LED_R = 4;             // RGB LED, active LOW
constexpr int PIN_LED_G = 16;
constexpr int PIN_LED_B = 17;
constexpr int PIN_SPEAKER = 26;
constexpr int PIN_BACKLIGHT = 21;

// ---- Palette (RGB565) — Claude colours --------------------------------------
constexpr uint16_t C_BG     = 0x18E3;    // #1F1E1D
constexpr uint16_t C_PANEL  = 0x2944;    // #2A2927
constexpr uint16_t C_CLAUDE = 0xDBAA;    // #D97757
constexpr uint16_t C_CLAUDE_DK = 0xA2A6; // darker terracotta for shading
constexpr uint16_t C_CREAM  = 0xF77C;    // #F0EEE6
constexpr uint16_t C_MUTED  = 0x8C30;    // #8A8780
constexpr uint16_t C_GREEN  = 0x6DEB;
constexpr uint16_t C_AMBER  = 0xED89;
constexpr uint16_t C_RED    = 0xE289;
constexpr uint16_t C_BLUE   = 0x6D3D;
constexpr uint16_t C_EYE    = 0x10A2;
constexpr uint16_t C_WHITE  = 0xFFFF;
constexpr uint16_t C_PINK   = 0xF2D6;
constexpr uint16_t C_YELLOW = 0xFF2A;
