#!/usr/bin/env python3
#
# Simple AppIndicator which uses the HeadsetControl application from 
# https://github.com/Sapd/HeadsetControl/ for retrieving charge information
# for wireless headsets and displays it as app-indicator
#
#
# Simple start this application as background process, i.e. during
# startup of the graphical desktop

import argparse
from shutil import which
from sys import exit
from subprocess import run, SubprocessError

from desktop_libs import load
from headsetcontrol import SETTINGS, LowBatteryAlert, SavedSettings, apply_setting, read_status
from icons import battery_icon
from output import survive_closed_terminal
from switchsound import run_switch_command
from watcher import DongleWatcher
from worker import Worker

Gtk, GLib, appindicator = load()

APPINDICATOR_ID = 'headset-charge-indicator'

global HEADSETCONTROL_BINARY
HEADSETCONTROL_BINARY = None

global SWITCHSOUND_BINARY
SWITCHSOUND_BINARY = None

global ind
ind = None
global chatmix
chatmix = None
global charge
charge = None
# the last audio device the switch command reported
global current_device
current_device = None
# icon and description per exit code of the switch command
DEVICE_ICONS = {
    1: ("audio-speakers", "Audio Card"),
    2: ("audio-headset", "Headset"),
    3: ("audio-headphones", "USB"),
    4: ("audio-input-microphone", "Speakerphone"),
    5: ("monitor", "Monitor"),
}

# menu items to show only if the headset has the capability
capability_items = []
# one SettingMenu per entry in SETTINGS
setting_menus = []

def choose_icon(status):
    """The battery level wins if --battery-icon is set, then the audio device, then a plain headset."""
    path = battery_icon(status.charge_text) if args.battery_icon else None
    if path is not None:
        return path, "Headset charge: " + status.charge_text
    if SWITCHSOUND_BINARY is not None:
        return device_icon()
    return "audio-headset", "Headset: " + status.charge_text


def device_icon():
    global current_device
    code = run_switch_command(SWITCHSOUND_BINARY, -1)
    if args.verbose:
        print(f"Current audio device: {code}")
    # 0 means the command could not find out, and None or a negative code that it failed
    if code is not None and code > 0:
        current_device = code if code in DEVICE_ICONS else 5
    return DEVICE_ICONS.get(current_device, ("audio-card", "Audio Card"))


def change_label(status):
    text = status.charge_text
    ind.set_label(text, '999%')
    charge.set_label('Charge: ' + ('Charging' if status.charging else text))


def change_chatmix(status):
    # the dongle still reports a value for a headset that is off
    known = status.online and status.chatmix is not None
    chatmix.set_label('ChatMix: ' + (str(status.chatmix) if known else 'N/A'))


def change_visibility(status):
    # without a headset the capabilities are unknown, so leave the menus as they are
    if status.device_id is None:
        return
    for item, capability in capability_items:
        item.set_visible(capability in status.capabilities)


class SettingMenu:
    """A submenu with the choices for one setting and a mark on the current one."""

    def __init__(self, setting):
        self.setting = setting
        self.status = None
        self.choices = ()
        self.items = {}
        # set while the marks change, because that emits "activate" like a click does
        self.updating = False
        # clicked values that are not applied yet, oldest first
        self.pending = []
        self.submenu = Gtk.Menu()
        # hidden until a headset that supports it is found
        self.item = Gtk.MenuItem(label=setting.label)
        self.item.set_submenu(self.submenu)

    def update(self, status):
        # changes would not reach a headset that is off
        self.item.set_sensitive(status.online)
        if status.device_id is None:
            return
        self.status = status

        choices = self.setting.choices(status)
        self.item.set_visible(self.setting.capability in status.capabilities and bool(choices))
        if choices != self.choices:
            self.build(choices)
        self.update_marks()

    def build(self, choices):
        self.choices = choices
        for item in self.items.values():
            self.submenu.remove(item)
        self.items = {}
        for label, value in choices:
            item = Gtk.CheckMenuItem(label=label)
            item.set_draw_as_radio(True)
            item.connect("activate", self.choose, value)
            item.show()
            self.submenu.append(item)
            self.items[value] = item

    def update_marks(self):
        saved = saved_settings.get(self.status.device_id).get(self.setting.name)
        # a refresh from before the click still has the old value, so don't let it move the mark back
        current = self.pending[-1] if self.pending else self.setting.current(self.status, saved)
        self.updating = True
        for value, item in self.items.items():
            item.set_active(value == current)
        self.updating = False

    def choose(self, dummy, value):
        if self.updating:
            return
        device_id = self.status.device_id
        self.pending.append(value)
        self.update_marks()

        def done(succeeded):
            self.pending.pop(0)
            if args.verbose or not succeeded:
                print(f"Set {self.setting.name} to {value}: {'ok' if succeeded else 'failed'}")
            if succeeded:
                saved_settings.set(device_id, self.setting.name, value)
            # show what the headset has now, also if it failed
            refresh(None)

        worker.submit(lambda: apply_setting(HEADSETCONTROL_BINARY, device_id, self.setting, value), done)


