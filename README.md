# headset-charge-indicator

> **About this project**
>
> [centic9](https://github.com/centic9) wrote this tool and
> [handed it over](https://github.com/centic9/headset-charge-indicator/issues/19) to this repository in December 2026.
> All credit for the original goes to them. Please open new issues and pull requests here.
>
> Added since centic9's last version:
>
> * `--battery-icon`: draws the battery percentage into the tray icon itself, for panels that ignore
>   the indicator label (COSMIC, and possibly others, see below).
> * Works with HeadsetControl 4.x, reading everything through its JSON output in one call per refresh.
> * New menus: microphone volume, mute LED brightness, volume limiter and equalizer preset.
> * Menus mark the current value, and only show what your headset supports.
> * A notification when the battery runs low (`--low-battery`).
>
> **Tested setup, and only this one:** a SteelSeries Arctis Nova 5 on its 2.4GHz dongle (`1038:2232`),
> HeadsetControl 4.4.0, Pop!_OS 24.04 with the COSMIC desktop. Nothing else has been tested. It may
> work on other headsets and desktops the way the original did, but there are no promises.
>
> Good to know:
>
> * HeadsetControl 3.1 or newer is required.
> * Most settings can't be read back from the headset. For those the menu marks the last value you
>   picked here, and marks nothing until you pick one.
> * Only the built-in equalizer presets are offered. For your own curves use `headsetcontrol -e` or
>   `headsetcontrol --parametric-equalizer`.

## Testers wanted

Only one headset and one desktop have been tested, so your report helps, whether it works or not. See the pinned
issue "Testers wanted" on the [issues page](https://github.com/coreytyhurst/headset-charge-indicator/issues).

A useful report says:

* which headset you have, and which desktop and distribution you use
* what `headsetcontrol --version` and `headsetcontrol -o json` print
* what you see in the panel and in the menu, and what the indicator prints when started with `--verbose`

You can also help without a supported headset. HeadsetControl has a built-in fake one, which is enough to check how the
icon and the menu look on your desktop.

## What it does

A simple app-indicator for Linux desktops to provide support for controlling some features of
various wireless headsets.

![The menu on the COSMIC desktop](headset-charge-indicator.png)

*The menu on COSMIC, with the headset switched off.*

It supports displaying the battery charge and changing these settings, as far as your headset has them: sidetone,
microphone volume, mute LED brightness, volume limiter, equalizer preset, LEDs and the inactive time after which the
headset switches itself off. 

It additionally supports displaying the 'chat-mix' level of Steelseries Arctis headphones.

It uses the tool from https://github.com/Sapd/HeadsetControl/ for connecting to a number of
popular headsets and fetches information for displaying in the app-indicator bar on the desktop.

If an additional external script is provided, it also allows to switch between sending sound to the soundcard or to
the Headset and record from the correct microphone.

## Installation

On Ubuntu/Debian based distributions, install the following packages:

    sudo apt-get install python3-gi libappindicator3-1 gnome-icon-theme gir1.2-ayatanaappindicator3-0.1

On Arch Linux, it should be sufficient to run the following steps:

    sudo pacman -S libappindicator-gtk3 gnome-icon-theme

On Fedora, the following package installation were [reported](https://github.com/centic9/headset-charge-indicator/issues/17#issuecomment-1984196359) 
to make it work at least on Fedora 39:

    sudo dnf install libindicator
    sudo dnf install libayatana-appindicator-gtk3

On other distributions, you might need to install the corresponding package for `libindicator` or `ayatanaappindicator`. 
Sometimes `pygobject` might also be needed, but other distributions are untested, PRs with more information welcome!

### Building HeadsetControl

Follow the instructions at https://github.com/Sapd/HeadsetControl/ for building the binary and
note down the path to it.

Version 3.1 or newer is required. You can test it manually via `headsetcontrol -b`, this should print the current
battery level to the console if your headset is supported.

### Starting the AppIndicator automatically 

You can use the provided script `install.sh` to create an auto-start entry to start up headset-charge-indicator
whenever the Desktop Environment is starting up.

## Usage

Build/install the required executable `headsetcontrol` according to the instructions 
above, then start the headset-charge-indicator via 

    python3 headset-charge-indicator.py

A Headset-icon should appear in the area for app-indicators together with a percentage number.

You can optionally supply a path to the `headsetcontrol` binary.

If you provide a commandline argument `--switch-command`, an additional "Switch" menu will be added with 
options to switch between Soundcard and some Headsets and USB devices. The provided application or script will be
invoked with "1" for soundcard, "2" for headset, "3" for an USB headset, "4" for a chat-device and "5" for Monitor Audio
(it should be easy to adjust this for your devices).

A script can for example use pactl and/or pacmd to send audio output to the correct endpoint
as well as setting audio input to the correct microphone.

### Commandline

```
$ ./headset-charge-indicator.py -h
usage: headset-charge-indicator.py [-h] [--headsetcontrol-binary <path to headsetcontrol binary>] [--switch-command <device switch command>] [--battery-icon]
                                   [--low-battery <percent>] [--verbose]

    Simple AppIndicator which uses the HeadsetControl application from https://github.com/Sapd/HeadsetControl/ for retrieving charge information for wireless headsets and displays it as app-indicator
    
    The application has two optional commandline arguments, one for the location of the HeadsetControl binary and one for a command to switch between Laptop, Headset and other devices.
    

optional arguments:
  -h, --help            show this help message and exit
  --headsetcontrol-binary <path to headsetcontrol binary>
                        Optional path to headsetcontrol binary
  --switch-command <device switch command>
                        Optional command to switch between Laptop, Headset and other devices
  --battery-icon        Draw the battery level into the icon, for panels that do not show indicator labels (e.g. COSMIC)
  --low-battery <percent>
                        Show a notification when the charge drops to this level, 0 to disable (default: 20)
  --verbose             Increase output verbosity
```

### Battery level in the icon (`--battery-icon`)

Many panels show only the indicator's icon and never its text label, so the percentage doesn't
appear. With `--battery-icon` the percentage is drawn into the icon as seven-segment digits, a
lightning bolt is shown while charging, and the normal headset icon is shown when the headset is off
or not found. The digits are drawn as shapes, not text, so the panel doesn't need any fonts to show them.

The icons are small SVG files written to `$XDG_RUNTIME_DIR/headset-charge-indicator/`, one per value,
because some panels cache an icon by its path.

To use it at login, add the flag to the `Exec=` line of the autostart entry that `install.sh` creates:

    Exec=python3 "/path/to/headset-charge-indicator.py" --battery-icon

### Low battery notification (`--low-battery`)

One notification is shown when the charge drops to 20%, and not again until the headset has been charged. Use
`--low-battery 10` for another level or `--low-battery 0` to turn it off. It needs the `notify-send` command, on
Ubuntu/Debian from the package `libnotify-bin`.

### Saved values

The values you pick are kept in `~/.local/state/headset-charge-indicator/settings.json`, only to mark them in the
menu. They are never sent to the headset on their own. The Arctis Nova 5 keeps its settings when the
headset and dongle are restarted.

## Supported Headsets

Look at the description of https://github.com/Sapd/HeadsetControl/, headset which support 
at least fetching battery information are supported here as well, other functionality will work 
if the headset supports it.

## Supported Desktop Environments

The tool uses Python bindings for the GNOME appindicator functionality. So it is mainly supported 
on this desktop environment. 

However some other Desktop environments have some support for appindicators, so it might be 
possible to run this tool on other desktop environments as well.

Currently known behavior/support:

* GNOME: Works fully
   * Note: On Debian/Ubuntu you might need to install package `gnome-shell-extension-appindicator`.
   * On other distributions, you will need to install the KStatusNotifierItem/AppIndicator Support from
   https://extensions.gnome.org/extension/615/appindicator-support/
        * After installation run `gnome-shell-extension-prefs` and enable `KStatusNotifierItem/AppIndicator Support`
* Cinnamon: Seems to work, but percentage is not displayed as part of the indicator-icon
* KDE/Plasma: Seems to work, but percentage is not displayed as part of the indicator-icon
* MATE: Runs, but does not display an icon
* LXDE: Seems to work, but percentage is not displayed as part of the indicator-icon (tested on Ubuntu Focal and Debian Bullseye)
* Budgie: Runs, but does not display an icon
* XFCE: Runs, but indicator-icon only appears for a very short time and then disappears again
* OpenBox: ??
* COSMIC (Pop!_OS 24.04): Works, but the panel ignores the label, so the percentage only shows with
  `--battery-icon`. The required libraries (`python3-gi`, `gir1.2-ayatanaappindicator3-0.1`) were
  already installed on a stock Pop!_OS 24.04. Autostart through `install.sh` works too.
  COSMIC opens submenus in place: while one is open, the first click on another only closes it, so click again.
  *(tested)*
* Cinnamon, KDE/Plasma, LXDE: the "percentage is not displayed" cases above may be fixed by
  `--battery-icon`, but that hasn't been tested. *(untested)*

Please let me know via an issue if you successfully run it on another desktop environment or know of
a way to make it run better on any of those desktop environments!

The fact that the percentage does not show up everywhere is somewhat documented at http://net3d.free.fr/html/AppIndicator-0.1.gir/AppIndicator.Indicator-label.html

## Desupport of AppIndicator

Debian is phasing out support for `libappindicator` in favour of `libayatana-appindicator`, see https://bugs.debian.org/cgi-bin/bugreport.cgi?bug=895037 and https://wiki.debian.org/Ayatana/IndicatorsTransition

This tool now has support for this so that it first tries to load the newer AyatanaAppIndicator system and only falls back to AppIndicator if necessary.

## Development/Debugging

The following information was helpful in developing this tool:
* http://candidtim.github.io/appindicator/2014/09/13/ubuntu-appindicator-step-by-step.html
* http://net3d.free.fr/html/AppIndicator-0.1.gir/AppIndicator.Indicator.html

Run the tests with `python3 -m unittest discover tests`. They need neither a headset nor a desktop.

The python application will print out some information to standard-output which may give some
more information if things go wrong.

## Licensing

* headset-charge-indicator is licensed under the [BSD 2-Clause License].

[BSD 2-Clause License]: https://opensource.org/licenses/bsd-license.php

## Like it?

If you like my software please star the repository.

If you find this application useful and would like to support it, you can [sponsor its original author](https://github.com/sponsors/centic9)

