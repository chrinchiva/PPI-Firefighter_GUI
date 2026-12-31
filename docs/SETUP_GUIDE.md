# Setup guide / មគ្គុទ្ទេសក៍រៀបចំ

The same text is in the app, tab **Setup Guide**. (Made from `firebot/guide.py` with `python -m firebot.guide`.)

# English

## 1. Put the program in the robot

**DO THIS**

1. Connect the ST-Link to the STM32 board (SWDIO = PA13, SWCLK = PA14, 3.3 V, GND).  
2. Open STM32CubeIDE and import the folder STM32_PPI_FireBot_Code.  
3. Press the hammer (Build), then Run.  
4. Look at the small LED on the board: slow blinking = the program runs.

**HOW IT WORKS**

The robot drives by itself with this program. This PC app only changes its settings and its plan.  
Very fast blinking means the PC link is switched off in the program (USART2 interrupt).  
Without CubeIDE: load Binary/PPI_FireBOT_2.1.0.hex with STM32CubeProgrammer.

## 2. Connect the robot to this app

**DO THIS**

1. Switch the robot on.  
2. On the left side choose the COM port, or WIFI for the Wi-Fi board.  
3. Press CONNECT. The dot becomes green.

**HOW IT WORKS**

After connecting, the app reads all settings and the plan from the robot, so the screen shows what the robot really has.  
No answer? Close other programs that use the port, and check that TX and RX are crossed.

## 3. Choose 5 or 8 line sensors

**DO THIS**

1. Open 1 SENSORS and press '5 sensors' or '8 sensors'.  
2. Measure the distance between two sensors, from centre to centre, in mm.  
3. Type it as 'pitch' in the Calibration tab, and the width of the black line (38 mm).

**HOW IT WORKS**

From these two numbers the robot works out how many sensors one line covers.  
A few sensors black = the line. More, with an outer one = CROSS line. All of them = STOP BAR.

## 4. Check the sensor order

**DO THIS**

1. Open 1 SENSORS. Put the sensors over white floor.  
2. Slide a black card under the sensors from RIGHT to LEFT. The circles must light from right to left too.  
3. If a wrong circle lights: press 'Find the order for me' and do what the yellow text says.

**HOW IT WORKS**

S1 is always the far RIGHT sensor. If the wires are plugged in another order, the robot steers the wrong way.  
You do not need to change wires: the robot remembers which wire belongs to which place. 5 and 8 sensors have their own order.

## 5. Test the flame sensor

**DO THIS**

1. Without fire, the FLAME lamp at the top must be off.  
2. Hold a flame about 30 cm in front of the sensor: the FLAME lamp must light up.  
3. If it is wrong, turn the small screw on the sensor slowly.

**HOW IT WORKS**

At a fire place the robot stops and reads this sensor several times. Only when most readings say 'fire' does it spray.  
Sunlight and strong lamps can look like fire. Test in the room where you will drive.

## 6. Test the motors and the pump

**DO THIS**

1. LIFT THE WHEELS off the ground.  
2. Open the Testing tab and press 'Enter TEST mode'.  
3. Hold the forward button: both wheels must turn forward. Hold left / right and check them too.  
4. Wrong direction? Switch on 'Invert LEFT motor' or 'Invert RIGHT motor' in All Settings.  
5. Put water in the tank and press the short pump pulse.

**HOW IT WORKS**

Motors run only while you hold the button. If the link is lost, the robot stops by itself after 1.5 seconds.

## 7. Let it follow a line first

**DO THIS**

1. Put the robot on a long black line.  
2. Press TUNE RUN on the left. The robot follows the line without counting. Press STOP (or Esc) to end.  
3. It shakes left and right: make 'Kp base' smaller. It leaves the line in curves: make Kp bigger or the speed lower.

**HOW IT WORKS**

The robot measures how far the line is from the middle (-2 to +2) and corrects with the two motors, 200 times per second.  
The Smart Tuner tab can search good values for you.

