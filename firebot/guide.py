"""Setup Guide tab: everything a first starter has to do, in order, in English and Khmer.

The texts are plain data (GUIDE), so they are easy to correct.  `python -m firebot.guide` writes docs/SETUP_GUIDE.md.
"""
import re
from dataclasses import dataclass

import customtkinter as ctk

from core import i18n
from core.i18n import tr

from . import checks
from .kwidgets import KLabel
from .ui import FONT_B, button
from .widgets import BG, BLUE, CARD, CYAN, DIM, GREEN, GRID, ORANGE, TEXT, YELLOW


@dataclass
class Item:
    key: str
    en: tuple               # (title, what to do, how it works)
    km: tuple
    tab: str = ""           # where the "Open" button goes
    view: str = ""          # view of the Mission tab
    auto: tuple = ()        # keys of checks.py: ticked by the app itself; empty = the user ticks it


GUIDE = [
    Item("firmware", (
        "Put the program in the robot",
        "1. Connect the ST-Link to the STM32 board (SWDIO = PA13, SWCLK = PA14, 3.3 V, GND).\n"
        "2. Open STM32CubeIDE and import the folder STM32_PPI_FireBot_Code.\n"
        "3. Press the hammer (Build), then Run.\n"
        "4. Look at the small LED on the board: slow blinking = the program runs.",
        "The robot drives by itself with this program. This PC app only changes its settings and its plan.\n"
        "Very fast blinking means the PC link is switched off in the program (USART2 interrupt).\n"
        "Without CubeIDE: load Binary/PPI_FireBOT_2.1.0.hex with STM32CubeProgrammer."), (
        "បញ្ចូលកម្មវិធីទៅក្នុងរ៉ូបូត",
        "១. ភ្ជាប់ ST-Link ទៅបន្ទះ STM32 (SWDIO = PA13, SWCLK = PA14, 3.3 V, GND)។\n"
        "២. បើក STM32CubeIDE រួចនាំចូលថត STM32_PPI_FireBot_Code។\n"
        "៣. ចុចរូបញញួរ (Build) រួចចុច Run។\n"
        "៤. មើលអំពូល LED តូចលើបន្ទះ៖ ភ្លឹបភ្លែតយឺតៗ = កម្មវិធីដំណើរការ។",
        "រ៉ូបូតបើកបរដោយខ្លួនឯងដោយប្រើកម្មវិធីនេះ។ កម្មវិធីលើកុំព្យូទ័រគ្រាន់តែប្ដូរការកំណត់ និងផែនការរបស់វា។\n"
        "ភ្លឹបភ្លែតលឿនខ្លាំង មានន័យថាការតភ្ជាប់ទៅកុំព្យូទ័រត្រូវបានបិទក្នុងកម្មវិធី (USART2 interrupt)។\n"
        "គ្មាន CubeIDE៖ បញ្ចូលឯកសារ Binary/PPI_FireBOT_2.1.0.hex ដោយប្រើ STM32CubeProgrammer។")),
    Item("connect", (
        "Connect the robot to this app",
        "1. Switch the robot on.\n"
        "2. On the left side choose the COM port, or WIFI for the Wi-Fi board.\n"
        "3. Press CONNECT. The dot becomes green.",
        "After connecting, the app reads all settings and the plan from the robot, so the screen shows what the robot really has.\n"
        "No answer? Close other programs that use the port, and check that TX and RX are crossed."), (
        "ភ្ជាប់រ៉ូបូតទៅកម្មវិធីនេះ",
        "១. បើកភ្លើងរ៉ូបូត។\n"
        "២. នៅខាងឆ្វេង ជ្រើសរើសច្រក COM ឬ WIFI សម្រាប់បន្ទះ Wi-Fi។\n"
        "៣. ចុច CONNECT។ ចំណុចនឹងប្ដូរជាពណ៌បៃតង។",
        "ក្រោយពេលភ្ជាប់ កម្មវិធីអានការកំណត់ និងផែនការទាំងអស់ពីរ៉ូបូត ដូច្នេះអេក្រង់បង្ហាញអ្វីដែលរ៉ូបូតមានពិតប្រាកដ។\n"
        "គ្មានចម្លើយ? សូមបិទកម្មវិធីផ្សេងដែលកំពុងប្រើច្រកនេះ ហើយពិនិត្យថាខ្សែ TX និង RX ភ្ជាប់ខ្វែងគ្នា។"),
        auto=("link",)),
    Item("count", (
        "Choose 5 or 8 line sensors",
        "1. Open 1 SENSORS and press '5 sensors' or '8 sensors'.\n"
        "2. Measure the distance between two sensors, from centre to centre, in mm.\n"
        "3. Type it as 'pitch' in the Calibration tab, and the width of the black line (38 mm).",
        "From these two numbers the robot works out how many sensors one line covers.\n"
        "A few sensors black = the line. More, with an outer one = CROSS line. All of them = STOP BAR."), (
        "ជ្រើសរើសឧបករណ៍ចាប់ខ្សែ ៥ ឬ ៨",
        "១. បើក 1 SENSORS រួចចុច '5 sensors' ឬ '8 sensors'។\n"
        "២. វាស់ចម្ងាយរវាងឧបករណ៍ចាប់ពីរ ពីចំណុចកណ្ដាលទៅកណ្ដាល គិតជា mm។\n"
        "៣. វាយលេខនោះជា 'pitch' ក្នុងផ្ទាំង Calibration និងទទឹងខ្សែខ្មៅ (38 mm)។",
        "ពីលេខទាំងពីរនេះ រ៉ូបូតគណនាថាខ្សែមួយគ្របលើឧបករណ៍ចាប់ប៉ុន្មាន។\n"
        "ខ្មៅពីរបី = ខ្សែធម្មតា។ ខ្មៅច្រើនជាងនេះ និងមានមួយនៅគែម = ខ្សែខ្វែង (CROSS)។ ខ្មៅទាំងអស់ = របារឈប់ (STOP BAR)។"),
        "Mission", "SENSORS", ("pitch",)),
    Item("order", (
        "Check the sensor order",
        "1. Open 1 SENSORS. Put the sensors over white floor.\n"
        "2. Slide a black card under the sensors from RIGHT to LEFT. The circles must light from right to left too.\n"
        "3. If a wrong circle lights: press 'Find the order for me' and do what the yellow text says.",
        "S1 is always the far RIGHT sensor. If the wires are plugged in another order, the robot steers the wrong way.\n"
        "You do not need to change wires: the robot remembers which wire belongs to which place. 5 and 8 sensors have their own order."), (
        "ពិនិត្យលំដាប់ឧបករណ៍ចាប់",
        "១. បើក 1 SENSORS។ ដាក់ឧបករណ៍ចាប់លើកម្រាលពណ៌ស។\n"
        "២. រុញក្រដាសខ្មៅក្រោមឧបករណ៍ចាប់ ពីស្ដាំទៅឆ្វេង។ រង្វង់ក៏ត្រូវភ្លឺពីស្ដាំទៅឆ្វេងដែរ។\n"
        "៣. បើរង្វង់ខុសភ្លឺ៖ ចុច 'Find the order for me' រួចធ្វើតាមអក្សរពណ៌លឿង។",
        "S1 គឺតែងតែជាឧបករណ៍ចាប់ខាងស្ដាំបំផុត។ បើខ្សែភ្លើងដោតខុសលំដាប់ រ៉ូបូតនឹងបត់ខុសទិស។\n"
        "អ្នកមិនចាំបាច់ដោះខ្សែទេ៖ រ៉ូបូតចងចាំថាខ្សែណាជារបស់ទីតាំងណា។ របៀប ៥ និង ៨ មានលំដាប់រៀងៗខ្លួន។"),
        "Mission", "SENSORS", ("sensors",)),
    Item("flame", (
        "Test the flame sensor",
        "1. Without fire, the FLAME lamp at the top must be off.\n"
        "2. Hold a flame about 30 cm in front of the sensor: the FLAME lamp must light up.\n"
        "3. If it is wrong, turn the small screw on the sensor slowly.",
        "At a fire place the robot stops and reads this sensor several times. Only when most readings say 'fire' does it spray.\n"
        "Sunlight and strong lamps can look like fire. Test in the room where you will drive."), (
        "សាកល្បងឧបករណ៍ចាប់អណ្ដាតភ្លើង",
        "១. ពេលគ្មានភ្លើង អំពូល FLAME ខាងលើត្រូវរលត់។\n"
        "២. ដាក់អណ្ដាតភ្លើងប្រហែល 30 cm ពីមុខឧបករណ៍ចាប់៖ អំពូល FLAME ត្រូវភ្លឺ។\n"
        "៣. បើខុស សូមមួលវីសតូចលើឧបករណ៍ចាប់យឺតៗ។",
        "នៅកន្លែងភ្លើង រ៉ូបូតឈប់ ហើយអានឧបករណ៍ចាប់នេះច្រើនដង។ វាបាញ់ទឹកតែពេលការអានភាគច្រើនថា 'មានភ្លើង'។\n"
        "ពន្លឺថ្ងៃ និងអំពូលខ្លាំងអាចមើលទៅដូចភ្លើង។ សូមសាកល្បងក្នុងបន្ទប់ដែលអ្នកនឹងបើករ៉ូបូត។"),
        "Calibration"),
    Item("motors", (
        "Test the motors and the pump",
        "1. LIFT THE WHEELS off the ground.\n"
        "2. Open the Testing tab and press 'Enter TEST mode'.\n"
        "3. Hold the forward button: both wheels must turn forward. Hold left / right and check them too.\n"
        "4. Wrong direction? Switch on 'Invert LEFT motor' or 'Invert RIGHT motor' in All Settings.\n"
        "5. Put water in the tank and press the short pump pulse.",
        "Motors run only while you hold the button. If the link is lost, the robot stops by itself after 1.5 seconds."), (
        "សាកល្បងម៉ូទ័រ និងស្នប់ទឹក",
        "១. លើកកង់ឱ្យផុតពីដី។\n"
        "២. បើកផ្ទាំង Testing រួចចុច 'Enter TEST mode'។\n"
        "៣. សង្កត់ប៊ូតុងទៅមុខ៖ កង់ទាំងពីរត្រូវវិលទៅមុខ។ សង្កត់ឆ្វេង / ស្ដាំ ហើយពិនិត្យដែរ។\n"
        "៤. ខុសទិស? បើក 'Invert LEFT motor' ឬ 'Invert RIGHT motor' ក្នុង All Settings។\n"
        "៥. ដាក់ទឹកក្នុងធុង រួចចុចបាញ់ស្នប់រយៈពេលខ្លី។",
        "ម៉ូទ័រដំណើរការតែពេលអ្នកសង្កត់ប៊ូតុង។ បើដាច់ការតភ្ជាប់ រ៉ូបូតឈប់ដោយខ្លួនឯងក្រោយ 1.5 វិនាទី។"),
        "Testing"),
    Item("line", (
        "Let it follow a line first",
        "1. Put the robot on a long black line.\n"
        "2. Press TUNE RUN on the left. The robot follows the line without counting. Press STOP (or Esc) to end.\n"
        "3. It shakes left and right: make 'Kp base' smaller. It leaves the line in curves: make Kp bigger or the speed lower.",
        "The robot measures how far the line is from the middle (-2 to +2) and corrects with the two motors, 200 times per second.\n"
        "The Smart Tuner tab can search good values for you."), (
        "ឱ្យវារត់តាមខ្សែជាមុនសិន",
        "១. ដាក់រ៉ូបូតលើខ្សែខ្មៅវែងមួយ។\n"
        "២. ចុច TUNE RUN នៅខាងឆ្វេង។ រ៉ូបូតរត់តាមខ្សែដោយមិនរាប់។ ចុច STOP (ឬ Esc) ដើម្បីបញ្ចប់។\n"
        "៣. បើវាញ័រឆ្វេងស្ដាំ៖ បន្ថយ 'Kp base'។ បើវាចេញពីខ្សែនៅផ្លូវកោង៖ បង្កើន Kp ឬបន្ថយល្បឿន។",
        "រ៉ូបូតវាស់ថាខ្សែនៅឆ្ងាយពីកណ្ដាលប៉ុនណា (-2 ដល់ +2) ហើយកែដោយម៉ូទ័រទាំងពីរ 200 ដងក្នុងមួយវិនាទី។\n"
        "ផ្ទាំង Smart Tuner អាចស្វែងរកតម្លៃល្អជំនួសអ្នក។"),
        "Smart Tuner"),
    Item("team", (
        "Choose the team: BLUE or RED",
        "1. Open the Mission tab.\n"
        "2. Press BLUE (Team A) or RED (Team B).",
        "The RED field is the mirror image of the BLUE field. You make only ONE plan: for RED the robot swaps every left and right.\n"
        "With the setting 'side_sw' ON, the coloured button on the robot chooses the team when you press it."), (
        "ជ្រើសរើសក្រុម៖ ខៀវ ឬ ក្រហម",
        "១. បើកផ្ទាំង Mission។\n"
        "២. ចុច BLUE (ក្រុម A) ឬ RED (ក្រុម B)។",
        "ទីលានក្រហមគឺដូចរូបក្នុងកញ្ចក់នៃទីលានខៀវ។ អ្នកធ្វើផែនការតែមួយប៉ុណ្ណោះ៖ សម្រាប់ក្រុមក្រហម រ៉ូបូតប្ដូរឆ្វេង និងស្ដាំដោយខ្លួនឯង។\n"
        "ពេលបើកការកំណត់ 'side_sw' ប៊ូតុងពណ៌លើរ៉ូបូតជាអ្នកជ្រើសរើសក្រុមពេលអ្នកចុចវា។"),
        "Mission", "STEPS", ("side",)),
    Item("plan", (
        "Make the plan: what to do at every line",
        "1. Open 2 STEPS. Every card is one line the robot meets, in order.\n"
        "2. Choose what the sensors see (CROSS line or STOP BAR) and what the robot does then.\n"
        "3. Tick BLUE team / RED team to use the step. No tick = the robot counts the line but drives straight over it.\n"
        "4. At a fire choose: check flame, spray water, U-turn after.\n"
        "5. The line at the top must be green for your team.",
        "The normal plan has 7 counts:\n"
        "1  Junction J: straight on\n"
        "2  Fire 2: stop, check flame, spray until it is out, U-turn\n"
        "3  Junction J: turn to the other fire (BLUE right, RED left)\n"
        "4  T-junction: straight on\n"
        "5  Fire 1: stop, check flame, spray, U-turn\n"
        "6  T-junction: turn to the water (BLUE right, RED left)\n"
        "7  Water stop: wait 3 seconds, then drive to the end of the line in the Safe Zone\n"
        "'check flame' OFF = it always sprays for a fixed time. 'spray water' OFF = it only stops and looks.\n"
        "Only one fire is lit? Choose 'Fire 1 only' or 'Fire 2 only' at the bottom."), (
        "ធ្វើផែនការ៖ ត្រូវធ្វើអ្វីនៅគ្រប់ខ្សែ",
        "១. បើក 2 STEPS។ កាតមួយ = ខ្សែមួយដែលរ៉ូបូតជួប តាមលំដាប់។\n"
        "២. ជ្រើសរើសអ្វីដែលឧបករណ៍ចាប់ឃើញ (CROSS line ឬ STOP BAR) និងអ្វីដែលរ៉ូបូតត្រូវធ្វើ។\n"
        "៣. គូសធីក BLUE team / RED team ដើម្បីប្រើជំហាននោះ។ មិនគូស = រ៉ូបូតរាប់ខ្សែ តែបើកត្រង់កាត់។\n"
        "៤. នៅកន្លែងភ្លើង ជ្រើសរើស៖ check flame (ពិនិត្យភ្លើង), spray water (បាញ់ទឹក), U-turn after (បត់ត្រឡប់)។\n"
        "៥. អក្សរខាងលើត្រូវមានពណ៌បៃតងសម្រាប់ក្រុមរបស់អ្នក។",
        "ផែនការធម្មតាមាន ៧ លំដាប់៖\n"
        "1  ផ្លូវខ្វែង J៖ ទៅត្រង់\n"
        "2  ភ្លើង 2៖ ឈប់ ពិនិត្យភ្លើង បាញ់ទឹករហូតដល់រលត់ បត់ត្រឡប់\n"
        "3  ផ្លូវខ្វែង J៖ បត់ទៅភ្លើងមួយទៀត (ខៀវបត់ស្ដាំ ក្រហមបត់ឆ្វេង)\n"
        "4  ផ្លូវបំបែក T៖ ទៅត្រង់\n"
        "5  ភ្លើង 1៖ ឈប់ ពិនិត្យភ្លើង បាញ់ទឹក បត់ត្រឡប់\n"
        "6  ផ្លូវបំបែក T៖ បត់ទៅកន្លែងទឹក (ខៀវបត់ស្ដាំ ក្រហមបត់ឆ្វេង)\n"
        "7  កន្លែងទឹក៖ ឈប់ 3 វិនាទី រួចបើកទៅចុងខ្សែក្នុងតំបន់សុវត្ថិភាព\n"
        "ពាក្យក្នុងបញ្ជីជ្រើសរើស៖ Drive straight = ទៅត្រង់, Turn = បត់, Put out the fire = ពន្លត់ភ្លើង, Stop and wait = ឈប់រង់ចាំ,\n"
        "Stop, then go to the Safe Zone = ឈប់ រួចទៅតំបន់សុវត្ថិភាព, Stop here = បញ្ចប់, BLUE left / RED right = ខៀវឆ្វេង / ក្រហមស្ដាំ\n"
        "បិទ 'check flame' = វាបាញ់ទឹកជានិច្ចតាមពេលកំណត់។ បិទ 'spray water' = វាគ្រាន់តែឈប់ហើយមើល។\n"
        "មានភ្លើងតែមួយ? ជ្រើសរើស 'Fire 1 only' ឬ 'Fire 2 only' នៅខាងក្រោម។"),
        "Mission", "STEPS", ("routeBLUE", "routeRED")),
    Item("field", (
        "Look at the field",
        "1. Open 3 FIELD and choose your board size, or type width and length.\n"
        "2. Compare the numbers in the circles with the cards of 2 STEPS.",
        "The picture shows at which line every count happens. The numbers on the edges are centimetres for marking the boards.\n"
        "The field size is only for the picture. The robot counts lines, it does not measure distance."), (
        "មើលទីលាន",
        "១. បើក 3 FIELD រួចជ្រើសរើសទំហំក្ដារ ឬវាយទទឹង និងបណ្ដោយ។\n"
        "២. ប្រៀបធៀបលេខក្នុងរង្វង់ជាមួយកាតក្នុង 2 STEPS។",
        "រូបភាពបង្ហាញថាលំដាប់នីមួយៗកើតឡើងនៅខ្សែណា។ លេខនៅតាមគែមគិតជាសង់ទីម៉ែត្រ សម្រាប់គូសលើក្ដារ។\n"
        "ទំហំទីលានគ្រាន់តែសម្រាប់រូបភាពប៉ុណ្ណោះ។ រ៉ូបូតរាប់ខ្សែ វាមិនវាស់ចម្ងាយទេ។"),
        "Mission", "FIELD"),
    Item("send", (
        "Send the plan and save it",
        "1. In the Mission tab press 'Send table'.\n"
        "2. On the left press 'Save to robot EEPROM'.",
        "'Send' puts the plan in the robot now. 'Save' keeps it when the battery is taken out.\n"
        "Also press 'Save profile (PC file)' to keep a copy of all settings on this PC."), (
        "ផ្ញើផែនការ ហើយរក្សាទុក",
        "១. ក្នុងផ្ទាំង Mission ចុច 'Send table'។\n"
        "២. នៅខាងឆ្វេង ចុច 'Save to robot EEPROM'។",
        "'Send' ដាក់ផែនការទៅក្នុងរ៉ូបូតភ្លាមៗ។ 'Save' រក្សាវាទុកទោះបីដកថ្មចេញក៏ដោយ។\n"
        "សូមចុច 'Save profile (PC file)' ដែរ ដើម្បីទុកច្បាប់ចម្លងនៃការកំណត់លើកុំព្យូទ័រ។"),
        "Mission", "STEPS", ("sent", "saved")),
    Item("check", (
        "Read the check list",
        "1. Open 4 CHECK.\n"
        "2. Fix every red line. The text says what to do, and 'Open' brings you to the right place.\n"
        "3. When the top line says READY, you can drive.",
        "The app compares the screen with the robot, follows your plan over the field for both teams, and watches the sensors.\n"
        "It cannot see everything: battery, water and loose wheels you must check yourself."), (
        "អានបញ្ជីពិនិត្យ",
        "១. បើក 4 CHECK។\n"
        "២. កែគ្រប់បន្ទាត់ពណ៌ក្រហម។ អក្សរប្រាប់ថាត្រូវធ្វើអ្វី ហើយ 'Open' នាំអ្នកទៅកន្លែងត្រឹមត្រូវ។\n"
        "៣. ពេលបន្ទាត់ខាងលើបង្ហាញ «រួចរាល់» (READY) អ្នកអាចចាប់ផ្ដើមបាន។",
        "កម្មវិធីប្រៀបធៀបអេក្រង់ជាមួយរ៉ូបូត ដើរតាមផែនការលើទីលានសម្រាប់ក្រុមទាំងពីរ និងតាមដានឧបករណ៍ចាប់។\n"
        "វាមិនអាចឃើញអ្វីៗទាំងអស់ទេ៖ ថ្ម ទឹក និងកង់រលុង អ្នកត្រូវពិនិត្យដោយខ្លួនឯង។"),
        "Mission", "CHECK", ("*",)),
    Item("start", (
        "Start the mission",
        "1. Put the robot on the START line, looking toward the fires.\n"
        "2. Press the RED or BLUE button on the robot, or START MISSION here.\n"
        "3. Watch 2 STEPS: the yellow card is what the robot waits for now.\n"
        "4. STOP: press the button on the robot again, or STOP / Esc here.",
        "Robot was put back by the referee: choose 'Start at count' and press 'JUMP to start count'.\n"
        "Robot waits for something that will not come: press 'SKIP this step'.\n"
        "LINE_LOST = it did not find the line again. Check the sensor order, lower the speed, clean the floor.\n"
        "FIRE_NOT_OUT = it sprayed the longest allowed time and still saw fire. It continues the mission.\n"
        "PC_LINK_LOST = the link was lost during a test from the PC. A mission does not need the PC."), (
        "ចាប់ផ្ដើមបេសកកម្ម",
        "១. ដាក់រ៉ូបូតលើខ្សែ START ឱ្យបែរមុខទៅរកភ្លើង។\n"
        "២. ចុចប៊ូតុងក្រហម ឬខៀវលើរ៉ូបូត ឬ START MISSION នៅទីនេះ។\n"
        "៣. មើល 2 STEPS៖ កាតពណ៌លឿងគឺជាអ្វីដែលរ៉ូបូតកំពុងរង់ចាំ។\n"
        "៤. បញ្ឈប់៖ ចុចប៊ូតុងលើរ៉ូបូតម្ដងទៀត ឬ STOP / Esc នៅទីនេះ។",
        "អាជ្ញាកណ្ដាលដាក់រ៉ូបូតឡើងវិញ៖ ជ្រើសរើស 'Start at count' រួចចុច 'JUMP to start count'។\n"
        "រ៉ូបូតរង់ចាំអ្វីដែលមិនមកដល់៖ ចុច 'SKIP this step'។\n"
        "LINE_LOST = វារកខ្សែមិនឃើញវិញ។ ពិនិត្យលំដាប់ឧបករណ៍ចាប់ បន្ថយល្បឿន សម្អាតកម្រាល។\n"
        "FIRE_NOT_OUT = វាបានបាញ់ទឹកអស់ពេលកំណត់ ហើយនៅតែឃើញភ្លើង។ វាបន្តបេសកកម្ម។\n"
        "PC_LINK_LOST = ដាច់ការតភ្ជាប់ពេលសាកល្បងពីកុំព្យូទ័រ។ បេសកកម្មមិនត្រូវការកុំព្យូទ័រទេ។"),
        "Mission", "STEPS"),
]
WORDS = {
    "en": dict(do="DO THIS", how="HOW IT WORKS", open="Open this page", did="I did this", undo="Not done yet", next="Next  ▶", back="◀  Back",
               auto="The app ticks this step by itself.", done="done", of="steps done"),
    "km": dict(do="ធ្វើដូចនេះ", how="របៀបដំណើរការ", open="បើកទំព័រនេះ", did="ខ្ញុំបានធ្វើរួច", undo="មិនទាន់រួច", next="បន្ទាប់", back="ថយក្រោយ",
               auto="កម្មវិធីគូសជំហាននេះដោយខ្លួនឯង។", done="រួចរាល់", of="ជំហានបានធ្វើរួច"),
}


