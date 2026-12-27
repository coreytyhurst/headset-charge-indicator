import json
import os
import unittest

from helpers import FakeBinaryTest, nova5

from headsetcontrol import SETTINGS, SavedSettings, Status, apply_setting, read_status

BY_NAME = {setting.name: setting for setting in SETTINGS}
NOVA5_ID = '1038:2232'


def action(status):
    return {'devices': [], 'actions': [{'capability': 'CAP_SIDETONE', 'status': status, 'value': 16}]}


class ChoicesTest(FakeBinaryTest):
    def status(self, **changes):
        return read_status(self.fake_binary(nova5(**changes)))

    def test_nova5_has_all_sidetone_steps(self):
        choices = BY_NAME['sidetone'].choices(self.status())
        self.assertEqual([value for _, value in choices], [0, 16, 27, 38, 49, 60, 71, 82, 93, 104, 128])
        self.assertEqual(choices[0][0], 'off')

    def test_other_headsets_keep_five_sidetone_levels(self):
        choices = BY_NAME['sidetone'].choices(self.status(id_product='0x12ad'))
        self.assertEqual([value for _, value in choices], [0, 32, 64, 96, 128])

    def test_nova7_gen2_sidetone_marks_what_was_picked(self):
        # its four steps are read back as exactly these values
        setting = BY_NAME['sidetone']
        status = self.status(id_product='0x227e')
        self.assertEqual([value for _, value in setting.choices(status)], [0, 43, 85, 128])

    def test_presets_come_from_the_headset(self):
        self.assertEqual(BY_NAME['equalizer_preset'].choices(self.status()),
                         (('Flat', 0), ('Bass', 1), ('Focus', 2), ('Smiley', 3)))

    def test_values_are_accepted_by_headsetcontrol(self):
        limits = {'sidetone': 128, 'microphone_volume': 128, 'mute_led_brightness': 3,
                  'volume_limiter': 1, 'equalizer_preset': 3, 'inactive_time': 90, 'led': 1}
        self.assertEqual(set(limits), set(BY_NAME))
        for name, limit in limits.items():
            for _, value in BY_NAME[name].choices(self.status()):
                self.assertTrue(0 <= value <= limit, (name, value))


class CurrentValueTest(FakeBinaryTest):
    def test_sidetone_is_read_from_the_headset(self):
        for level in (0, 16, 128):
            self.assertEqual(BY_NAME['sidetone'].current(Status(device_id=NOVA5_ID, sidetone=level), 60), level)

    def test_sidetone_between_two_choices_shows_the_nearest(self):
        self.assertEqual(BY_NAME['sidetone'].current(Status(device_id='1:2', sidetone=85), None), 96)

    def test_low_sidetone_is_not_shown_as_off(self):
        self.assertEqual(BY_NAME['sidetone'].current(Status(device_id='1:2', sidetone=5), None), 32)

    def test_unreadable_setting_shows_the_saved_value(self):
        status = Status(device_id=NOVA5_ID)
        self.assertEqual(BY_NAME['microphone_volume'].current(status, 64), 64)
        self.assertIsNone(BY_NAME['microphone_volume'].current(status, None))

    def test_preset_is_read_if_the_headset_reports_it(self):
        status = Status(presets=('flat', 'bass'), active_preset=1)
        self.assertEqual(BY_NAME['equalizer_preset'].current(status, 0), 1)


class ApplySettingTest(FakeBinaryTest):
    def test_targets_the_device_and_reports_success(self):
        binary = self.fake_binary(action('success'))
        self.assertTrue(apply_setting(binary, NOVA5_ID, BY_NAME['sidetone'], 16))
        self.assertEqual(self.calls(), ['-d 0x1038:0x2232 -s 16 -o json'])

    def test_failure(self):
        for output in (action('failure'), {'devices': []}, {'actions': None}, {'actions': [None]}, 'garbage'):
            with self.subTest(output):
                self.assertFalse(apply_setting(self.fake_binary(output), NOVA5_ID, BY_NAME['sidetone'], 16))


class SavedSettingsTest(FakeBinaryTest):
    def setUp(self):
        super().setUp()
        self.path = os.path.join(self.dir, 'state', 'settings.json')

    def test_round_trip_per_device(self):
        SavedSettings(self.path).set(NOVA5_ID, 'volume_limiter', 1)
        SavedSettings(self.path).set('1:2', 'volume_limiter', 0)
        saved = SavedSettings(self.path)
        self.assertEqual(saved.get(NOVA5_ID), {'volume_limiter': 1})
        self.assertEqual(saved.get('1:2'), {'volume_limiter': 0})
        self.assertEqual(saved.get('3:4'), {})
        self.assertEqual(os.listdir(os.path.dirname(self.path)), ['settings.json'])

    def test_unusable_file_counts_as_empty(self):
        os.makedirs(os.path.dirname(self.path))
        for content in ('', '{"1038:22', '[]', json.dumps({NOVA5_ID: 5}), json.dumps({NOVA5_ID: {'led': 'x'}})):
            with self.subTest(content):
                with open(self.path, 'w', encoding='utf-8') as f:
                    f.write(content)
                self.assertEqual(SavedSettings(self.path).get(NOVA5_ID), {})

    def test_unwritable_path_does_not_raise(self):
        saved = SavedSettings('/proc/nope/settings.json')
        saved.set(NOVA5_ID, 'led', 1)
        self.assertEqual(saved.get(NOVA5_ID), {'led': 1})


if __name__ == '__main__':
    unittest.main()
