// TEST 3 - servo on D9 (power the servo from a separate 5 V supply, common GND)
#include <Servo.h>
Servo s;
void show(int a) { s.write(a); Serial.print(F("Servo angle = ")); Serial.println(a); }

void setup() {
  pinMode(8, OUTPUT); digitalWrite(8, LOW);
  Serial.begin(115200);
  s.attach(9);
  Serial.println(F("TEST 3: 45 / 90 / 135 then sweep 20..160"));
  show(90); delay(1500);
}

void loop() {
  show(45);  delay(1500);
  show(90);  delay(1500);
  Serial.println(F("Check: at 135, does the sensor look LEFT? yes -> left_hi = 1"));
  show(135); delay(2500);
  show(90);  delay(1000);
  for (int a = 20; a <= 160; a += 10) { show(a); delay(250); }
  for (int a = 160; a >= 20; a -= 10) { show(a); delay(250); }
}