## 8. Choose the team: BLUE or RED

**DO THIS**

1. Open the Mission tab.  
2. Press BLUE (Team A) or RED (Team B).

**HOW IT WORKS**

The RED field is the mirror image of the BLUE field. You make only ONE plan: for RED the robot swaps every left and right.  
With the setting 'side_sw' ON, the coloured button on the robot chooses the team when you press it.

## 9. Make the plan: what to do at every line

**DO THIS**

1. Open 2 STEPS. Every card is one line the robot meets, in order.  
2. Choose what the sensors see (CROSS line or STOP BAR) and what the robot does then.  
3. Tick BLUE team / RED team to use the step. No tick = the robot counts the line but drives straight over it.  
4. At a fire choose: check flame, spray water, U-turn after.  
5. The line at the top must be green for your team.

**HOW IT WORKS**

The normal plan has 7 counts:  
1  Junction J: straight on  
2  Fire 2: stop, check flame, spray until it is out, U-turn  
3  Junction J: turn to the other fire (BLUE right, RED left)  
4  T-junction: straight on  
5  Fire 1: stop, check flame, spray, U-turn  
6  T-junction: turn to the water (BLUE right, RED left)  
7  Water stop: wait 3 seconds, then drive to the end of the line in the Safe Zone  
'check flame' OFF = it always sprays for a fixed time. 'spray water' OFF = it only stops and looks.  
Only one fire is lit? Choose 'Fire 1 only' or 'Fire 2 only' at the bottom.

## 10. Look at the field

**DO THIS**

1. Open 3 FIELD and choose your board size, or type width and length.  
2. Compare the numbers in the circles with the cards of 2 STEPS.

**HOW IT WORKS**

The picture shows at which line every count happens. The numbers on the edges are centimetres for marking the boards.  
The field size is only for the picture. The robot counts lines, it does not measure distance.

## 11. Send the plan and save it

**DO THIS**

1. In the Mission tab press 'Send table'.  
2. On the left press 'Save to robot EEPROM'.

**HOW IT WORKS**

'Send' puts the plan in the robot now. 'Save' keeps it when the battery is taken out.  
Also press 'Save profile (PC file)' to keep a copy of all settings on this PC.

## 12. Read the check list

**DO THIS**

1. Open 4 CHECK.  
2. Fix every red line. The text says what to do, and 'Open' brings you to the right place.  
3. When the top line says READY, you can drive.

**HOW IT WORKS**

The app compares the screen with the robot, follows your plan over the field for both teams, and watches the sensors.  
It cannot see everything: battery, water and loose wheels you must check yourself.

## 13. Start the mission

**DO THIS**

1. Put the robot on the START line, looking toward the fires.  
2. Press the RED or BLUE button on the robot, or START MISSION here.  
3. Watch 2 STEPS: the yellow card is what the robot waits for now.  
4. STOP: press the button on the robot again, or STOP / Esc here.

**HOW IT WORKS**

Robot was put back by the referee: choose 'Start at count' and press 'JUMP to start count'.  
Robot waits for something that will not come: press 'SKIP this step'.  
LINE_LOST = it did not find the line again. Check the sensor order, lower the speed, clean the floor.  
FIRE_NOT_OUT = it sprayed the longest allowed time and still saw fire. It continues the mission.  
PC_LINK_LOST = the link was lost during a test from the PC. A mission does not need the PC.

# ខ្មែរ

## 1. បញ្ចូលកម្មវិធីទៅក្នុងរ៉ូបូត

**ធ្វើដូចនេះ**

១. ភ្ជាប់ ST-Link ទៅបន្ទះ STM32 (SWDIO = PA13, SWCLK = PA14, 3.3 V, GND)។  
២. បើក STM32CubeIDE រួចនាំចូលថត STM32_PPI_FireBot_Code។  
៣. ចុចរូបញញួរ (Build) រួចចុច Run។  
៤. មើលអំពូល LED តូចលើបន្ទះ៖ ភ្លឹបភ្លែតយឺតៗ = កម្មវិធីដំណើរការ។

