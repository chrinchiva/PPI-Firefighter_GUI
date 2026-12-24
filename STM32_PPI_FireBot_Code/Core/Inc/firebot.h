/* firebot.h - public interface of the FireBot application (CubeMX never overwrites this file) */
#ifndef FIREBOT_H
#define FIREBOT_H

void FireBot_Init(void);          /* call once, after all MX_..._Init() and PWM start */
void FireBot_Task(void);          /* call continuously inside while(1); never blocks */
void FireBot_EmergencyOff(void);  /* pump and motors off, safe to call from Error_Handler */

#endif