# Names of buttons and pages as they are written in the texts -> their key in km.json.  In the Khmer app the button is
# called something else, so the guide shows the name that is really on the screen.
ON_SCREEN = {k: k for k in (
    "1 SENSORS", "2 STEPS", "3 FIELD", "4 CHECK", "5 sensors", "8 sensors", "Find the order for me", "BLUE team", "RED team", "check flame",
    "spray water", "U-turn after", "Send table", "Save profile (PC file)", "Enter TEST mode", "Start at count", "JUMP to start count",
    "SKIP this step", "All Settings", "Smart Tuner", "Calibration", "Testing", "Mission", "CONNECT", "FLAME")}
ON_SCREEN.update({"TUNE RUN": "∞  TUNE RUN (no stop)", "START MISSION": "▶  START MISSION", "STOP / Esc": "■  STOP   (Esc)", "STOP (": "■  STOP   (Esc)",
                  "Save to robot EEPROM": "▣ Save to robot EEPROM", "BLUE (": "BLUE  (Team A)", "RED (": "RED  (Team B, mirror)",
                  "'Open'": "Open", "'Send'": "Send"})
_NAMES = re.compile("|".join(r"(?<![A-Za-z])" + re.escape(k) + (r"(?![A-Za-z])" if k[-1].isalpha() else "")
                             for k in sorted(ON_SCREEN, key=len, reverse=True)))


