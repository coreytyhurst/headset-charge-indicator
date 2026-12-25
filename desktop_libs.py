"""Loads the GTK and AppIndicator libraries, and says what to install if they are missing."""

import sys

PACKAGES = """
Install the missing package:
  Debian, Ubuntu, Pop!_OS:  sudo apt install python3-gi gir1.2-ayatanaappindicator3-0.1
  Arch Linux:               sudo pacman -S python-gobject libayatana-appindicator
  Fedora:                   sudo dnf install python3-gobject libayatana-appindicator-gtk3"""


def load():
    """Return the modules Gtk, GLib and AppIndicator. Exits with a hint if one is missing."""
    try:
        from gi import require_version
        require_version('Gtk', '3.0')
        from gi.repository import Gtk, GLib
        return Gtk, GLib, load_appindicator(require_version)
    except (ImportError, ValueError) as e:
        print(f'A required library is missing: {e}\n{PACKAGES}', file=sys.stderr)
        sys.exit(1)


def load_appindicator(require_version):
    try:
        require_version('AyatanaAppIndicator3', '0.1')
        from gi.repository import AyatanaAppIndicator3 as appindicator
        print("Using AyatanaAppIndicator")
    except (ImportError, ValueError):
        require_version('AppIndicator3', '0.1')
        from gi.repository import AppIndicator3 as appindicator
        print("Using AppIndicator")
    return appindicator
