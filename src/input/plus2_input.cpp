#include "plus2_input.h"

#include <M5Unified.h>

namespace {
bool g_chordActive = false;
uint32_t g_chordStart = 0;
uint32_t g_chordCooldownUntil = 0;
static constexpr uint32_t CHORD_HOLD_MS = 450;
static constexpr uint32_t CHORD_COOLDOWN_MS = 700;

inline bool buttonEventAllowed()
{
  return (int32_t)(millis() - g_chordCooldownUntil) >= 0;
}

// --- Volume-menu immediate input state -------------------------------------
uint32_t g_volRepeatAt = 0;
uint8_t g_volRepeatOwner = 0;  // 0=none, 1=A, 2=B
bool g_volDidRepeat = false;   // suppress the extra step on release after auto-repeat
uint32_t g_volIgnorePwrUntil = 0;  // ignore the PWR release that followed the hold used to enter
static constexpr uint32_t VOL_REPEAT_DELAY = 320;     // first repeat after hold
static constexpr uint32_t VOL_REPEAT_INTERVAL = 90;   // subsequent repeats
static constexpr uint32_t VOL_PWR_IGNORE_MS = 400;    // enough to cover the entering release
}

void plus2InputBegin()
{
  M5.BtnA.setDebounceThresh(20);
  M5.BtnB.setDebounceThresh(20);
  M5.BtnA.setHoldThresh(CHORD_HOLD_MS);
  M5.BtnB.setHoldThresh(CHORD_HOLD_MS);
  // AXP192 PEK: only click/hold are reliable. Keep hold short enough to be
  // useful, but far below the ~6s hardware power-off threshold.
  M5.BtnPWR.setHoldThresh(650);
  g_chordActive = false;
  g_chordStart = 0;
  g_chordCooldownUntil = 0;
}

Plus2InputEvent plus2InputUpdate()
{
  const bool a = M5.BtnA.isPressed();
  const bool b = M5.BtnB.isPressed();

  if (!g_chordActive && a && b) {
    g_chordActive = true;
    g_chordStart = millis();
    return INPUT_NONE;
  }

  if (g_chordActive) {
    if (a && b) return INPUT_NONE; // still holding both
    const uint32_t duration = millis() - g_chordStart;
    g_chordActive = false;
    g_chordCooldownUntil = millis() + CHORD_COOLDOWN_MS;
    return duration >= CHORD_HOLD_MS ? INPUT_AB_HOLD : INPUT_AB_CLICK;
  }

  if (!buttonEventAllowed()) return INPUT_NONE;

  if (M5.BtnPWR.wasHold()) return INPUT_PWR_HOLD;
  if (M5.BtnPWR.wasClicked()) return INPUT_PWR_CLICK;

  if (M5.BtnA.wasHold()) return INPUT_A_HOLD;
  if (M5.BtnB.wasHold()) return INPUT_B_HOLD;
  if (M5.BtnA.wasDoubleClicked()) return INPUT_A_DOUBLE;
  if (M5.BtnB.wasDoubleClicked()) return INPUT_B_DOUBLE;
  if (M5.BtnA.wasSingleClicked()) return INPUT_A_CLICK;
  if (M5.BtnB.wasSingleClicked()) return INPUT_B_CLICK;

  return INPUT_NONE;
}

void plus2VolumeInputReset()
{
  g_volRepeatAt = 0;
  g_volRepeatOwner = 0;
  g_volDidRepeat = false;
  // Entering the volume menu is itself a long PWR press; the release that
  // follows must not be treated as an exit click.
  g_volIgnorePwrUntil = millis() + VOL_PWR_IGNORE_MS;
}

Plus2VolumeEvent plus2VolumeInputUpdate()
{
  const uint32_t now = millis();
  const bool aHeld = M5.BtnA.isPressed();
  const bool bHeld = M5.BtnB.isPressed();

  // Exit: A+B chord, or power button click/hold.
  // Ignore PWR during the short window after entering (the release of the
  // long press that opened the menu must not close it again).
  const bool pwrExit = (int32_t)(now - g_volIgnorePwrUntil) >= 0 &&
                       (M5.BtnPWR.wasClicked() || M5.BtnPWR.wasHold());
  if ((aHeld && bHeld) || pwrExit) {
    g_volRepeatAt = 0;
    g_volRepeatOwner = 0;
    g_volDidRepeat = false;
    g_volIgnorePwrUntil = 0;
    return VOLUME_INPUT_EXIT;
  }

  // A released this frame -> immediate step up (no double-click wait).
  // Skip it if auto-repeat already stepped, so a long hold doesn't jump an
  // extra notch at the end.
  if (M5.BtnA.wasReleased()) {
    const bool suppressed = g_volDidRepeat;
    plus2VolumeInputReset();
    return suppressed ? VOLUME_INPUT_NONE : VOLUME_INPUT_UP;
  }
  if (M5.BtnB.wasReleased()) {
    const bool suppressed = g_volDidRepeat;
    plus2VolumeInputReset();
    return suppressed ? VOLUME_INPUT_NONE : VOLUME_INPUT_DOWN;
  }

  // Hold-to-repeat: after a short delay, keep stepping while held.
  const uint8_t owner = aHeld ? 1u : (bHeld ? 2u : 0u);
  if (owner == 0u) {
    plus2VolumeInputReset();
    return VOLUME_INPUT_NONE;
  }
  if (owner != g_volRepeatOwner) {
    g_volRepeatOwner = owner;
    g_volRepeatAt = now + VOL_REPEAT_DELAY;
    g_volDidRepeat = false;
    return VOLUME_INPUT_NONE;
  }
  if ((int32_t)(now - g_volRepeatAt) >= 0) {
    g_volRepeatAt = now + VOL_REPEAT_INTERVAL;
    g_volDidRepeat = true;
    return owner == 1u ? VOLUME_INPUT_UP : VOLUME_INPUT_DOWN;
  }
  return VOLUME_INPUT_NONE;
}
