import os
import unittest
from unittest import mock

from helpers import FakeBinaryTest

import switchsound
from switchsound import run_switch_command


class RunSwitchCommandTest(FakeBinaryTest):
    def test_returns_the_exit_code(self):
        self.assertEqual(run_switch_command(self.fake_binary('', exit_code=3), -1), 3)
        self.assertEqual(self.calls(), ['-1'])

    def test_command_that_cannot_run(self):
        self.assertIsNone(run_switch_command('/nonexistent/switch', -1))
        path = self.fake_binary('')
        os.chmod(path, 0o644)
        self.assertIsNone(run_switch_command(path, -1))

    def test_stuck_command(self):
        with mock.patch.object(switchsound, 'TIMEOUT', 0.2):
            self.assertIsNone(run_switch_command(self.fake_binary('', sleep=5), -1))


if __name__ == '__main__':
    unittest.main()