**របៀបដំណើរការ**

រ៉ូបូតបើកបរដោយខ្លួនឯងដោយប្រើកម្មវិធីនេះ។ កម្មវិធីលើកុំព្យូទ័រគ្រាន់តែប្ដូរការកំណត់ និងផែនការរបស់វា។  
ភ្លឹបភ្លែតលឿនខ្លាំង មានន័យថាការតភ្ជាប់ទៅកុំព្យូទ័រត្រូវបានបិទក្នុងកម្មវិធី (USART2 interrupt)។  
គ្មាន CubeIDE៖ បញ្ចូលឯកសារ Binary/PPI_FireBOT_2.1.0.hex ដោយប្រើ STM32CubeProgrammer។

## 2. ភ្ជាប់រ៉ូបូតទៅកម្មវិធីនេះ

**ធ្វើដូចនេះ**

១. បើកភ្លើងរ៉ូបូត។  
២. នៅខាងឆ្វេង ជ្រើសរើសច្រក COM ឬ WIFI សម្រាប់បន្ទះ Wi-Fi។  
៣. ចុច CONNECT។ ចំណុចនឹងប្ដូរជាពណ៌បៃតង។

**របៀបដំណើរការ**

ក្រោយពេលភ្ជាប់ កម្មវិធីអានការកំណត់ និងផែនការទាំងអស់ពីរ៉ូបូត ដូច្នេះអេក្រង់បង្ហាញអ្វីដែលរ៉ូបូតមានពិតប្រាកដ។  
គ្មានចម្លើយ? សូមបិទកម្មវិធីផ្សេងដែលកំពុងប្រើច្រកនេះ ហើយពិនិត្យថាខ្សែ TX និង RX ភ្ជាប់ខ្វែងគ្នា។

## 3. ជ្រើសរើសឧបករណ៍ចាប់ខ្សែ ៥ ឬ ៨

**ធ្វើដូចនេះ**

១. បើក 1 SENSORS រួចចុច '5 sensors' ឬ '8 sensors'។  
២. វាស់ចម្ងាយរវាងឧបករណ៍ចាប់ពីរ ពីចំណុចកណ្ដាលទៅកណ្ដាល គិតជា mm។  
៣. វាយលេខនោះជា 'pitch' ក្នុងផ្ទាំង Calibration និងទទឹងខ្សែខ្មៅ (38 mm)។

**របៀបដំណើរការ**

ពីលេខទាំងពីរនេះ រ៉ូបូតគណនាថាខ្សែមួយគ្របលើឧបករណ៍ចាប់ប៉ុន្មាន។  
ខ្មៅពីរបី = ខ្សែធម្មតា។ ខ្មៅច្រើនជាងនេះ និងមានមួយនៅគែម = ខ្សែខ្វែង (CROSS)។ ខ្មៅទាំងអស់ = របារឈប់ (STOP BAR)។

## 4. ពិនិត្យលំដាប់ឧបករណ៍ចាប់

**ធ្វើដូចនេះ**

១. បើក 1 SENSORS។ ដាក់ឧបករណ៍ចាប់លើកម្រាលពណ៌ស។  
២. រុញក្រដាសខ្មៅក្រោមឧបករណ៍ចាប់ ពីស្ដាំទៅឆ្វេង។ រង្វង់ក៏ត្រូវភ្លឺពីស្ដាំទៅឆ្វេងដែរ។  
៣. បើរង្វង់ខុសភ្លឺ៖ ចុច 'Find the order for me' រួចធ្វើតាមអក្សរពណ៌លឿង។

**របៀបដំណើរការ**

S1 គឺតែងតែជាឧបករណ៍ចាប់ខាងស្ដាំបំផុត។ បើខ្សែភ្លើងដោតខុសលំដាប់ រ៉ូបូតនឹងបត់ខុសទិស។  
អ្នកមិនចាំបាច់ដោះខ្សែទេ៖ រ៉ូបូតចងចាំថាខ្សែណាជារបស់ទីតាំងណា។ របៀប ៥ និង ៨ មានលំដាប់រៀងៗខ្លួន។

