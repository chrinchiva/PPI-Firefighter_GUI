/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.h
  * @brief          : Header for main.c file.
  *                   This file contains the common defines of the application.
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */

/* Define to prevent recursive inclusion -------------------------------------*/
#ifndef __MAIN_H
#define __MAIN_H

#ifdef __cplusplus
extern "C" {
#endif

/* Includes ------------------------------------------------------------------*/
#include "stm32f1xx_hal.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */

/* USER CODE END Includes */

/* Exported types ------------------------------------------------------------*/
/* USER CODE BEGIN ET */

/* USER CODE END ET */

/* Exported constants --------------------------------------------------------*/
/* USER CODE BEGIN EC */

/* USER CODE END EC */

/* Exported macro ------------------------------------------------------------*/
/* USER CODE BEGIN EM */

/* USER CODE END EM */

void HAL_TIM_MspPostInit(TIM_HandleTypeDef *htim);

/* Exported functions prototypes ---------------------------------------------*/
void Error_Handler(void);

/* USER CODE BEGIN EFP */

/* USER CODE END EFP */

/* Private defines -----------------------------------------------------------*/
#define Led_board_Pin GPIO_PIN_13
#define Led_board_GPIO_Port GPIOC
#define S3_Pin GPIO_PIN_10
#define S3_GPIO_Port GPIOB
#define S4_Pin GPIO_PIN_11
#define S4_GPIO_Port GPIOB
#define S5_Pin GPIO_PIN_12
#define S5_GPIO_Port GPIOB
#define FLAME_SENSOR_Pin GPIO_PIN_13
#define FLAME_SENSOR_GPIO_Port GPIOB
#define S2_Pin GPIO_PIN_14
#define S2_GPIO_Port GPIOB
#define PUMP_MOTOR_Pin GPIO_PIN_15
#define PUMP_MOTOR_GPIO_Port GPIOB
#define Button_red_Pin GPIO_PIN_8
#define Button_red_GPIO_Port GPIOA
#define Button_blue_Pin GPIO_PIN_9
#define Button_blue_GPIO_Port GPIOA
#define IN1_Pin GPIO_PIN_10
#define IN1_GPIO_Port GPIOA
#define IN2_Pin GPIO_PIN_11
#define IN2_GPIO_Port GPIOA
#define IN3_Pin GPIO_PIN_12
#define IN3_GPIO_Port GPIOA
#define IN4_Pin GPIO_PIN_15
#define IN4_GPIO_Port GPIOA
#define LINE6_Pin GPIO_PIN_3
#define LINE6_GPIO_Port GPIOB
#define LINE7_Pin GPIO_PIN_4
#define LINE7_GPIO_Port GPIOB
#define LINE8_Pin GPIO_PIN_6
#define LINE8_GPIO_Port GPIOB
#define S1_Pin GPIO_PIN_7
#define S1_GPIO_Port GPIOB
#define Led_red_Pin GPIO_PIN_8
#define Led_red_GPIO_Port GPIOB
#define Led_blue_Pin GPIO_PIN_9
#define Led_blue_GPIO_Port GPIOB

/* USER CODE BEGIN Private defines */

/* USER CODE END Private defines */

#ifdef __cplusplus
}
#endif

#endif /* __MAIN_H */
