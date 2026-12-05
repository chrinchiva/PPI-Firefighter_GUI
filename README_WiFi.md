# Wireless tuning with ESP8266 (NodeMCU or Wemos D1 mini)

The ESP8266 makes its own Wi-Fi network and passes data between the PC and the robot.
It works with both the Arduino Uno and the STM32. Their firmware does not change.

## 1. Upload the bridge to the ESP8266 (once)
1. Arduino IDE > Preferences > Additional boards manager URLs:
   `http://arduino.esp8266.com/stable/package_esp8266com_index.json`
2. Boards Manager: install **esp8266**.
3. Open `esp8266/FireBot_WiFi/FireBot_WiFi.ino`. Change `AP_NAME`, `AP_PASSWORD`, `AP_CHANNEL`.
4. Board: **NodeMCU 1.0** or **LOLIN(WEMOS) D1 mini**. Upload.

## 2. Wiring
| ESP8266 | Arduino Uno | STM32 Blue Pill |
|---|---|---|
| VIN / 5V | 5V | 5V |
| GND | GND | GND |
| D7 (receive) | D1 TX through divider: 1 kOhm series, 2 kOhm D7 to GND | PA2 |
| D4 (send) | D0 RX | PA3 |

* ESP8266 pins are 3.3 V: never connect Uno D1 straight to D7.
* Uno: remove the D4-D0 wire while uploading Arduino code.
* STM32: "USART2 global interrupt" must be enabled in CubeMX.
* The blue LED on the ESP flickers with the data (it shares D4). This is normal.
* The ESP-01 module has no D7/D4 pins broken out for this sketch; use NodeMCU or D1 mini.

## 3. Connect
1. Power the robot. On the PC join the Wi-Fi network **FireBot** (the PC has no internet meanwhile).
2. Start `gui/main.py` (use the updated gui folder).
3. In the port box choose `socket://192.168.4.1:2323` and press **CONNECT**.

Only one PC at a time; a new connection replaces the old one.
A run started from the GUI stops if the PC is silent for 1.5 s (PC_LINK_LOST).
A run started with the robot's button does not need Wi-Fi.

## Problems
| Problem | Check |
|---|---|
| FireBot network not visible | ESP power; sketch uploaded |
| "Cannot open socket://..." | PC joined the FireBot network |
| Connected to port but "No reply" | D7/D4 crossed, common GND, divider, 115200 |
| Drops when motors run | Separate stable 5 V regulator, 470 uF capacitor at the ESP, short GND |
| Two teams interfere | Different AP_NAME and AP_CHANNEL (1, 6, 11) |
| Windows leaves the network | Tell Windows to stay connected although there is no internet |
