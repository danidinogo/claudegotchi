// Force-included in every file (see platformio.ini) so TFT_eSPI's
// SPI_READ_FREQUENCY can be changed at runtime: panel read-back is only used
// for screenshots and some panels need it slower than the write clock.
#pragma once
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
extern uint32_t g_tftReadFreq;
#ifdef __cplusplus
}
#endif