## 5. សាកល្បងឧបករណ៍ចាប់អណ្ដាតភ្លើង

**ធ្វើដូចនេះ**

១. ពេលគ្មានភ្លើង អំពូល FLAME ខាងលើត្រូវរលត់។  
២. ដាក់អណ្ដាតភ្លើងប្រហែល 30 cm ពីមុខឧបករណ៍ចាប់៖ អំពូល FLAME ត្រូវភ្លឺ។  
៣. បើខុស សូមមួលវីសតូចលើឧបករណ៍ចាប់យឺតៗ។

**របៀបដំណើរការ**

នៅកន្លែងភ្លើង រ៉ូបូតឈប់ ហើយអានឧបករណ៍ចាប់នេះច្រើនដង។ វាបាញ់ទឹកតែពេលការអានភាគច្រើនថា 'មានភ្លើង'។  
ពន្លឺថ្ងៃ និងអំពូលខ្លាំងអាចមើលទៅដូចភ្លើង។ សូមសាកល្បងក្នុងបន្ទប់ដែលអ្នកនឹងបើករ៉ូបូត។

## 6. សាកល្បងម៉ូទ័រ និងស្នប់ទឹក

**ធ្វើដូចនេះ**

១. លើកកង់ឱ្យផុតពីដី។  
២. បើកផ្ទាំង Testing រួចចុច 'Enter TEST mode'។  
៣. សង្កត់ប៊ូតុងទៅមុខ៖ កង់ទាំងពីរត្រូវវិលទៅមុខ។ សង្កត់ឆ្វេង / ស្ដាំ ហើយពិនិត្យដែរ។  
៤. ខុសទិស? បើក 'Invert LEFT motor' ឬ 'Invert RIGHT motor' ក្នុង All Settings។  
៥. ដាក់ទឹកក្នុងធុង រួចចុចបាញ់ស្នប់រយៈពេលខ្លី។

**របៀបដំណើរការ**

ម៉ូទ័រដំណើរការតែពេលអ្នកសង្កត់ប៊ូតុង។ បើដាច់ការតភ្ជាប់ រ៉ូបូតឈប់ដោយខ្លួនឯងក្រោយ 1.5 វិនាទី។

## 7. ឱ្យវារត់តាមខ្សែជាមុនសិន

**ធ្វើដូចនេះ**

១. ដាក់រ៉ូបូតលើខ្សែខ្មៅវែងមួយ។  
២. ចុច TUNE RUN នៅខាងឆ្វេង។ រ៉ូបូតរត់តាមខ្សែដោយមិនរាប់។ ចុច STOP (ឬ Esc) ដើម្បីបញ្ចប់។  
៣. បើវាញ័រឆ្វេងស្ដាំ៖ បន្ថយ 'Kp base'។ បើវាចេញពីខ្សែនៅផ្លូវកោង៖ បង្កើន Kp ឬបន្ថយល្បឿន។

**របៀបដំណើរការ**

រ៉ូបូតវាស់ថាខ្សែនៅឆ្ងាយពីកណ្ដាលប៉ុនណា (-2 ដល់ +2) ហើយកែដោយម៉ូទ័រទាំងពីរ 200 ដងក្នុងមួយវិនាទី។  
ផ្ទាំង Smart Tuner អាចស្វែងរកតម្លៃល្អជំនួសអ្នក។

## 8. ជ្រើសរើសក្រុម៖ ខៀវ ឬ ក្រហម

**ធ្វើដូចនេះ**

១. បើកផ្ទាំង Mission។  
២. ចុច BLUE (ក្រុម A) ឬ RED (ក្រុម B)។

**របៀបដំណើរការ**

