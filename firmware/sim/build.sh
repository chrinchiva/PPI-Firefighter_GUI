#!/bin/sh
# Builds the PC simulator that runs the real robot code.  Needs g++.
cd "$(dirname "$0")" && g++ -std=c++11 -O2 -Wall -Wextra -o sim sim.cpp ../FireBotMission/fb_core.cpp ../FireBotMission/fb_comms.cpp