def notify_low_battery(status):
    """Returns False if it is worth trying again, e.g. when the desktop is still starting."""
    try:
        result = run(['notify-send', '--app-name=Headset', '--icon=battery-low', 'Headset battery low',
                      f'{status.charge_text} left'], timeout=5, check=False)
        return result.returncode == 0
    except OSError as e:
        # notify-send is not installed
        print(e)
        return True
    except SubprocessError as e:
        print(e)
        return False


def switch_sound(dummy, level):
    if args.verbose:
        print("Switch sound to: " + str(level))

    def done(code):
        if code:
            hint = "" if args.verbose else ", start with --verbose to see all of its output"
            print(f"Switch command returned {code}{hint}")
        # refresh UI after switching
        refresh(None)

    # not behind the headset's jobs, because a headset that doesn't answer would hold it up
    switch_worker.submit(lambda: run_switch_command(SWITCHSOUND_BINARY, level, show_output=args.verbose), done)


def switch_menu():
    switchmenu = Gtk.Menu()

    laptop = Gtk.MenuItem(label="Soundcard")
    laptop.connect("activate", switch_sound, 1)
    switchmenu.append(laptop)
    laptop.show_all()

    headset = Gtk.MenuItem(label="Headset")
    headset.connect("activate", switch_sound, 2)
    switchmenu.append(headset)
    headset.show_all()

    usb = Gtk.MenuItem(label="USB Headset")
    usb.connect("activate", switch_sound, 3)
    switchmenu.append(usb)
    usb.show_all()

    chat = Gtk.MenuItem(label="Chat Device")
    chat.connect("activate", switch_sound, 4)
    switchmenu.append(chat)
    chat.show_all()

    monitor = Gtk.MenuItem(label="Monitor")
    monitor.connect("activate", switch_sound, 5)
    switchmenu.append(monitor)
    monitor.show_all()

    return switchmenu


def refresh(dummy):
    worker.submit_once('read', read, lambda result: show(*result))

    # return True to keep the timer running
    return True


def read():
    """Runs in the background, so it must not touch the menu."""
    status = read_status(HEADSETCONTROL_BINARY)
    if args.verbose:
        print(status)
    return status, choose_icon(status)


def show(status, icon):
    watcher.watch(status.device_id)
    ind.set_icon_full(*icon)
    change_label(status)
    change_chatmix(status)
    change_visibility(status)
    for setting_menu in setting_menus:
        setting_menu.update(status)
    if low_battery_alert.check(status):
        worker.submit(lambda: notify_low_battery(status), lambda shown: shown or low_battery_alert.rearm())


def quit_app(source):
    print("Exit chosen in the menu")
    if not any(setting_menu.pending for setting_menu in setting_menus):
        Gtk.main_quit()
        return
    # jobs run in order, so this one comes after the last change is applied and saved
    ind.set_status(appindicator.IndicatorStatus.PASSIVE)
    worker.submit(lambda: None, lambda dummy: Gtk.main_quit())


