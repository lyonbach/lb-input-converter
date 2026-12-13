#!/usr/bin/env python3
import argparse
import json
import os
import signal
import sys
from contextlib import closing
from pathlib import Path
from select import select

from evdev import AbsInfo, InputDevice, UInput, ecodes

from utilities import get_device_path
from constants import (
    GAMEPAD_NAME,
    AXIS_LIMIT,
    PROFILE_AXES,
    OUTPUT_AXES,
    TRIGGERS,
    TRACK_DEADZONE,
    STICK_CLICKS
)


TRACK_BUMPERS = {ecodes.ABS_Z: ecodes.BTN_TL, ecodes.ABS_RZ: ecodes.BTN_TR}


def axis_minimum(destination, mode=None):
    return 0 if destination in TRIGGERS.values() and mode != "signed" else -AXIS_LIMIT


def axis_binding(text):
    name, separator, modifier = text.partition(":")
    code = ecodes.ecodes.get(name)
    if code not in ecodes.ABS or not name.startswith("ABS_"):
        raise argparse.ArgumentTypeError(f"Unknown axis {name!r}; use an ABS_* code from the inspector.")
    if separator and modifier != "invert":
        raise argparse.ArgumentTypeError(f"Unknown axis modifier {modifier!r}; use :invert.")
    return code, bool(separator)


def load_profile(path):
    profile = json.loads(path.read_text(encoding="utf-8"))
    required = set(PROFILE_AXES)
    optional = TRIGGERS | STICK_CLICKS
    if not isinstance(profile, dict) or not required <= profile.keys() <= required | optional.keys():
        raise ValueError(f"Expected {', '.join(PROFILE_AXES)}; optional keys: {', '.join(optional)}.")
    bindings = {}
    for key, destination in {**dict(zip(PROFILE_AXES, OUTPUT_AXES)), **optional}.items():
        if key not in profile:
            continue
        value = profile[key]
        if not isinstance(value, str):
            raise ValueError(f"{key} must be an axis string, such as ABS_X or ABS_Y:invert.")
        try:
            source, *modifiers = value.split(":")
            modes = [modifier for modifier in modifiers if modifier in ("split", "signed")]
            if len(modes) > 1:
                raise ValueError(f"{key}: choose at most one trigger mode.")
            mode = modes[0] if modes else None
            if mode:
                if destination not in TRACK_BUMPERS:
                    raise ValueError(f"{key}: :{mode} is only valid for triggers.")
                modifiers.remove(mode)
            bindings[destination] = (*axis_binding(":".join([source, *modifiers])), mode)
        except argparse.ArgumentTypeError as error:
            raise ValueError(f"{key}: {error}") from error
    return bindings


def scale(value, info, invert, minimum=-AXIS_LIMIT):
    value = min(max(value, info.min), info.max)
    position = (value - info.min) / (info.max - info.min)
    if invert:
        position = 1 - position
    return round(minimum + position * (AXIS_LIMIT - minimum))


def build_mappings(bindings, axes):
    mappings = {}
    for destination, (source, invert, mode) in bindings.items():
        if source in mappings:
            raise ValueError("Choose distinct source axes for the sticks and triggers.")
        info = axes.get(source)
        if info is None or info.min >= info.max:
            raise ValueError(f"The radio does not expose a usable {ecodes.ABS[source]} axis.")
        mappings[source] = (destination, info, invert, mode)
    return mappings


def output_buttons(bindings):
    return {
        TRACK_BUMPERS[destination] if mode == "split" else destination
        for destination, (_, _, mode) in bindings.items()
        if mode == "split" or destination in STICK_CLICKS.values()
    }


def output_axis_minima(bindings):
    return {
        code: axis_minimum(code, mode)
        for code, (_, _, mode) in bindings.items()
        if code not in STICK_CLICKS.values()
    }


