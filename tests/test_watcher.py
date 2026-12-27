import os
import unittest
from unittest import mock

from helpers import FakeBinaryTest

import watcher
from watcher import DongleWatcher, event_devices


class FakeGLib:
    """Collects what the main loop would call."""
    PRIORITY_DEFAULT = 0
    IOCondition = mock.Mock(IN=1, HUP=16, ERR=8)

    def __init__(self):
        self.watches, self.timers = {}, []

    def io_add_watch(self, fd, priority, condition, function):
        self.watches[fd] = function
        return fd

    def source_remove(self, source):
        del self.watches[source]

    def timeout_add(self, milliseconds, function):
        self.timers.append((milliseconds, function))


class DongleWatcherTest(FakeBinaryTest):
    def setUp(self):
        super().setUp()
        self.glib, self.refresh, self.busy, self.now = FakeGLib(), mock.Mock(), False, 1000
        for name, value in (('SYSFS', os.path.join(self.dir, 'sys')), ('DEV', os.path.join(self.dir, 'dev'))):
            os.mkdir(value)
            patcher = mock.patch.object(watcher, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch('time.monotonic', lambda: self.now)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.watcher = DongleWatcher(self.glib, self.refresh, lambda: self.busy)
        self.addCleanup(self.watcher.close)
        self.writers = {}

    def add_device(self, name, hid_id='0003:00001038:00002232'):
        """A named pipe can stand in for the device: it can be opened for reading, and events written to it."""
        os.makedirs(os.path.join(self.dir, 'sys', name, 'device'))
        with open(os.path.join(self.dir, 'sys', name, 'device', 'uevent'), 'w', encoding='utf-8') as f:
            f.write(f'DRIVER=hid-generic\nHID_ID={hid_id}\nHID_NAME=Something\n')
        os.mkfifo(os.path.join(self.dir, 'dev', name))

    def connect(self, name):
        self.writers[name] = os.open(os.path.join(self.dir, 'dev', name), os.O_WRONLY)

    def event(self, name='hidraw1', data=b'\xb9\x03'):
        """What the main loop does when the dongle sends something. Returns whether it keeps watching."""
        os.write(self.writers[name], data)
        (fd, function), = self.glib.watches.items()
        return function(fd, 1)

    def watch_one(self):
        self.add_device('hidraw1')
        self.watcher.watch('1038:2232')
        self.connect('hidraw1')

    def test_finds_only_the_channels_of_this_headset(self):
        self.add_device('hidraw0')
        self.add_device('hidraw1', '0003:0000046D:00000A1F')
        self.add_device('hidraw2')
        self.assertEqual([os.path.basename(path) for path in event_devices('1038:2232')], ['hidraw0', 'hidraw2'])
        self.assertEqual([os.path.basename(path) for path in event_devices('046d:0a1f')], ['hidraw1'])
        self.assertEqual(event_devices('f00b:a00c'), [])

    def test_event_is_followed_by_one_refresh(self):
        self.watch_one()
        self.assertTrue(self.event())
        self.assertTrue(self.event())
        # not at once, the headset may need a moment to answer
        self.refresh.assert_not_called()
        (delay, function), = self.glib.timers
        self.assertEqual(delay, 1000)
        # a true value would repeat the timer
        self.assertFalse(function())
        self.refresh.assert_called_once()

    def test_many_events_do_not_cause_many_refreshes(self):
        self.watch_one()
        self.event()
        self.glib.timers.pop()[1]()
        self.now += 1
        self.event()
        self.assertEqual(self.glib.timers.pop()[0], 4000)

    def test_answers_to_our_own_reads_are_ignored(self):
        self.watch_one()
        self.busy = True
        self.assertTrue(self.event())
        self.assertEqual(self.glib.timers, [])
        # but they were taken out, so the main loop does not spin
        self.busy = False
        self.event()
        self.assertEqual(len(self.glib.timers), 1)

    def test_watching_again_does_not_open_it_twice(self):
        self.watch_one()
        self.watcher.watch('1038:2232')
        self.assertEqual(len(self.glib.watches), 1)

    def test_unplugged_dongle_is_let_go_and_found_again(self):
        self.watch_one()
        (fd, function), = self.glib.watches.items()
        os.close(self.writers['hidraw1'])
        self.assertFalse(function(fd, 16))
        del self.glib.watches[fd]
        with self.assertRaises(OSError):
            os.fstat(fd)
        self.assertEqual(len(self.glib.timers), 1)
        self.watcher.watch(None)
        self.watcher.watch('1038:2232')
        self.assertEqual(len(self.glib.watches), 1)

    def test_other_headset_replaces_the_first(self):
        self.watch_one()
        self.add_device('hidraw5', '0003:0000046D:00000A1F')
        self.watcher.watch('046d:0a1f')
        self.assertEqual(len(self.glib.watches), 1)
        self.connect('hidraw5')
        self.event('hidraw5')
        self.assertEqual(len(self.glib.timers), 1)

    def test_device_that_cannot_be_opened_is_skipped(self):
        self.add_device('hidraw1')
        with mock.patch('os.open', side_effect=PermissionError):
            self.watcher.watch('1038:2232')
        self.assertEqual(self.glib.watches, {})


if __name__ == '__main__':
    unittest.main()
