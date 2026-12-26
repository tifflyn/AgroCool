#ifndef DISPLAY_UI_H
#define DISPLAY_UI_H

#include "sensors.h"
#include "agrocool_ml_module.h"

void initDisplay();
void updateDisplay(const SensorData& data,
                   const AgroCoolML::MlOutput& mlOut,
                   float thermalHours,
                   uint32_t uptimeSec);

#endif
