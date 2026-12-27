"""Tests the indicator itself, with stand-ins for the widgets. Needs the GTK libraries, but no desktop."""

import argparse
import importlib.util
import os
import queue
import threading
import time
import unittest
from unittest import mock

from helpers import HERE, FakeBinaryTest, nova5

from headsetcontrol import SETTINGS, LowBatteryAlert, SavedSettings
from worker import Worker

try:
    from desktop_libs import load
    load()
    HAVE_LIBS = True
except (ImportError, SystemExit):
    HAVE_LIBS = False

ON = {'status': 'BATTERY_AVAILABLE', 'level': 42}
OFF = {'status': 'BATTERY_UNAVAILABLE', 'level': -1}


class FakeItem:
    """Like a GTK menu item, a change of the mark by the program counts as a click too."""

    def __init__(self, label):
        self.active, self.sensitive, self.visible, self.on_activate = False, True, False, None

    def connect(self, signal, function, value):
        self.on_activate = lambda: function(self, value)

    def set_active(self, active):
        if active != self.active:
            self.active = active
            self.on_activate()

    def click(self):
        self.set_active(not self.active)

    def set_sensitive(self, sensitive):
        self.sensitive = sensitive

    def set_visible(self, visible):
        self.visible = visible

    def set_draw_as_radio(self, radio):
        pass

    def set_submenu(self, menu):
        pass

    def show(self):
        self.visible = True


