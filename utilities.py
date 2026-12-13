from pathlib import Path


def get_device_path():
    matches = sorted(Path("/dev/input/by-id").glob("usb-T12D_Joystick_Radiolink_*-event-joystick"))
    if len(matches) != 1:
        raise RuntimeError(f"Found {len(matches)} TD12 event devices; Make sure the device is connected and readable, or specify one with --device.")
    return matches[0]
