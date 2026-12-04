#pragma once
#include <TFT_eSPI.h>
#include "config.h"

// Day/night backdrop behind the pet: sky gradient, sun or moon following the
// clock, twinkling stars, drifting clouds, ground. The same draw function
// paints the screen and the pet sprite (with an offset), so they always match.

constexpr int STAGE_Y0 = 26;     // below the top bar
constexpr int STAGE_Y1 = STATUS_Y; // above the status line
constexpr int GROUND_Y = STATUS_Y - 6;

struct Rect { int16_t x, y, w, h; };

void sceneSetClock(int localMinuteOfDay);       // recomputes the palette in 10-minute steps
bool sceneThemeChanged();                       // true once after the palette changed
void sceneDraw(TFT_eSPI &g, int ox, int oy);    // whole stage, translated by (ox, oy)
void sceneDrawRegion(TFT_eSPI &tft, const Rect &r);
// Animate stars/clouds; returns how many dirty rects were written to `out` (max 4).
int sceneTick(uint32_t ms, Rect *out);
void sceneSetPoops(int n);                      // poops on the ground (0..3)
int scenePoopAt(int x, int y);                  // index of the poop under a tap, or -1
uint8_t sceneBacklight();                       // suggested backlight for this hour
uint16_t sceneInk();                            // overlay text colour readable on the sky
