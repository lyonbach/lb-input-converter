# TD12 input converter

Linux utility for mapping RadioLink TD12 axes to virtual sticks, triggers, and stick-click buttons for Steam games. It creates a virtual gamepad without changing the radio profile.

## Identify the stick and switch inputs

Connect the radio over USB. On Pop!_OS or Ubuntu, install `python3-evdev` if it is missing, then run:

```sh
python3 inspect_td12.py
```

Move each stick horizontally and vertically one at a time. Cycle each switch you want to use through all its positions. Record the event code and values for each physical control, along with what you want it to do in the game. Stop with Ctrl+C.

If automatic detection fails, pass the transmitter's `*-event-joystick` path from `/dev/input/by-id/` using `--device`. If access is denied, check permissions on that specific device node.

## Remap the sticks

Copy `profile.example.json` to `profile.json` and edit the four source axes. The keys are the virtual controller directions, and the values are the raw inputs from the inspector. Append `:invert` to a source to reverse its direction.

```sh
python3 remap_td12.py --profile profile.json
```

For a one-off mapping, you can instead pass the four source codes in this order: **left horizontal, left vertical, right horizontal, right vertical**. This matches the example profile's sticks only:

```sh
python3 remap_td12.py ABS_RX ABS_Z ABS_X ABS_Y:invert
```

Use the codes measured on your radio, not the example blindly. In particular, if `ABS_RY` moves when you flip switch A, don't choose it as a stick source. The bridge uses the device's reported axis ranges.

To map knobs to **LT** and **RT**, turn each knob with the raw inspector running and use the codes it sends as the optional `vrc` and `vrd` values, respectively. The example uses `ABS_RY` for VRC and `ABS_RZ` for VRD. Use `:invert` if a trigger is pressed at the wrong end of the knob's travel. The mapped inspector shows LT as `ABS_Z` and RT as `ABS_RZ`, each with a range of `0..32767` in the example profile. If Steam does not label them automatically, assign them in Steam's controller setup.

To turn AUX switches into **L3** and **R3**, use optional keys such as `"lt_press": "ABS_RUDDER"` and `"rt_press": "ABS_THROTTLE"`. Despite their names, these keys control stick clicks, not trigger presses. Swap those codes if you want the opposite assignment. The button is held at the high end of the source range and released when the switch moves away. Add `:invert` to use the low end instead. The mapped inspector shows `BTN_THUMBL` or `BTN_THUMBR`, with `1` for pressed and `0` for released.

For centered track controls, add `:split` to a trigger binding, as in `"vrc": "ABS_RY:split"`. Around center both outputs are off. Above center the analog trigger rises to full press; below center the matching bumper (`BTN_TL`/LB or `BTN_TR`/RB) is held. Use `:split:invert` to swap directions. Adding or removing split mode requires a restart because it adds or removes a bumper.

The experimental `:signed` mode sends a centered `-32767..32767` axis instead, with no bumper output. Steam or an XInput game may ignore negative values or rescale the axis as a one-way trigger. Switching to or from signed mode requires a full restart because the advertised axis range changes.

Start the bridge before launching the game and look for **TD12 Input Converter** in Steam's controller settings. If the game responds to both devices, stop the bridge and restart it with `--grab` before launching the game. This only claims the radio while the bridge is open; Steam may still list the physical device. Disconnecting the transmitter stops the bridge; plug it back in and restart the command.

While the bridge is running, use `python3 inspect_td12.py --mapped` in another terminal to see the virtual gamepad's output live. Run without `--mapped` to see the raw radio input (unless the bridge is using `--grab`).

To change existing bindings without disconnecting the virtual controller, save the profile and run the `kill -HUP <PID>` command printed by the bridge at startup. Neither the game nor the mapped inspector needs to restart. Invalid edits leave the current mapping active. Adding or removing a trigger or stick-click button changes the virtual controller's capabilities and requires a restart.

The bridge needs read access to the radio's event node and write access to `/dev/uinput`. If `/dev/uinput` is missing, check that your distro has the `uinput` kernel module loaded. Use narrowly scoped device permissions for your account rather than running Steam or the bridge as root.
