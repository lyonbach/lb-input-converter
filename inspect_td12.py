#!/usr/bin/env python3
import argparse
from pathlib import Path

from evdev import InputDevice, ecodes, list_devices

from utilities import get_device_path
from constants import GAMEPAD_NAME


def event_name(event_type, code):
    name = ecodes.bytype[event_type].get(code, code)
    if isinstance(name, list):
        return "/".join(name)
    return str(name)


def inspect(device):
    print(f"{device.name} ({device.path})", flush=True)
    for code, info in device.capabilities().get(ecodes.EV_ABS, []):
        print(
            f"{event_name(ecodes.EV_ABS, code)} [{code}]: "
            f"{info.min}..{info.max}, current {info.value}"
        )
    print("Move one control at a time; Ctrl+C to stop.", flush=True)
    for event in device.read_loop():
        if event.type in (ecodes.EV_ABS, ecodes.EV_KEY):
            name = event_name(event.type, event.code)
            print(f"{name} [{event.code}]: {event.value}", flush=True)


def mapped_device_path(parser):
    matches = []
    for path in list_devices():
        try:
            device = InputDevice(path)
        except FileNotFoundError:
            continue
        try:
            if device.name == GAMEPAD_NAME:
                matches.append(path)
        finally:
            device.close()
    if len(matches) != 1:
        parser.error(
            f"Found {len(matches)} readable {GAMEPAD_NAME} devices. "
            "Start one bridge and check read access to its event node."
        )
    return matches[0]


def main():
    parser = argparse.ArgumentParser(description="Show raw TD12 or mapped gamepad events.")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--device", type=Path, help="Override the TD12 event device path.")
    source.add_argument("--mapped", action="store_true", help="Watch the running bridge's virtual gamepad.")
    args = parser.parse_args()
    try:
        path = "the virtual gamepad" if args.mapped else get_device_path(args.device)
    except ValueError as error:
        parser.error(str(error))
    try:
        if args.mapped:
            path = mapped_device_path(parser)
        device = InputDevice(str(path))
        try:
            inspect(device)
        finally:
            device.close()
    except KeyboardInterrupt:
        return
    except OSError as error:
        parser.exit(1, f"Could not read {path}: {error}\n")


if __name__ == "__main__":
    main()