ទីលានក្រហមគឺដូចរូបក្នុងកញ្ចក់នៃទីលានខៀវ។ អ្នកធ្វើផែនការតែមួយប៉ុណ្ណោះ៖ សម្រាប់ក្រុមក្រហម រ៉ូបូតប្ដូរឆ្វេង និងស្ដាំដោយខ្លួនឯង។  
ពេលបើកការកំណត់ 'side_sw' ប៊ូតុងពណ៌លើរ៉ូបូតជាអ្នកជ្រើសរើសក្រុមពេលអ្នកចុចវា។

## 9. ធ្វើផែនការ៖ ត្រូវធ្វើអ្វីនៅគ្រប់ខ្សែ

**ធ្វើដូចនេះ**

១. បើក 2 STEPS។ កាតមួយ = ខ្សែមួយដែលរ៉ូបូតជួប តាមលំដាប់។  
២. ជ្រើសរើសអ្វីដែលឧបករណ៍ចាប់ឃើញ (CROSS line ឬ STOP BAR) និងអ្វីដែលរ៉ូបូតត្រូវធ្វើ។  
៣. គូសធីក BLUE team / RED team ដើម្បីប្រើជំហាននោះ។ មិនគូស = រ៉ូបូតរាប់ខ្សែ តែបើកត្រង់កាត់។  
៤. នៅកន្លែងភ្លើង ជ្រើសរើស៖ check flame (ពិនិត្យភ្លើង), spray water (បាញ់ទឹក), U-turn after (បត់ត្រឡប់)។  
៥. អក្សរខាងលើត្រូវមានពណ៌បៃតងសម្រាប់ក្រុមរបស់អ្នក។

**របៀបដំណើរការ**

ផែនការធម្មតាមាន ៧ លំដាប់៖  
1  ផ្លូវខ្វែង J៖ ទៅត្រង់  
2  ភ្លើង 2៖ ឈប់ ពិនិត្យភ្លើង បាញ់ទឹករហូតដល់រលត់ បត់ត្រឡប់  
3  ផ្លូវខ្វែង J៖ បត់ទៅភ្លើងមួយទៀត (ខៀវបត់ស្ដាំ ក្រហមបត់ឆ្វេង)  
4  ផ្លូវបំបែក T៖ ទៅត្រង់  
5  ភ្លើង 1៖ ឈប់ ពិនិត្យភ្លើង បាញ់ទឹក បត់ត្រឡប់  
6  ផ្លូវបំបែក T៖ បត់ទៅកន្លែងទឹក (ខៀវបត់ស្ដាំ ក្រហមបត់ឆ្វេង)  
7  កន្លែងទឹក៖ ឈប់ 3 វិនាទី រួចបើកទៅចុងខ្សែក្នុងតំបន់សុវត្ថិភាព  
ពាក្យក្នុងបញ្ជីជ្រើសរើស៖ Drive straight = ទៅត្រង់, Turn = បត់, Put out the fire = ពន្លត់ភ្លើង, Stop and wait = ឈប់រង់ចាំ,  
Stop, then go to the Safe Zone = ឈប់ រួចទៅតំបន់សុវត្ថិភាព, Stop here = បញ្ចប់, BLUE left / RED right = ខៀវឆ្វេង / ក្រហមស្ដាំ  
បិទ 'check flame' = វាបាញ់ទឹកជានិច្ចតាមពេលកំណត់។ បិទ 'spray water' = វាគ្រាន់តែឈប់ហើយមើល។  
មានភ្លើងតែមួយ? ជ្រើសរើស 'Fire 1 only' ឬ 'Fire 2 only' នៅខាងក្រោម។

## 10. មើលទីលាន

**ធ្វើដូចនេះ**

១. បើក 3 FIELD រួចជ្រើសរើសទំហំក្ដារ ឬវាយទទឹង និងបណ្ដោយ។  
២. ប្រៀបធៀបលេខក្នុងរង្វង់ជាមួយកាតក្នុង 2 STEPS។

**របៀបដំណើរការ**