def locate_headsetcontrol_binary(binary_location):
    location = which(binary_location)

    if location is None:
        print(f"Unable to locate headsetcontrol binary at: {binary_location}")
    elif args.verbose:
        print(f"Found headsetcontrol binary at: {location}")

    return location


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="""
    Shows the battery charge of a wireless headset in the panel, with a menu to change its settings.
    Uses HeadsetControl (https://github.com/Sapd/HeadsetControl/) to talk to the headset.

    All options can be left out.
    """, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument('--headsetcontrol-binary', metavar='<path to headsetcontrol binary>', type=str,
                        help='Path to the headsetcontrol binary (default: search for it in $PATH)',
                        required=False, default='headsetcontrol', dest='headsetcontrolbinary')
    parser.add_argument('--switch-command', metavar='<device switch command>', type=str,
                        help='Command that switches between audio devices, adds a "Switch" menu',
                        required=False, default=None, dest='switch_command')
    parser.add_argument('--battery-icon', action='store_true', dest='battery_icon',
                        help='Draw the battery level into the icon, for panels that do not show '
                             'indicator labels (e.g. COSMIC).\nTakes precedence over the icon for --switch-command')
    parser.add_argument('--low-battery', metavar='<percent>', type=int, default=20, dest='low_battery',
                        help='Show a notification when the charge drops to this level, 0 to disable (default: 20)')
    parser.add_argument("--verbose", help="Print what is read and changed", action="store_true")
    args = parser.parse_args()
    survive_closed_terminal()

    HEADSETCONTROL_BINARY = locate_headsetcontrol_binary(args.headsetcontrolbinary)

    if not HEADSETCONTROL_BINARY:
        parser.print_usage()
        exit(2)

    if args.switch_command is not None:
        SWITCHSOUND_BINARY = args.switch_command

    saved_settings = SavedSettings()
    low_battery_alert = LowBatteryAlert(args.low_battery)

    worker = Worker(GLib.idle_add)
    switch_worker = Worker(GLib.idle_add)
    # refreshes when the headset is switched on or off, if its dongle tells
    watcher = DongleWatcher(GLib, lambda: refresh(None), worker.busy)

    ind = appindicator.Indicator.new(
        APPINDICATOR_ID,
        "audio-headset",
        appindicator.IndicatorCategory.HARDWARE)
    ind.set_status(appindicator.IndicatorStatus.ACTIVE)
    ind.set_label("...", '999%')

    # create a menu with an Exit-item
    menu = Gtk.Menu()

    menu_items = Gtk.MenuItem(label="Refresh")
    menu.append(menu_items)
    menu_items.connect("activate", refresh)
    menu_items.show_all()

    menu_items = Gtk.MenuItem(label="Charge: ...")
    menu.append(menu_items)
    menu_items.show_all()
    charge = menu_items
    capability_items.append((menu_items, 'CAP_BATTERY_STATUS'))

    menu_items = Gtk.MenuItem(label="ChatMix: ...")
    menu.append(menu_items)
    menu_items.show_all()
    chatmix = menu_items
    capability_items.append((menu_items, 'CAP_CHATMIX_STATUS'))

    # Keep Exit above the submenus. COSMIC opens them inline, and a click on another submenu only closes
    # the open one, so the rows below move up under the pointer. A second click must not hit Exit.
    menu_items = Gtk.MenuItem(label="Exit")
    menu.append(menu_items)
    menu_items.connect("activate", quit_app)
    menu_items.show_all()

    menu_items = Gtk.SeparatorMenuItem()
    menu.append(menu_items)
    menu_items.show()

    for setting in SETTINGS:
        setting_menu = SettingMenu(setting)
        menu.append(setting_menu.item)
        setting_menus.append(setting_menu)

    if args.switch_command is not None:
        menu_items = Gtk.MenuItem(label="Switch")
        menu.append(menu_items)
        menu_items.show_all()
        menu_items.set_submenu(switch_menu())

    ind.set_menu(menu)

    # update information every 60 seconds, for the battery level and for dongles that send no messages
    GLib.timeout_add(60000, refresh, None)

    # read the values right away, the menu can be used in the meantime
    refresh(None)

    Gtk.main()
