// Flash-memory helpers: AVR (Uno/Nano) keeps constant tables in flash, STM32 reads flash like normal memory.
#pragma once
#if defined(__AVR__)
  #include <avr/pgmspace.h>
  #define FB_PROGMEM PROGMEM
  #define fb_rd_float(p) pgm_read_float(p)
  #define fb_rd_byte(p) pgm_read_byte(p)
#else
  #define FB_PROGMEM
  #define fb_rd_float(p) (*(p))
  #define fb_rd_byte(p) (*(p))
#endif
