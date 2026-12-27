# headset-charge-indicator

> **About this project**
>
> [centic9](https://github.com/centic9) wrote this tool and
> [handed it over](https://github.com/centic9/headset-charge-indicator/issues/19) to this repository in December 2026.
> All credit for the original goes to them. Please open new issues and pull requests here. What has changed since then
> is in the [changelog](CHANGELOG.md).
>
> **Tested with one real headset:** a SteelSeries Arctis Nova 5 on its 2.4GHz dongle (`1038:2232`),
> with HeadsetControl 4.4.0 on Pop!_OS 24.04 and the COSMIC desktop. GNOME and KDE Plasma have been tested with
> HeadsetControl's fake headset. It may work on other headsets and desktops the way the original did, but there are
> no promises.

## Testers wanted

Only one real headset has been tested, and only [three desktops](#desktops), so your report helps, whether it works
or not. See the pinned issue "Testers wanted" on the [issues page](https://github.com/coreytyhurst/headset-charge-indicator/issues).

A useful report says:

* which headset you have, and which desktop and distribution you use
* what `headsetcontrol --version` and `headsetcontrol -o json` print
* what you see in the panel and in the menu, and what the indicator prints when started with `--verbose`

You can also help without a supported headset. HeadsetControl has a built-in fake one, which is enough to check how the
icon and the menu look on your desktop. [CONTRIBUTING.md](CONTRIBUTING.md) shows how to use it.

## What it does

Shows the battery charge of a wireless headset in the panel of a Linux desktop, with a menu to change its settings:

* battery charge, and a notification when it runs low
* sidetone, microphone volume, mute LED brightness, volume limiter, equalizer preset, LEDs, and the time after which
  the headset switches itself off
* the chat-mix level of SteelSeries Arctis headsets
* with a script of your own, a "Switch" menu to send sound to another device

The menu only shows what your headset supports. All communication with the headset is done by
[HeadsetControl](https://github.com/Sapd/HeadsetControl/).

![The menu on the COSMIC desktop](headset-charge-indicator.png)

*The menu on COSMIC. With `--battery-icon`, the panel icon is the battery level, here 76.*

## Requirements

* Python 3.10 or newer
* HeadsetControl 3.1 or newer, and a headset [it supports](https://github.com/Sapd/HeadsetControl/#supported-devices)
* The GTK 3 and AppIndicator libraries for Python
* `notify-send`, only for the low battery notification

### Libraries

Debian, Ubuntu and Pop!_OS:

    sudo apt install python3-gi gir1.2-ayatanaappindicator3-0.1 libnotify-bin

Arch Linux (not tested):

    sudo pacman -S python-gobject libayatana-appindicator libnotify

Fedora (not tested):

    sudo dnf install python3-gobject libayatana-appindicator-gtk3 libnotify

If only the older `AppIndicator3` library is available, that one is used.

### HeadsetControl

There are packages for several distributions, so you may not have to build it. See the
[installation instructions](https://github.com/Sapd/HeadsetControl/#installation).

Then switch your headset on and run this as your normal user:

    headsetcontrol -b

It should print the battery level. If it only works with `sudo`, the udev rules are missing. They give your user access
to the headset, and `make install` or a package normally adds them. You can also print them with `headsetcontrol -u`.

## Installation

    git clone https://github.com/coreytyhurst/headset-charge-indicator.git
    cd headset-charge-indicator
    python3 headset-charge-indicator.py

**Don't use `sudo`** for the indicator. It has to run as the user who is logged in to the desktop.

A headset icon should appear in the panel, on some desktops with the percentage next to it. If there is only an icon,
try `--battery-icon`.

To start it at login, run `install.sh` with the options you want:

    ./install.sh --battery-icon

This creates an entry in `~/.config/autostart` that points to this directory, so run it again if you move the
directory. An existing entry that is different is only replaced with `--force`, which keeps the old one as a `.bak`
file. To remove the entry, run `./install.sh --uninstall`.

## Options

```
$ ./headset-charge-indicator.py -h
usage: headset-charge-indicator.py [-h] [--headsetcontrol-binary <path to headsetcontrol binary>]
                                   [--switch-command <device switch command>] [--battery-icon]
                                   [--low-battery <percent>] [--verbose]

    Shows the battery charge of a wireless headset in the panel, with a menu to change its settings.
    Uses HeadsetControl (https://github.com/Sapd/HeadsetControl/) to talk to the headset.

    All options can be left out.


options:
  -h, --help            show this help message and exit
  --headsetcontrol-binary <path to headsetcontrol binary>
                        Path to the headsetcontrol binary (default: search for it in $PATH)
  --switch-command <device switch command>
                        Command that switches between audio devices, adds a "Switch" menu
  --battery-icon        Draw the battery level into the icon, for panels that do not show indicator labels (e.g. COSMIC).
                        Takes precedence over the icon for --switch-command
  --low-battery <percent>
                        Show a notification when the charge drops to this level, 0 to disable (default: 20)
  --verbose             Print what is read and changed
```

### Battery level in the icon (`--battery-icon`)

Many panels show only the indicator's icon and never its text label, so the percentage doesn't appear. With
`--battery-icon` the percentage is drawn into the icon as digits, with a lightning bolt while charging. The normal
icon is shown when the headset is off or not found.

COSMIC and KDE Plasma draw the digits in the panel's own text colour. Panels that don't do that show them in light
grey, which is hard to read on a light panel.

The icons are small SVG files in `$XDG_RUNTIME_DIR/headset-charge-indicator/`, or in
`~/.cache/headset-charge-indicator/` if that variable is not set.

### Low battery notification (`--low-battery`)

One notification is shown when the charge drops to 20%, and not again until the headset has been charged. Use
`--low-battery 10` for another level or `--low-battery 0` to turn it off.

### Switching audio devices (`--switch-command`)

Adds a "Switch" menu. Your command is called with one argument:

| Argument | Meaning |
|---|---|
| `1` | switch to the soundcard |
| `2` | switch to the headset |
| `3` | switch to a USB headset |
| `4` | switch to a chat device |
| `5` | switch to the monitor's audio |
| `-1` | change nothing, and exit with the number of the current device, or 0 if unknown |

It can for example use `pactl` to change the default output and input. It is stopped if it takes longer than 10
seconds. The icon shows the current device, unless `--battery-icon` has a battery level to show.

## Good to know

* Most settings can't be read back from the headset. For those the menu marks the last value you picked here, and marks
  nothing until you pick one. These values are kept in `~/.local/state/headset-charge-indicator/settings.json` and are
  never sent to the headset on their own. The Arctis Nova 5 keeps its settings when the headset and dongle are
  restarted.
* Only the built-in equalizer presets are offered. For your own curves use `headsetcontrol -e` or
  `headsetcontrol --parametric-equalizer`.
* If several headsets are connected, only the first one that HeadsetControl lists is used.
* The values are read once a minute, and a few seconds after the headset is switched on or off if its dongle announces
  that (tested with the Arctis Nova 5). "Refresh" in the menu reads them right away. A headset that doesn't answer can
  take several seconds, and the menu keeps the old values until then.

## Desktops

| Desktop | State |
|---|---|
| COSMIC (Pop!_OS 24.04) | **Tested here** with a real headset. The panel ignores the label, so use `--battery-icon`. |
| GNOME 50 (Ubuntu 26.04) | **Tested here** with the fake headset. Works with an extension (see below), and shows the percentage. |
| KDE Plasma 6.6 (Ubuntu 26.04) | **Tested here** with the fake headset. The panel ignores the label, so use `--battery-icon`. |
| Cinnamon, LXDE | Not tested since centic9's time. Worked then, but without the percentage. |
| MATE, Budgie | Not tested since centic9's time. No icon appeared then. |
| XFCE | Not tested since centic9's time. The icon disappeared after a moment then. |

The fake headset shows that the panel and the menus work on a desktop. It says nothing about other headsets.

**GNOME** needs the extension
[AppIndicator and KStatusNotifierItem Support](https://extensions.gnome.org/extension/615/appindicator-support/). On
Debian and Ubuntu it is in the package `gnome-shell-extension-appindicator`. The normal Ubuntu desktop has it already.

**KDE Plasma:** there is also [a separate Qt version](https://github.com/jpsutton/headset-charge-indicator-qt) by
jpsutton, made with Plasma in mind. It is not part of this project and has not been tested here.

**COSMIC** opens submenus in place. While one is open, the first click on another only closes it, so click again. When
the headset is off, the settings can't be clicked, but COSMIC doesn't grey them out.

## Troubleshooting

* **"A required library is missing":** install the packages it names. If you use a virtual environment or your own
  Python, try `/usr/bin/python3`, because the libraries are installed for the system's Python.
* **No icon in the panel:** run `python3 test-app-indicator.py`, which only shows an icon with an "Exit" menu. If that
  doesn't appear either, your desktop has no support for app-indicators, or it needs an extension.
* **"Charge: N/A":** no supported headset was found, or its battery can't be read. Try `headsetcontrol -b`, without
  `sudo`.
* **"Charge: Off":** the dongle was found, but the headset doesn't answer.
* **Anything else:** start it with `--verbose` from a terminal and
  [open an issue](https://github.com/coreytyhurst/headset-charge-indicator/issues) with the output.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md). These pages were helpful for writing this tool:

* [Ubuntu AppIndicator, step by step](http://candidtim.github.io/appindicator/2014/09/13/ubuntu-appindicator-step-by-step.html)
* [AppIndicator reference](http://net3d.free.fr/html/AppIndicator-0.1.gir/AppIndicator.Indicator.html)
* [Debian's move from AppIndicator to Ayatana](https://wiki.debian.org/Ayatana/IndicatorsTransition)

## Credits and license

Written by [centic9](https://github.com/centic9) (Dominik Stadler) and
[contributors](https://github.com/coreytyhurst/headset-charge-indicator/graphs/contributors). If you find it useful, you
can [sponsor its original author](https://github.com/sponsors/centic9).

Licensed under the [BSD 2-Clause License](LICENSE.md).
