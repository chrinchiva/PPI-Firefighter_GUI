/*
 * FireBot_WiFi - turns an ESP8266 (NodeMCU / Wemos D1 mini) into a wireless serial cable.
 *   PC GUI  <-- Wi-Fi TCP -->  ESP8266  <-- 115200 serial -->  Arduino Uno or STM32
 *
 * Wiring (the USB port of the ESP8266 stays free, so you can upload any time):
 *   ESP D7 (GPIO13, RX) <- robot TX   (Uno D1 through 1k/2k divider  |  STM32 PA2 direct)
 *   ESP D4 (GPIO2,  TX) -> robot RX   (Uno D0                        |  STM32 PA3)
 *   ESP VIN -> 5V,  ESP GND -> robot GND
 *
 * In the GUI port box use:   socket://192.168.4.1:2323
 */
#include <ESP8266WiFi.h>

const char *AP_NAME     = "FireBot";      // change for each team
const char *AP_PASSWORD = "firebot1234";  // at least 8 characters - change it
const int   AP_CHANNEL  = 6;              // use 1, 6 or 11; different for each team
const uint16_t TCP_PORT = 2323;
const uint32_t BAUD     = 115200;

WiFiServer server(TCP_PORT);
WiFiClient client;

uint8_t fromRobot[256];
size_t  fromRobotLen = 0;
uint32_t lastByteMs = 0;

void setup() {
  Serial.setRxBufferSize(1024);
  Serial.begin(BAUD);
  Serial.swap();                 // receive on D7 (GPIO13)
  Serial1.begin(BAUD);           // send on D4 (GPIO2); safe while the ESP boots

  WiFi.persistent(false);
  WiFi.mode(WIFI_AP);
  WiFi.setSleepMode(WIFI_NONE_SLEEP);           // lowest delay
  WiFi.softAP(AP_NAME, AP_PASSWORD, AP_CHANNEL, false, 2);
  server.begin();
  server.setNoDelay(true);
}

void loop() {
  if (server.hasClient()) {      // the newest connection wins (a dead one cannot block you)
    if (client) client.stop();
    client = server.accept();
    client.setNoDelay(true);
    fromRobotLen = 0;
  }

  // PC -> robot
  while (client && client.available() && Serial1.availableForWrite() > 0)
    Serial1.write((uint8_t)client.read());

  // robot -> PC, sent one whole line at a time
  bool lineDone = false;
  while (!lineDone && Serial.available() && fromRobotLen < sizeof(fromRobot)) {
    uint8_t c = Serial.read();
    fromRobot[fromRobotLen++] = c;
    lastByteMs = millis();
    lineDone = (c == '\n');
  }
  if (fromRobotLen && (lineDone || fromRobotLen == sizeof(fromRobot) || millis() - lastByteMs > 5)) {
    if (!client || !client.connected()) fromRobotLen = 0;          // nobody listening
    else if (client.availableForWrite() >= fromRobotLen) {
      client.write(fromRobot, fromRobotLen);
      fromRobotLen = 0;
    } else if (millis() - lastByteMs > 200) fromRobotLen = 0;      // Wi-Fi stalled: drop old data
  }
  yield();
}
