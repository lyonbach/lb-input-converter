from evdev.ecodes import (
    ABS_RX,
    ABS_RY,
    ABS_RZ,
    ABS_X,
    ABS_Y,
    ABS_Z,
    BTN_THUMBL,
    BTN_THUMBR,
)

AXIS_LIMIT = 32767

GAMEPAD_NAME = "TD12 Input Converter"
PROFILE_AXES = ["left_x", "left_y", "right_x", "right_y"]
OUTPUT_AXES = [ABS_X, ABS_Y, ABS_RX, ABS_RY]
TRIGGERS = {"vrc": ABS_Z, "vrd": ABS_RZ}
TRACK_DEADZONE = round(AXIS_LIMIT * 0.1)
# TRACK_BUMPERS = 
STICK_CLICKS = {"lt_press": BTN_THUMBL, "rt_press": BTN_THUMBR}
