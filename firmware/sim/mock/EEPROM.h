#pragma once
#include <string.h>
#include <stdint.h>
struct EEPROMClass { uint8_t m[1024]; EEPROMClass(){memset(m,0xFF,1024);} uint8_t read(int a){return m[a];}
 void update(int a,uint8_t v){m[a]=v;} template<class T> void get(int a,T&t){memcpy(&t,m+a,sizeof t);} template<class T> void put(int a,const T&t){memcpy(m+a,&t,sizeof t);} };
static EEPROMClass EEPROM;
