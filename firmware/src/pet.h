#pragma once
#include <TFT_eSPI.h>
#include "state.h"

// The pet. Any of the catalogue pets (pets_data.h, 16x16 cell grids) drawn
// with run-length fillRects into a small sprite that travels with it; a frame
// is rendered and pushed only when something visible changed.
void petInit(TFT_eSPI *tft);
void petSetPet(int index);              // which catalogue pet is on screen
void petSetMood(Mood m);
void petSetTired(bool tired);           // 5-hour limit almost gone: sweats
void petSetNeeds(bool hungry, bool sad);
void petPoke();                         // touched: hearts + happy hop
void petEat();                          // a bite: munches a cookie
bool petHit(int x, int y);              // screen coords inside the pet?
void petInvalidate();                   // force a full redraw (screen entered)
void petUpdate(bool visible);           // call every loop; self-throttles to ~30 fps
void petFlush();                        // wait for a pending DMA push before other drawing

// Catalogue access for the collection / roll screen.
int petCount();
const char *petName(int index);
int petTier(int index);
const char *petTierName(int tier);
uint16_t petTierColor(int tier);
// Static portrait, eyes open; `silhouette` draws a dark shape for pets not owned yet.
void petDrawPortrait(TFT_eSPI &g, int index, int x, int y, int unit, bool silhouette, uint16_t silColor);
