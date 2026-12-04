#pragma once
#include <TFT_eSPI.h>

enum Screen : uint8_t { SCR_PET, SCR_USAGE, SCR_TODAY, SCR_CODES, SCR_ROLL, SCR_COUNT };

void uiInit(TFT_eSPI *tft);
void uiShow(Screen s);
Screen uiScreen();
void uiUpdate();                 // redraws only what is dirty
void uiTouch(int x, int y);      // a tap at screen coords
void uiSwipe(int dir);           // +1 next tab, -1 previous
void uiRedraw();                 // force a full redraw