class FakeGtk:
    MenuItem = CheckMenuItem = FakeItem
    Menu = mock.Mock
    main_quit = mock.Mock()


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
        self.app.switch_worker = Worker(self.delivered.put)
        self.app.watcher = mock.Mock()
        # runs before the temporary directory is removed, which a job may still be using
        self.addCleanup(self.finish_jobs)

    def finish_jobs(self):
        """Wait until the worker has done everything it was given."""
        for worker in (self.app.switch_worker, self.app.worker):
            finished = threading.Event()
            worker.submit(finished.set)
            self.assertTrue(finished.wait(5))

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

    def test_switching_does_not_wait_for_a_silent_headset(self):
        self.app.HEADSETCONTROL_BINARY = self.fake_binary(nova5(battery=ON), sleep=1)
        self.app.refresh(None)
        switched = threading.Event()
        with mock.patch.object(self.app, 'run_switch_command', side_effect=lambda *a, **k: switched.set()):
            self.app.SWITCHSOUND_BINARY = 'switch'
            self.app.switch_sound(None, 2)
            self.assertTrue(switched.wait(0.5))
            self.finish_jobs()

    def test_exit_does_not_wait_for_a_silent_headset(self):
        self.app.HEADSETCONTROL_BINARY = self.fake_binary(nova5(battery=ON), sleep=1)
        self.app.refresh(None)
        with mock.patch.object(self.app.Gtk, 'main_quit') as main_quit:
            self.app.quit_app(None)
            main_quit.assert_called_once()

    def test_exit_right_after_a_change_applies_and_saves_it_first(self):
        menu = self.setting_menu('volume_limiter')
        FakeGtk.main_quit.reset_mock()
        menu.items[1].click()
        self.app.quit_app(None)
        # the icon goes away at once, so it is clear that the click on Exit arrived
        self.app.ind.set_status.assert_called_with(self.app.appindicator.IndicatorStatus.PASSIVE)
        FakeGtk.main_quit.assert_not_called()
        while not FakeGtk.main_quit.called:
            self.deliver_next()
        self.assertIn('-d 0x1038:0x2232 --volume-limiter 1 -o json', self.calls())
        self.assertEqual(self.app.saved_settings.get('1038:2232'), {'volume_limiter': 1})

    def setting_menu(self, name, succeeds=True):
        """A menu for one setting of a headset that is on, with stand-ins for its widgets."""
        patcher = mock.patch.object(self.app, 'Gtk', FakeGtk)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.app.saved_settings = SavedSettings(os.path.join(self.dir, 'settings.json'))
        self.app.HEADSETCONTROL_BINARY = self.fake_binary(
            {**nova5(battery=ON), 'actions': [{'status': 'success' if succeeds else 'failure'}]})
        menu = self.app.SettingMenu(next(setting for setting in SETTINGS if setting.name == name))
        self.app.setting_menus.append(menu)
        self.refresh()
        return menu

    def marked(self, menu):
        return [value for value, item in menu.items.items() if item.active]

    def test_setting_is_applied_and_saved_then_everything_is_read_again(self):
        menu = self.setting_menu('volume_limiter')
        self.assertEqual(self.marked(menu), [])
        menu.items[1].click()
        self.deliver_next()
        self.assertEqual(self.app.saved_settings.get('1038:2232'), {'volume_limiter': 1})
        self.deliver_next()
        self.assertEqual(self.marked(menu), [1])
        self.assertEqual(self.calls(), ['-o json', '-d 0x1038:0x2232 --volume-limiter 1 -o json', '-o json'])

    def test_failed_setting_is_not_saved_and_the_mark_goes_back(self):
        menu = self.setting_menu('volume_limiter', succeeds=False)
        self.app.saved_settings.set('1038:2232', 'volume_limiter', 0)
        menu.items[1].click()
        self.deliver_next()
        self.deliver_next()
        self.assertEqual(self.app.saved_settings.get('1038:2232'), {'volume_limiter': 0})
        self.assertEqual(self.marked(menu), [0])

    def test_mark_stays_on_the_last_click_while_older_values_arrive(self):
        # sidetone is read from the headset, which reports 0
        menu = self.setting_menu('sidetone')
        self.app.refresh(None)
        menu.items[60].click()
        menu.items[128].click()
        self.assertEqual(self.marked(menu), [128])
        # the refresh from before the clicks, then the first setting
        for _ in range(2):
            self.deliver_next()
            self.assertEqual(self.marked(menu), [128])
        # the second setting, and the refresh after it: now the headset's own value counts again
        self.deliver_next()
        self.finish_jobs()
        while not self.delivered.empty():
            self.deliver_next()
        self.assertEqual(self.marked(menu), [0])

    def test_settings_are_disabled_while_the_headset_is_off(self):
        menu = self.setting_menu('volume_limiter')
        self.assertTrue(menu.item.sensitive)
        self.headset(OFF)
        self.refresh()
        self.assertFalse(menu.item.sensitive)
        self.assertTrue(menu.item.visible)

    def test_unsupported_setting_is_hidden(self):
        self.assertFalse(self.setting_menu('led').item.visible)

    def test_entries_are_shown_only_if_the_headset_reports_them(self):
        charge, chatmix = FakeItem('Charge'), FakeItem('ChatMix')
        self.app.capability_items[:] = [(charge, 'CAP_BATTERY_STATUS'), (chatmix, 'CAP_CHATMIX_STATUS')]
        self.app.HEADSETCONTROL_BINARY = self.fake_binary(nova5(battery=ON, capabilities=['CAP_BATTERY_STATUS']))
        self.refresh()
        self.assertEqual((charge.visible, chatmix.visible), (True, False))
        self.app.HEADSETCONTROL_BINARY = self.fake_binary(nova5(battery=ON, capabilities=['CAP_CHATMIX_STATUS']))
        self.refresh()
        self.assertEqual((charge.visible, chatmix.visible), (False, True))

    def test_headset_is_watched(self):
        self.headset(OFF)
        self.refresh()
        self.app.watcher.watch.assert_called_with('1038:2232')

    def test_panel_label(self):
        for battery, text in ((ON, '42%'), (OFF, 'Off'), ({'status': 'BATTERY_CHARGING', 'level': 42}, 'Chg')):
            self.headset(battery)
            self.refresh()
            self.app.ind.set_label.assert_called_with(text, '999%')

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
        for code, icon in ((0, 'audio-card'), (1, 'audio-speakers'), (3, 'audio-headphones'), (0, 'audio-headphones'),
                           ('$(kill -9 $$)', 'audio-headphones')):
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
