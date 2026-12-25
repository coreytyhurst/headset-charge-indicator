"""Tests the indicator itself, with stand-ins for the widgets. Needs the GTK libraries, but no desktop."""

import argparse
import importlib.util
import os
import queue
import time
import unittest
from unittest import mock

from helpers import HERE, FakeBinaryTest, nova5

from headsetcontrol import SETTINGS, LowBatteryAlert, SavedSettings, read_status
from worker import Worker

try:
    from desktop_libs import load
    load()
    HAVE_LIBS = True
except (ImportError, SystemExit):
    HAVE_LIBS = False

ON = {'status': 'BATTERY_AVAILABLE', 'level': 42}
OFF = {'status': 'BATTERY_UNAVAILABLE', 'level': -1}


@unittest.skipUnless(HAVE_LIBS, 'the GTK libraries are not installed')
class IndicatorTest(FakeBinaryTest):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(os.environ, {'XDG_RUNTIME_DIR': self.dir})
        patcher.start()
        self.addCleanup(patcher.stop)
        spec = importlib.util.spec_from_file_location(
            'indicator', os.path.join(os.path.dirname(HERE), 'headset-charge-indicator.py'))
        self.app = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.app)
        self.app.args = argparse.Namespace(verbose=False, battery_icon=False)
        self.app.low_battery_alert = LowBatteryAlert(0)
        self.app.ind, self.app.charge, self.app.chatmix = mock.Mock(), mock.Mock(), mock.Mock()
        self.delivered = queue.Queue()
        self.app.worker = Worker(self.delivered.put)

    def deliver_next(self):
        """Do what the main loop does with a result from the worker."""
        self.delivered.get(timeout=5)()

    def refresh(self):
        self.assertTrue(self.app.refresh(None))
        self.deliver_next()

    def headset(self, battery):
        self.app.HEADSETCONTROL_BINARY = self.fake_binary(nova5(battery=battery))

    def switch_command(self, exit_code):
        path = os.path.join(self.dir, 'switch')
        with open(path, 'w', encoding='utf-8') as f:
            f.write(f'#!/bin/sh\nexit {exit_code}\n')
        os.chmod(path, 0o755)
        self.app.SWITCHSOUND_BINARY = path

    def icon(self):
        return os.path.basename(self.app.ind.set_icon_full.call_args[0][0])

    def test_missing_switch_command_does_not_stop_the_refresh(self):
        self.headset(ON)
        self.app.SWITCHSOUND_BINARY = '/nonexistent/switch'
        self.refresh()
        self.app.charge.set_label.assert_called_with('Charge: 42%')
        self.app.switch_sound(None, 2)
        self.deliver_next()
        # switching is followed by a refresh
        self.deliver_next()

    def test_silent_headset_does_not_block(self):
        self.app.HEADSETCONTROL_BINARY = self.fake_binary(nova5(battery=ON), sleep=1)
        start = time.monotonic()
        result = self.app.refresh(None)
        self.assertLess(time.monotonic() - start, 0.5)
        # keeps the timer running
        self.assertTrue(result)
        self.app.charge.set_label.assert_not_called()

    def test_setting_is_applied_and_saved_then_everything_is_read_again(self):
        self.app.saved_settings = SavedSettings(os.path.join(self.dir, 'settings.json'))
        binary = self.fake_binary({**nova5(battery=ON), 'actions': [{'status': 'success'}]})
        self.app.HEADSETCONTROL_BINARY = binary
        setting = next(setting for setting in SETTINGS if setting.name == 'volume_limiter')
        menu = mock.Mock(setting=setting, status=read_status(binary), updating=False)
        self.app.SettingMenu.choose(menu, None, 1)
        self.deliver_next()
        self.assertEqual(self.app.saved_settings.get('1038:2232'), {'volume_limiter': 1})
        self.deliver_next()
        self.assertEqual(self.calls()[1:], ['-d 1038:2232 --volume-limiter 1 -o json', '-o json'])

    def test_low_battery_alert_that_was_not_shown_is_repeated(self):
        self.app.low_battery_alert = LowBatteryAlert(50)
        self.headset(ON)
        for shown, armed in ((False, True), (True, False)):
            with mock.patch.object(self.app, 'notify_low_battery', return_value=shown) as notify:
                self.refresh()
                self.deliver_next()
                notify.assert_called_once()
            self.assertEqual(self.app.low_battery_alert.armed, armed)

    def test_switch_icon(self):
        self.headset(ON)
        for code, icon in ((0, 'audio-card'), (1, 'audio-speakers'), (3, 'audio-headphones'), (0, 'audio-headphones')):
            self.switch_command(code)
            self.refresh()
            self.assertEqual(self.icon(), icon)

    def test_battery_icon_wins_over_the_switch_icon(self):
        self.app.args.battery_icon = True
        self.switch_command(1)
        self.headset(ON)
        self.refresh()
        self.assertEqual(self.icon(), 'battery-42.svg')

    def test_switch_icon_is_back_when_there_is_no_battery_level(self):
        self.app.args.battery_icon = True
        self.switch_command(1)
        self.headset(OFF)
        self.refresh()
        self.assertEqual(self.icon(), 'audio-speakers')

    def test_chatmix_means_nothing_while_the_headset_is_off(self):
        self.headset(OFF)
        self.refresh()
        self.app.chatmix.set_label.assert_called_with('ChatMix: N/A')
        self.headset(ON)
        self.refresh()
        self.app.chatmix.set_label.assert_called_with('ChatMix: 64')


if __name__ == '__main__':
    unittest.main()
