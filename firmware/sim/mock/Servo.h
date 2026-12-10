#pragma once
struct Servo { int a=90; void attach(int){} void write(int v){a=v; extern int simServo; simServo=v;} };
