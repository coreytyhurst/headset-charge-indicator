import contextlib
import io
import os
import time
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

    def printed(self, *arguments):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            run_switch_command(*arguments)
        return output.getvalue()

    def test_output_is_shown_only_if_switching_failed(self):
        self.assertIn('no such card', self.printed(self.fake_binary('no such card', exit_code=1), 2))
        self.assertEqual(self.printed(self.fake_binary('switched'), 2), '')
        # the exit code is the answer to -1, so this did not fail
        self.assertEqual(self.printed(self.fake_binary('headset', exit_code=2), -1), '')

    def test_output_of_a_stuck_command_is_shown(self):
        path = self.fake_binary('')
        with open(path, 'w', encoding='utf-8') as f:
            f.write('#!/bin/sh\necho waiting for the card\nexec sleep 5\n')
        with mock.patch.object(switchsound, 'TIMEOUT', 0.3):
            self.assertIn('waiting for the card', self.printed(path, 2))

    def test_program_left_running_by_the_command_is_not_waited_for(self):
        path = self.fake_binary('')
        with open(path, 'w', encoding='utf-8') as f:
            f.write('#!/bin/sh\nsleep 2 &\nexit 0\n')
        start = time.monotonic()
        self.assertEqual(run_switch_command(path, 2), 0)
        self.assertLess(time.monotonic() - start, 1)

    def test_command_killed_by_a_signal(self):
        path = self.fake_binary('')
        with open(path, 'w', encoding='utf-8') as f:
            f.write('#!/bin/sh\nkill -9 $$\n')
        self.assertEqual(run_switch_command(path, -1), -9)

    def test_stuck_command(self):
        with mock.patch.object(switchsound, 'TIMEOUT', 0.2):
            self.assertIsNone(run_switch_command(self.fake_binary('', sleep=5), -1))

    def test_stuck_command_takes_its_children_along(self):
        marker = os.path.join(self.dir, 'marker')
        path = os.path.join(self.dir, 'switch')
        with open(path, 'w', encoding='utf-8') as f:
            # not "exec", so the shell waits for a child process, as a script that calls pactl does
            f.write(f'#!/bin/sh\n(sleep 0.6; touch "{marker}")\ntrue\n')
        os.chmod(path, 0o755)
        with mock.patch.object(switchsound, 'TIMEOUT', 0.2):
            self.assertIsNone(run_switch_command(path, 2))
        time.sleep(0.8)
        self.assertFalse(os.path.exists(marker))


if __name__ == '__main__':
    unittest.main()
