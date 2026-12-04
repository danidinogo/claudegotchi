#pragma once
#include <Arduino.h>
#include <TFT_eSPI.h>

// Newline-delimited JSON over USB serial, both directions.
void linkInit();
void linkPoll();                       // read & apply incoming lines
void linkSend(const char *type, const char *key = nullptr, long value = 0);
void linkSendScreenshot(TFT_eSPI &tft);  // stream the panel contents to the PC
