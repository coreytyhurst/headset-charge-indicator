# Changelog

## Unreleased

Everything since 1.0.0.0: first the work in this repository, after [centic9](https://github.com/centic9) handed the
project over in December 2026, then what centic9 and contributors added before that without a release.

### Added

- `--battery-icon` draws the battery level into the icon, for panels that ignore the label.
- `--low-battery` shows a notification when the battery runs low, at 20% unless you set another level.
- The indicator updates within seconds when the headset is switched on or off, if its dongle announces that. This was
  tested with the Arctis Nova 5. With other headsets it can still take up to a minute.
- Menus for microphone volume, mute LED brightness, volume limiter and equalizer preset.
- The menus mark the current value, and only show what the headset supports.
- All sidetone steps of the Arctis Nova 5, 5X and 7 Gen 2.
- `install.sh` creates an autostart entry with the options you give it, and removes it with `--uninstall`.

### Changed

- **HeadsetControl 3.1 or newer is required.** Everything is read through its JSON output, in one call per refresh.
  Thanks to Psykar for [suggesting that](https://github.com/centic9/headset-charge-indicator/pull/18).
- The headset is read in the background, so a headset that doesn't answer no longer freezes the menu.
- "Exit" is above the submenus, where it is harder to hit by accident.
- With `--battery-icon` and `--switch-command` together, the battery level takes precedence.

### Fixed

- The indicator stopped updating after an error from the headset or the switch command.
- A missing library is reported with the package to install.
- Icons are never written to the shared temporary directory.
- Chat-mix is shown as N/A while the headset is off.
- A setting changed right before "Exit" is still applied and saved.
- "Switch" no longer waits for a headset that doesn't answer.
- The digits of `--battery-icon` follow the panel's text colour on KDE Plasma.
- `install.sh --force` keeps a backup of the entry it replaces, and `--uninstall` shows what it removed.
- Changing settings works with HeadsetControl 3.1 to 4.1 too. Before, only the battery level worked with them.
- Closing the terminal the indicator was started from no longer breaks "Exit" and the updates.
- A battery that can't be read is shown as N/A and no longer as "Off".
- A battery icon that was only partly written is written again.

### Added by centic9 and contributors, 2020 to 2025

- Menus for sidetone, LEDs and inactive time, and the chat-mix level.
- The "Switch" menu for audio devices.
- Command line options instead of positional arguments, and `--verbose`.
- `headsetcontrol` is found through `$PATH`.
- Support for the newer Ayatana AppIndicator library.
- `install.sh` for starting at login, and `test-app-indicator.py` for checking a desktop.

## 1.0.0.0 (2020-04-28)

The first and only version released by centic9.
