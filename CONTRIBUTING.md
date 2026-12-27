# Contributing

Bug reports, test reports and pull requests are welcome. Reports that something works are useful too.

This is a spare-time project, so a reply can take a while.

## What can be tested here

One headset (SteelSeries Arctis Nova 5, 2.4GHz dongle) on one desktop (COSMIC on Pop!_OS 24.04). GNOME and KDE Plasma
were tested in virtual machines with the fake headset described below. For a change that
affects other headsets or desktops, please say in the pull request what you tested it on.

## Run the tests

    python3 -m unittest discover tests

They need neither a headset nor a desktop. The ones in `tests/test_indicator.py` need the GTK libraries from the README
and are skipped without them. GitHub also runs `shellcheck` on the shell scripts.

If you fix a bug, please add a test that fails without the fix where that is possible.

## Try it without a headset

HeadsetControl has a built-in fake headset, and `tests/fake-headset` starts it:

    python3 headset-charge-indicator.py --headsetcontrol-binary tests/fake-headset --verbose

Set `FAKE_HEADSET` to try other situations:

| `FAKE_HEADSET` | Situation | The menu shows |
|---|---|---|
| `0` (default) | normal | 42% |
| `1` | communication error, no chat-mix | N/A |
| `2` | charging | Charging |
| `3` | normal | 64% |
| `4` | headset off | Off, and the settings are disabled |
| `5` | timeout | N/A |

For example:

    FAKE_HEADSET=2 python3 headset-charge-indicator.py --headsetcontrol-binary tests/fake-headset --battery-icon

This was checked with HeadsetControl 4.4.0. It shows how the icon and menu look on your desktop, but says nothing about
real headsets, so please mention in a report that you used it.

## How the code is organised

| File | Content |
|---|---|
| `headset-charge-indicator.py` | the icon and the menu |
| `headsetcontrol.py` | calls HeadsetControl, the settings, saved values, low battery logic |
| `worker.py` | runs slow commands in the background, one at a time |
| `watcher.py` | notices when the headset is switched on or off |
| `icons.py` | draws the battery level |
| `switchsound.py` | runs the `--switch-command` |
| `output.py` | keeps the indicator running when its terminal is closed |
| `desktop_libs.py` | loads GTK and AppIndicator |

Everything that waits for a command belongs in the worker. Only the main thread may touch the menu.
