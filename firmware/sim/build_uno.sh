#!/bin/bash
# build.sh <sketch dir> : compile for Arduino Uno with avr-gcc
set -e
SK=$1; N=$(basename $SK); B=/home/claude/build/$N; mkdir -p $B/core
AV=/usr/share/arduino/hardware/arduino/avr
F="-mmcu=atmega328p -DF_CPU=16000000UL -DARDUINO=10819 -DARDUINO_AVR_UNO -DARDUINO_ARCH_AVR -Os -ffunction-sections -fdata-sections"
CXX="-std=gnu++11 -fno-exceptions -fno-threadsafe-statics -fpermissive"
INC="-I$AV/cores/arduino -I$AV/variants/standard -I$AV/libraries/EEPROM/src -I/home/claude/ext/Servo/src -I$SK"
for f in $AV/cores/arduino/*.c; do avr-gcc $F $INC -w -std=gnu11 -c $f -o $B/core/$(basename $f).o; done
for f in $AV/cores/arduino/*.cpp /home/claude/ext/Servo/src/avr/Servo.cpp; do avr-g++ $F $CXX $INC -w -c $f -o $B/core/$(basename $f).o; done
for f in $AV/cores/arduino/*.S; do [ -e $f ] && avr-gcc $F $INC -x assembler-with-cpp -c $f -o $B/core/$(basename $f).o; done
(echo '#include <Arduino.h>'; echo "#line 1 \"$SK/$N.ino\""; cat $SK/$N.ino) > $B/sketch.cpp
avr-g++ $F -std=gnu++11 -fno-exceptions -fno-threadsafe-statics $INC -Wall -Wextra -c $B/sketch.cpp -o $B/sketch.o
avr-gcc -mmcu=atmega328p -Os -Wl,--gc-sections $B/sketch.o $B/core/*.o -lm -o $B/$N.elf
avr-size $B/$N.elf | tail -1 | awk '{printf "flash %d / 32256 B, static RAM %d / 2048 B\n", $1+$2, $2+$3}'
