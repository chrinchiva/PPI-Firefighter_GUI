// Serial protocol with the PC app (PPI FireBot Studio).  Frame:  $payload*HH\n   (HH = XOR of the payload, hex)
#pragma once
#include <stdint.h>

namespace fb {
void comms_init();
void comms_poll(uint32_t loop_us);      // call as often as possible; sends telemetry, answers commands
void comms_parse_line(char* line);      // one received line (without the newline); exposed for the tests
}
