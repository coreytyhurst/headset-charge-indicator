"""Notices when the headset is switched on or off, without asking it all the time. No GTK in here.

Many dongles send a message then. The kernel passes these on through /dev/hidraw*, and waiting for them takes no
processor time. What they mean differs per headset, so any message leads to a normal refresh.
"""

import os
import time

SYSFS = '/sys/class/hidraw'
DEV = '/dev'

# seconds; the headset may not answer right after it is switched on
DELAY = 1
# seconds; some headsets also send a message for every step of a volume or chat-mix wheel
MIN_INTERVAL = 5


def event_devices(device_id):
    """The device files for a headset like "1038:2232". A dongle usually has several."""
    wanted = [int(number, 16) for number in device_id.split(':')]
    found = []
    try:
        names = sorted(os.listdir(SYSFS))
    except OSError:
        return []
    for name in names:
        try:
            with open(os.path.join(SYSFS, name, 'device', 'uevent'), encoding='utf-8') as f:
                # HID_ID=bus:vendor:product
                ids = next(line for line in f if line.startswith('HID_ID=')).split(':')[1:]
            if [int(number, 16) for number in ids] == wanted:
                found.append(os.path.join(DEV, name))
        except (OSError, StopIteration, ValueError):
            continue
    return found


class DongleWatcher:
    def __init__(self, glib, refresh, busy):
        """busy tells whether a message can be the answer to a command that was started here."""
        self.glib, self.refresh, self.busy = glib, refresh, busy
        self.device_id = None
        # event source per open file
        self.sources = {}
        self.waiting = False
        self.last_refresh = float('-inf')

    def watch(self, device_id):
        """Watch this headset from now on. Does nothing if it is watched already."""
        if device_id is None or (device_id == self.device_id and self.sources):
            return
        self.close()
        self.device_id = device_id
        for path in event_devices(device_id):
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
            except OSError:
                # without the permission there is still the refresh every minute
                continue
            condition = self.glib.IOCondition
            self.sources[fd] = self.glib.io_add_watch(fd, self.glib.PRIORITY_DEFAULT,
                                                      condition.IN | condition.HUP | condition.ERR, self.receive)

    def close(self):
        for fd, source in self.sources.items():
            self.glib.source_remove(source)
            os.close(fd)
        self.sources = {}

    def receive(self, fd, condition):
        try:
            connected = bool(os.read(fd, 4096))
        except BlockingIOError:
            return True
        except OSError:
            connected = False
        if not connected:
            # unplugged; returning False removes the event source
            del self.sources[fd]
            os.close(fd)
        if not connected or not self.busy():
            self.schedule()
        return connected

    def schedule(self):
        if self.waiting:
            return
        self.waiting = True
        delay = max(DELAY, self.last_refresh + MIN_INTERVAL - time.monotonic())
        self.glib.timeout_add(int(delay * 1000), self.fire)

    def fire(self):
        self.waiting = False
        self.last_refresh = time.monotonic()
        self.refresh()
        return False
