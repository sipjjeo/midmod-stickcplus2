#ifndef PLUS2_INPUT_H
#define PLUS2_INPUT_H

#include <stdint.h>

// Semantic actions produced by the three physical buttons of the
// M5StickC PLUS2 (A=G37, B=G39, PWR=AXP192 PEK/G35).
enum Plus2InputEvent : uint8_t {
  INPUT_NONE = 0,
  INPUT_A_CLICK,
  INPUT_A_DOUBLE,
  INPUT_A_HOLD,
  INPUT_B_CLICK,
  INPUT_B_DOUBLE,
  INPUT_B_HOLD,
  INPUT_PWR_CLICK,
  INPUT_PWR_HOLD,
  INPUT_AB_CLICK,
  INPUT_AB_HOLD,
};

void plus2InputBegin();
// Call once per loop AFTER M5.update(). Returns at most one action per frame.
Plus2InputEvent plus2InputUpdate();

// Dedicated immediate input for the volume menu. The generic single-click
// events wait for the double-click window (~450ms), which makes volume
// adjustment feel sluggish. These events fire on press/release instantly and
// support auto-repeat while held.
enum Plus2VolumeEvent : uint8_t {
  VOLUME_INPUT_NONE = 0,
  VOLUME_INPUT_UP,
  VOLUME_INPUT_DOWN,
  VOLUME_INPUT_EXIT,
};

void plus2VolumeInputReset();
Plus2VolumeEvent plus2VolumeInputUpdate();

#endif // PLUS2_INPUT_H
