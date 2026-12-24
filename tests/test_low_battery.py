import unittest

import helpers  # noqa: F401  (sets up the import path)

from headsetcontrol import LowBatteryAlert, Status


def battery(level, state='BATTERY_AVAILABLE'):
    return Status(device_id='1038:2232', battery_status=state, battery_level=level)


class LowBatteryAlertTest(unittest.TestCase):
    def alerts(self, threshold, *statuses):
        alert = LowBatteryAlert(threshold)
        return [alert.check(status) for status in statuses]

    def test_fires_once_at_the_threshold(self):
        self.assertEqual(self.alerts(20, battery(21), battery(20), battery(19), battery(5)),
                         [False, True, False, False])

    def test_small_rise_does_not_rearm(self):
        self.assertEqual(self.alerts(20, battery(20), battery(24), battery(20)), [True, False, False])

    def test_rearms_well_above_the_threshold(self):
        self.assertEqual(self.alerts(20, battery(20), battery(25), battery(20)), [True, False, True])

    def test_rearms_on_charging(self):
        self.assertEqual(self.alerts(20, battery(20), battery(10, 'BATTERY_CHARGING'), battery(15)),
                         [True, False, True])

    def test_switching_off_and_on_does_not_repeat_it(self):
        self.assertEqual(self.alerts(20, battery(20), battery(-1, 'BATTERY_UNAVAILABLE'), Status(), battery(19)),
                         [True, False, False, False])

    def test_rearm_repeats_an_alert_that_was_not_shown(self):
        alert = LowBatteryAlert(20)
        self.assertTrue(alert.check(battery(15)))
        alert.rearm()
        self.assertTrue(alert.check(battery(14)))

    def test_zero_turns_it_off(self):
        self.assertEqual(self.alerts(0, battery(1), battery(0)), [False, False])


if __name__ == '__main__':
    unittest.main()