def forward(device, gamepad, mappings, reload_profile=None):
    pressed = {}

    def write_axis(source, value):
        destination, info, invert, mode = mappings[source]
        if mode in ("split", "signed"):
            position = scale(value, info, invert)
            magnitude = round(max(0, abs(position) - TRACK_DEADZONE) * AXIS_LIMIT / (AXIS_LIMIT - TRACK_DEADZONE))
            output = magnitude if position >= 0 else (-magnitude if mode == "signed" else 0)
            gamepad.write(ecodes.EV_ABS, destination, output)
            if mode == "split":
                gamepad.write(ecodes.EV_KEY, TRACK_BUMPERS[destination], int(position < -TRACK_DEADZONE))
            return
        if destination in STICK_CLICKS.values():
            position = scale(value, info, invert, 0)
            # Separate press and release thresholds keep a noisy switch from chattering.
            threshold = 0.65 if pressed.get(destination) else 0.75
            pressed[destination] = position >= threshold * AXIS_LIMIT
            gamepad.write(ecodes.EV_KEY, destination, int(pressed[destination]))
            return
        gamepad.write(ecodes.EV_ABS, destination, scale(value, info, invert, axis_minimum(destination)))

    def snapshot():
        for source in mappings:
            write_axis(source, device.absinfo(source).value)
        gamepad.syn()

    snapshot()
    dropped = False
    pending = {}
    def events():
        if reload_profile is None:
            yield from device.read_loop()
            return
        while True:
            yield None
            if select([device.fd], [], [], 0.25)[0]:
                yield from device.read()

    for event in events():
        if event is None:
            updated = reload_profile()
            if updated is not None:
                mappings = updated
                pending.clear()
                pressed.clear()
                snapshot()
            continue
        if event.type == ecodes.EV_SYN and event.code == ecodes.SYN_DROPPED:
            pending.clear()
            dropped = True
        elif event.type == ecodes.EV_SYN and event.code == ecodes.SYN_REPORT:
            if dropped:
                snapshot()
                dropped = False
            elif pending:
                for source, value in pending.items():
                    write_axis(source, value)
                pending.clear()
                gamepad.syn()
        elif not dropped and event.type == ecodes.EV_ABS and event.code in mappings:
            pending[event.code] = event.value


def main():
    parser = argparse.ArgumentParser(description="Remap four TD12 axes to a Linux virtual gamepad.")
    parser.add_argument("--device", type=Path, help="Override the TD12 event device path.")
    parser.add_argument("--grab", action="store_true", help="Exclusively read the radio to avoid duplicate input.")
    parser.add_argument("--profile", type=Path, help="Read stick, trigger, and stick-click mappings from JSON.")
    parser.add_argument(
        "axes", metavar="AXIS", nargs="*", type=axis_binding,
        help="Source axes for left X, left Y, right X, right Y, in that order. Append :invert to reverse.",
    )
    args = parser.parse_args()
    if args.profile is not None:
        if args.axes:
            parser.error("Use either --profile or positional axes, not both.")
        try:
            bindings = load_profile(args.profile)
        except (OSError, ValueError) as error:
            parser.error(f"Could not load profile {args.profile}: {error}")
    else:
        if len(args.axes) != len(OUTPUT_AXES):
            parser.error("Provide four source axes or use --profile.")
        bindings = dict(zip(OUTPUT_AXES, ((*axis, None) for axis in args.axes)))
    try:
        path = get_device_path(args.device)
    except ValueError as error:
        parser.error(str(error))

    try:
        with closing(InputDevice(str(path))) as device:
            if device.name == GAMEPAD_NAME:
                parser.error("Choose the physical radio, not the converter's virtual gamepad.")
            axes = dict(device.capabilities().get(ecodes.EV_ABS, []))

            try:
                mappings = build_mappings(bindings, axes)
            except ValueError as error:
                parser.error(str(error))

            reload_requested = False

            def request_reload(_signum, _frame):
                nonlocal reload_requested
                reload_requested = True

            def reload_profile():
                nonlocal reload_requested
                if not reload_requested:
                    return None
                reload_requested = False
                try:
                    updated = load_profile(args.profile)
                    if output_axis_minima(updated) != output_axes or output_buttons(updated) != buttons:
                        raise ValueError("Changing controller outputs or axis ranges requires a restart.")
                    result = build_mappings(updated, axes)
                except (OSError, ValueError) as error:
                    print(f"Profile not reloaded: {error}", file=sys.stderr, flush=True)
                    return None
                print(f"Reloaded {args.profile}.", flush=True)
                return result

            buttons = output_buttons(bindings)
            output_axes = output_axis_minima(bindings)
            capabilities = {
                ecodes.EV_KEY: [ecodes.BTN_SOUTH, *sorted(buttons)],
                ecodes.EV_ABS: [
                    (code, AbsInfo(0, minimum, AXIS_LIMIT, 0, 0, 0))
                    for code, minimum in output_axes.items()
                ],
            }
            if args.grab:
                device.grab()
            with UInput(capabilities, name=GAMEPAD_NAME, bustype=ecodes.BUS_VIRTUAL) as gamepad:
                if args.profile is not None:
                    signal.signal(signal.SIGHUP, request_reload)
                print(f"{device.name} → {GAMEPAD_NAME}. Ctrl+C to stop.", flush=True)
                if args.profile is not None:
                    print(f"After editing the profile, reload with: kill -HUP {os.getpid()}", flush=True)
                try:
                    forward(device, gamepad, mappings, reload_profile if args.profile is not None else None)
                finally:
                    for code in output_axes:
                        gamepad.write(ecodes.EV_ABS, code, 0)
                    for code in buttons:
                        gamepad.write(ecodes.EV_KEY, code, 0)
                    gamepad.syn()
    except KeyboardInterrupt:
        return
    except OSError as error:
        parser.exit(1, f"Could not run the bridge for {path}: {error}\n")


if __name__ == "__main__":
    main()
