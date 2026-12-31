#!/bin/sh
# Same simulator, but with the STM32 robot code (C).  Needs gcc / g++.
cd "$(dirname "$0")" && S=../../STM32_PPI_FireBot_Code/Core &&
gcc -std=gnu11 -O2 -Wall -Wextra -I$S/Inc -c $S/Src/fb_core.c -o fb_core_stm32.o &&
gcc -std=gnu11 -O2 -Wall -Wextra -I$S/Inc -c $S/Src/fb_comms.c -o fb_comms_stm32.o &&
g++ -std=c++11 -O2 -Wall -Wextra -DSIM_STM32 -o sim_stm32 sim.cpp fb_core_stm32.o fb_comms_stm32.o
