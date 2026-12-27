import unittest
from unittest import mock

from helpers import FakeBinaryTest, nova5

import headsetcontrol
from headsetcontrol import read_status

NO_DEVICE = {'name': 'HeadsetControl', 'version': '4.4.0', 'device_count': 0, 'devices': []}


class ReadStatusTest(FakeBinaryTest):
    def read(self, output, **kwargs):
        return read_status(self.fake_binary(output, **kwargs))

    def assert_not_available(self, status):
        self.assertFalse(status.online)
        self.assertEqual(status.charge_text, 'N/A')
        self.assertEqual(status.capabilities, frozenset())

    def test_online(self):
        status = self.read(nova5(battery={'status': 'BATTERY_AVAILABLE', 'level': 31}))
        self.assertTrue(status.online)
        self.assertEqual(status.device_id, '1038:2232')
        self.assertEqual(status.battery_level, 31)
        self.assertEqual(status.charge_text, '31%')
        self.assertEqual(status.chatmix, 64)
        self.assertEqual(status.sidetone, 0)
        self.assertEqual(status.presets, ('flat', 'bass', 'focus', 'smiley'))
        self.assertIn('CAP_VOLUME_LIMITER', status.capabilities)
        self.assertNotIn('CAP_LIGHTS', status.capabilities)

    def test_one_call_per_read(self):
        self.read(nova5())
        self.assertEqual(self.calls(), ['-o json'])

    def test_charging_hides_the_level(self):
        status = self.read(nova5(battery={'status': 'BATTERY_CHARGING', 'level': 99}))
        self.assertTrue(status.online)
        self.assertTrue(status.charging)
        self.assertEqual(status.charge_text, 'Chg')

    def test_offline(self):
        status = self.read(nova5(status='partial', battery={'status': 'BATTERY_UNAVAILABLE', 'level': -1},
                                 errors={'battery': 'Device is offline or not responding'}))
        self.assertFalse(status.online)
        self.assertEqual(status.charge_text, 'Off')
        # still known, so the menus stay visible
        self.assertIn('CAP_SIDETONE', status.capabilities)

    def test_battery_read_error(self):
        for state in ('BATTERY_TIMEOUT', 'BATTERY_ERROR'):
            with self.subTest(state):
                status = self.read(nova5(battery={'status': state, 'level': -1}))
                self.assertTrue(status.online)
                self.assertEqual(status.charge_text, 'N/A')

    def test_failed_battery_read_does_not_count_as_off(self):
        # HeadsetControl reports every battery error as unavailable
        status = self.read(nova5(status='partial', battery={'status': 'BATTERY_UNAVAILABLE', 'level': -1},
                                 errors={'battery': 'Timed out reading from device'}))
        self.assertTrue(status.online)
        self.assertEqual(status.charge_text, 'N/A')

    def test_impossible_battery_levels(self):
        # HeadsetControl 3.1 does not limit the level of a Logitech G930
        for level, text in ((104, '100%'), (-93, 'N/A'), ('x', 'N/A'), (0, '0%')):
            with self.subTest(level):
                status = self.read(nova5(battery={'status': 'BATTERY_AVAILABLE', 'level': level}))
                self.assertEqual(status.charge_text, text)

    def test_unavailable_battery_without_an_error_counts_as_off(self):
        self.assertFalse(self.read(nova5(battery={'status': 'BATTERY_UNAVAILABLE', 'level': -1})).online)

    def test_presets_without_names_are_numbered(self):
        status = self.read(nova5(equalizer_presets=None, equalizer_presets_count=3))
        self.assertEqual(status.presets, ('preset 1', 'preset 2', 'preset 3'))

    def test_valid_json_counts_even_with_an_error_exit(self):
        self.assertTrue(self.read(nova5(), exit_code=1).online)

    def test_no_device(self):
        self.assert_not_available(self.read(NO_DEVICE, exit_code=1))

    def test_unusable_output(self):
        for output in ('', 'No supported device found', '[]', 'null', '{"devices": null}',
                       '{"devices": [null]}', '{"devices": {}}'):
            with self.subTest(output):
                self.assert_not_available(self.read(output))

    def test_missing_binary(self):
        self.assert_not_available(read_status('/nonexistent/headsetcontrol'))

    def test_timeout(self):
        with mock.patch.object(headsetcontrol, 'TIMEOUT', 0.2):
            self.assert_not_available(self.read(nova5(), sleep=5))

    def test_battery_only_headset(self):
        status = self.read(nova5(capabilities=['CAP_BATTERY_STATUS'], chatmix=None, sidetone=None,
                                 equalizer_presets=None, equalizer_presets_count=None))
        self.assertTrue(status.online)
        self.assertIsNone(status.chatmix)
        self.assertIsNone(status.sidetone)
        self.assertEqual(status.presets, ())

    def test_headset_without_battery_is_online(self):
        status = self.read(nova5(capabilities=['CAP_SIDETONE'], battery=None))
        self.assertTrue(status.online)
        self.assertEqual(status.charge_text, 'N/A')


if __name__ == '__main__':
    unittest.main()