def on_screen(text):
    """Write every button name the way this app shows it now (nothing changes while the app is in English)."""
    if i18n.language() == "en":
        return text

    def name(m):
        shown = re.sub(r"\s*\(.*?\)|[^\w\s\u1780-\u17ff-]", "", tr(ON_SCREEN[m[0]])) if m[0] not in ("Save profile (PC file)",) else tr(m[0])
        tail = " (" if m[0].endswith("(") else " / Esc" if m[0].endswith("Esc") else ""
        return shown.strip() + tail
    return re.sub(r"([^\s,(]+) \(\1\)", r"\1", _NAMES.sub(name, text))       # "name (same name)" -> "name"


def finished(item, results, by_hand):
    """Is this step done?  `results` = list of checks.Check, `by_hand` = keys the user ticked."""
    if not item.auto:
        return item.key in by_hand
    if item.auto == ("*",):
        return checks.summary(results)[0] in (checks.OK, checks.WARN)
    states = {c.key: c.state for c in results}
    if states.get("link") in (checks.BAD, checks.WAIT):          # without the robot nothing is known for sure
        return False
    return all(states.get(k) in ((checks.OK,) if k == "saved" else (checks.OK, checks.WARN)) for k in item.auto)


class GuideTab:
    def __init__(self, app, tab):
        self.app = app
        self.lang = app.settings.get("guide_language") or i18n.language()
        self.index = 0
        self.shown = None
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(tab, fg_color=CARD)
        head.grid(row=0, column=0, columnspan=2, sticky="ew", padx=4, pady=4)
        self.progress = KLabel(head, text="", font=FONT_B, text_color=CYAN, anchor="w")
        self.progress.pack(side="left", padx=12, pady=8)
        self.lang_btn = {}
        for key, text in (("km", "ខ្មែរ"), ("en", "English")):
            self.lang_btn[key] = button(head, text, GRID, lambda k=key: self.set_language(k), width=90, height=28)
            self.lang_btn[key].pack(side="right", padx=(0, 6))
        left = ctk.CTkScrollableFrame(tab, fg_color=CARD, width=330)
        left.grid(row=1, column=0, sticky="nsew", padx=4, pady=(0, 4))
        self.items = [button(left, "", CARD, lambda i=i: self.show(i), anchor="w", height=36, width=320) for i in range(len(GUIDE))]
        for b in self.items:
            b.pack(fill="x", pady=1)
        right = ctk.CTkFrame(tab, fg_color=CARD)
        right.grid(row=1, column=1, sticky="nsew", padx=(0, 4), pady=(0, 4))
        self.title = KLabel(right, text="", font=("Segoe UI", 20, "bold"), anchor="w")
        self.title.pack(fill="x", padx=16, pady=(14, 4))
        foot = ctk.CTkFrame(right, fg_color="transparent")
        foot.pack(side="bottom", fill="x", padx=12, pady=12)
        self.back_btn = button(foot, "", GRID, lambda: self.show(self.index - 1), width=110, height=38)
        self.back_btn.pack(side="left")
        self.next_btn = button(foot, "", BLUE, lambda: self.show(self.index + 1), width=120, height=38)
        self.next_btn.pack(side="right")
        self.open_btn = button(foot, "", CYAN, self.open_page, width=170, height=38)
        self.did_btn = button(foot, "", GREEN, self.toggle_done, width=170, height=38)
        self.auto_note = KLabel(foot, text="", text_color=DIM)
        body = ctk.CTkScrollableFrame(right, fg_color=BG)
        body.pack(fill="both", expand=True, padx=12)
        opts = dict(anchor="w", justify="left", wraplength=820, font=("Segoe UI", 15))
        self.do_head = KLabel(body, text="", font=FONT_B, text_color=YELLOW, anchor="w")
        self.do_text = KLabel(body, text="", **opts)
        self.how_head = KLabel(body, text="", font=FONT_B, text_color=CYAN, anchor="w")
        self.how_text = KLabel(body, text="", text_color=TEXT, **opts)
        for w, pad in ((self.do_head, (10, 2)), (self.do_text, (0, 10)), (self.how_head, (10, 2)), (self.how_text, (0, 14))):
            w.pack(fill="x", padx=14, pady=pad)
        body.bind("<Configure>", lambda e: self._wrap(e.width), add="+")
        self.body = body
        self.show(0)
        self._loop()

    def _wrap(self, width):
        wrap = max(300, int(width / self.do_text._get_widget_scaling()) - 60)
        if abs(wrap - self.do_text.cget("wraplength")) > 10:
            self.do_text.configure(wraplength=wrap)
            self.how_text.configure(wraplength=wrap)

    def by_hand(self):
        return set(self.app.settings.get("guide_done") or [])

    def set_language(self, lang):
        self.lang = lang
        self.app.settings.set(guide_language=lang)
        self.show(self.index)

    def show(self, i):
        self.index = max(0, min(len(GUIDE) - 1, i))
        item, w = GUIDE[self.index], WORDS[self.lang]
        title, do, how = (on_screen(t) for t in getattr(item, self.lang))
        self.title.configure(text=f"{self.index + 1}.  {title}")
        self.do_head.configure(text=w["do"])
        self.do_text.configure(text=do)
        self.how_head.configure(text=w["how"])
        self.how_text.configure(text=how)
        self.back_btn.configure(text=w["back"], state="normal" if self.index else "disabled")
        self.next_btn.configure(text=w["next"], state="normal" if self.index < len(GUIDE) - 1 else "disabled")
        for b in (self.open_btn, self.did_btn, self.auto_note):
            b.pack_forget()
        if item.tab:
            self.open_btn.configure(text=w["open"])
            self.open_btn.pack(side="left", padx=8)
        if item.auto:
            self.auto_note.configure(text=w["auto"])
            self.auto_note.pack(side="left", padx=8)
        else:
            self.did_btn.pack(side="left")
        self.body._parent_canvas.yview_moveto(0)
        self.refresh(True)

    def open_page(self):
        item = GUIDE[self.index]
        self.app.open_tab(item.tab)
        if item.view:
            self.app.mission.show_view(item.view)

    def toggle_done(self):
        self.app.settings.set(guide_done=sorted(self.by_hand() ^ {GUIDE[self.index].key}))
        self.refresh(True)

    def refresh(self, force=False):
        results, hand = checks.run(self.app.mission.situation()), self.by_hand()
        done = [finished(item, results, hand) for item in GUIDE]
        if done == self.shown and not force:
            return
        self.shown, w = done, WORDS[self.lang]
        self.progress.configure(text=f"{sum(done)} / {len(done)}  {w['of']}")
        for i, (b, item) in enumerate(zip(self.items, GUIDE)):
            b.configure(text=f"{'✔' if done[i] else '○'}  {i + 1}. {getattr(item, self.lang)[0]}",
                        fg_color=BLUE if i == self.index else CARD, text_color=GREEN if done[i] and i != self.index else "white")
        for key, b in self.lang_btn.items():
            b.configure(fg_color=BLUE if key == self.lang else GRID)
        ok = done[self.index]
        self.did_btn.configure(text=w["undo"] if ok else w["did"], fg_color=ORANGE if ok else GREEN)

    def _loop(self):
        try:
            if self.title.winfo_ismapped():
                self.refresh()
        finally:
            self.title.after(700, self._loop)


def markdown():
    out = ["# Setup guide / មគ្គុទ្ទេសក៍រៀបចំ", "", "The same text is in the app, tab **Setup Guide**. "
           "(Made from `firebot/guide.py` with `python -m firebot.guide`.)", ""]
    for lang, name in (("en", "English"), ("km", "ខ្មែរ")):
        out += [f"# {name}", ""]
        for i, item in enumerate(GUIDE, 1):
            title, do, how = getattr(item, lang)
            out += [f"## {i}. {title}", "", f"**{WORDS[lang]['do']}**", "", do.replace("\n", "  \n"), "",
                    f"**{WORDS[lang]['how']}**", "", how.replace("\n", "  \n"), ""]
    return "\n".join(out)


if __name__ == "__main__":
    from pathlib import Path
    target = Path(__file__).resolve().parent.parent / "docs" / "SETUP_GUIDE.md"
    target.write_text(markdown(), encoding="utf-8")
    print("wrote", target)