រូបភាពបង្ហាញថាលំដាប់នីមួយៗកើតឡើងនៅខ្សែណា។ លេខនៅតាមគែមគិតជាសង់ទីម៉ែត្រ សម្រាប់គូសលើក្ដារ។  
ទំហំទីលានគ្រាន់តែសម្រាប់រូបភាពប៉ុណ្ណោះ។ រ៉ូបូតរាប់ខ្សែ វាមិនវាស់ចម្ងាយទេ។

## 11. ផ្ញើផែនការ ហើយរក្សាទុក

**ធ្វើដូចនេះ**

១. ក្នុងផ្ទាំង Mission ចុច 'Send table'។  
២. នៅខាងឆ្វេង ចុច 'Save to robot EEPROM'។

**របៀបដំណើរការ**

'Send' ដាក់ផែនការទៅក្នុងរ៉ូបូតភ្លាមៗ។ 'Save' រក្សាវាទុកទោះបីដកថ្មចេញក៏ដោយ។  
សូមចុច 'Save profile (PC file)' ដែរ ដើម្បីទុកច្បាប់ចម្លងនៃការកំណត់លើកុំព្យូទ័រ។

## 12. អានបញ្ជីពិនិត្យ

**ធ្វើដូចនេះ**

១. បើក 4 CHECK។  
២. កែគ្រប់បន្ទាត់ពណ៌ក្រហម។ អក្សរប្រាប់ថាត្រូវធ្វើអ្វី ហើយ 'Open' នាំអ្នកទៅកន្លែងត្រឹមត្រូវ។  
៣. ពេលបន្ទាត់ខាងលើបង្ហាញ «រួចរាល់» (READY) អ្នកអាចចាប់ផ្ដើមបាន។

**របៀបដំណើរការ**

កម្មវិធីប្រៀបធៀបអេក្រង់ជាមួយរ៉ូបូត ដើរតាមផែនការលើទីលានសម្រាប់ក្រុមទាំងពីរ និងតាមដានឧបករណ៍ចាប់។  
វាមិនអាចឃើញអ្វីៗទាំងអស់ទេ៖ ថ្ម ទឹក និងកង់រលុង អ្នកត្រូវពិនិត្យដោយខ្លួនឯង។

## 13. ចាប់ផ្ដើមបេសកកម្ម

**ធ្វើដូចនេះ**

១. ដាក់រ៉ូបូតលើខ្សែ START ឱ្យបែរមុខទៅរកភ្លើង។  
២. ចុចប៊ូតុងក្រហម ឬខៀវលើរ៉ូបូត ឬ START MISSION នៅទីនេះ។  
៣. មើល 2 STEPS៖ កាតពណ៌លឿងគឺជាអ្វីដែលរ៉ូបូតកំពុងរង់ចាំ។  
៤. បញ្ឈប់៖ ចុចប៊ូតុងលើរ៉ូបូតម្ដងទៀត ឬ STOP / Esc នៅទីនេះ។

**របៀបដំណើរការ**

អាជ្ញាកណ្ដាលដាក់រ៉ូបូតឡើងវិញ៖ ជ្រើសរើស 'Start at count' រួចចុច 'JUMP to start count'។  
រ៉ូបូតរង់ចាំអ្វីដែលមិនមកដល់៖ ចុច 'SKIP this step'។  
LINE_LOST = វារកខ្សែមិនឃើញវិញ។ ពិនិត្យលំដាប់ឧបករណ៍ចាប់ បន្ថយល្បឿន សម្អាតកម្រាល។  
FIRE_NOT_OUT = វាបានបាញ់ទឹកអស់ពេលកំណត់ ហើយនៅតែឃើញភ្លើង។ វាបន្តបេសកកម្ម។  
PC_LINK_LOST = ដាច់ការតភ្ជាប់ពេលសាកល្បងពីកុំព្យូទ័រ។ បេសកកម្មមិនត្រូវការកុំព្យូទ័រទេ។
