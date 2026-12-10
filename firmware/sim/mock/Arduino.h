#pragma once
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <stdio.h>
#include <ctype.h>
#include <algorithm>
#define HIGH 1
#define LOW 0
#define INPUT 0
#define OUTPUT 1
#define INPUT_PULLUP 2
enum {A0=14,A1,A2,A3,A4,A5};
#define PROGMEM
#define PSTR(s) (s)
class __FlashStringHelper;
#define F(s) (reinterpret_cast<const __FlashStringHelper*>(s))
#define pgm_read_byte(p) (*(const uint8_t*)(p))
#define pgm_read_float(p) (*(const float*)(p))
#define memcpy_P memcpy
#define strcmp_P strcmp
#define constrain(a,l,h) ((a)<(l)?(l):((a)>(h)?(h):(a)))
template<class A,class B> auto min(A a,B b)->decltype(a+b){return a<b?a:b;}
template<class A,class B> auto max(A a,B b)->decltype(a+b){return a>b?a:b;}
#define isnan std::isnan
#define isinf std::isinf
inline char* ltoa(long v,char*b,int){sprintf(b,"%ld",v);return b;}
inline char* dtostrf(double v,int w,int p,char*b){sprintf(b,"%*.*f",w,p,v);return b;}
unsigned long millis(); unsigned long micros(); void delay(unsigned long);
void pinMode(uint8_t,uint8_t); void digitalWrite(uint8_t,uint8_t); int digitalRead(uint8_t);
int analogRead(uint8_t); void analogWrite(uint8_t,int);
struct HardwareSerial { void begin(long); int available(); int read(); int availableForWrite(); size_t write(const uint8_t*,size_t); };
extern HardwareSerial Serial;
