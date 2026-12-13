from pathlib import Path


def get_device_path(override=None):
    if override is not None:
        return override
    matches = sorted(Path("/dev/input/by-id").glob("usb-T12D_Joystick_Radiolink_*-event-joystick"))
    if len(matches) != 1:
        raise ValueError(f"Found {len(matches)} TD12 event devices; connect the radio or specify one with --device.")
    return matches[0]
