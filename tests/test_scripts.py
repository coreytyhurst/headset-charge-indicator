"""Runs the scripts as a user would."""

import os
import re
import subprocess
import sys
import unittest

from helpers import HERE, FakeBinaryTest

ROOT = os.path.dirname(HERE)


class MissingLibraryTest(FakeBinaryTest):
    def run_script(self, script, gi_module):
        """Run it with a stand-in for the gi module, which wins over an installed one."""
        os.makedirs(os.path.join(self.dir, 'gi'), exist_ok=True)
        with open(os.path.join(self.dir, 'gi', '__init__.py'), 'w', encoding='utf-8') as f:
            f.write(gi_module)
        return subprocess.run([sys.executable, os.path.join(ROOT, script)], capture_output=True, text=True,
                              timeout=20, check=False, env={**os.environ, 'PYTHONPATH': self.dir})

    def test_says_which_package_is_missing(self):
        no_gi = 'raise ImportError("No module named gi")'
        no_appindicator = ('import sys, types\n'
                           'repository = sys.modules["gi.repository"] = types.ModuleType("gi.repository")\n'
                           'repository.Gtk = repository.GLib = None\n'
                           'def require_version(name, version):\n'
                           '    if name != "Gtk":\n'
                           '        raise ValueError(name + " not available")\n')
        for script in ('headset-charge-indicator.py', 'test-app-indicator.py'):
            for gi_module, package in ((no_gi, 'python3-gi'), (no_appindicator, 'gir1.2-ayatanaappindicator3-0.1')):
                with self.subTest(script=script, package=package):
                    result = self.run_script(script, gi_module)
                    self.assertEqual(result.returncode, 1)
                    self.assertIn(package, result.stderr)
                    self.assertNotIn('Traceback', result.stderr)


class InstallTest(FakeBinaryTest):
    def setUp(self):
        super().setUp()
        self.entry = os.path.join(self.dir, '.config', 'autostart', 'headset-charge-indicator.desktop')

    def install(self, *arguments, code=0):
        # HOME is a temporary directory, so the real autostart entry is never touched
        result = subprocess.run([os.path.join(ROOT, 'install.sh'), *arguments], capture_output=True, text=True,
                                timeout=20, check=False, stdin=subprocess.DEVNULL,
                                env={'PATH': os.environ['PATH'], 'HOME': self.dir})
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def exec_line(self):
        with open(self.entry, encoding='utf-8') as f:
            return next(line.rstrip('\n') for line in f if line.startswith('Exec='))

    def test_without_flags(self):
        self.install()
        self.assertEqual(self.exec_line(), f'Exec=python3 "{ROOT}/headset-charge-indicator.py"')

    def test_flags_are_added(self):
        self.install('--battery-icon', '--low-battery', '10')
        self.assertTrue(self.exec_line().endswith('.py" --battery-icon --low-battery 10'))

    def test_special_characters_are_quoted(self):
        self.install('--switch-command', self.command('a "b" 100% $x'))
        # as the desktop entry specification wants it: % doubled, quotes and $ escaped, and backslashes escaped again
        self.assertTrue(self.exec_line().endswith(r'/a \\"b\\" 100%% \\$x"'), self.exec_line())

    def command(self, name):
        path = os.path.join(self.dir, name)
        with open(path, 'w', encoding='utf-8') as f:
            f.write('#!/bin/sh\n')
        os.chmod(path, 0o755)
        return path

    def test_mistakes_are_reported_instead_of_installed(self):
        for arguments in (['--unistall'], ['--batery-icon'], ['stray'], ['--low-battery'], ['--low-battery', 'x'],
                          ['--switch-command'], ['--switch-command', '/nonexistent/switch'],
                          ['--headsetcontrol-binary', 'no-such-command']):
            with self.subTest(arguments):
                self.install(*arguments, code=2)
                self.assertFalse(os.path.exists(self.entry))

    def test_relative_paths_become_absolute(self):
        # the indicator is not started in this directory at login
        path = self.command('switch.sh')
        self.install('--switch-command', os.path.relpath(path))
        self.assertTrue(self.exec_line().endswith(f' --switch-command {path}'), self.exec_line())
        self.install('--force', '--switch-command=' + os.path.relpath(path))
        self.assertTrue(self.exec_line().endswith(f' --switch-command {path}'), self.exec_line())

    def test_knows_every_option_of_the_indicator(self):
        with open(os.path.join(ROOT, 'headset-charge-indicator.py'), encoding='utf-8') as f:
            options = re.findall(r"""add_argument\(['"](--[a-z-]+)""", f.read())
        self.assertEqual(len(options), 5)
        for option in options:
            value = {'--low-battery': ['10'], '--switch-command': ['true'],
                     '--headsetcontrol-binary': ['true']}.get(option, [])
            self.install('--force', option, *value)
            self.assertIn(option, self.exec_line())

    def test_customised_entry_is_kept(self):
        self.install('--battery-icon')
        before = self.exec_line()
        self.assertIn('--battery-icon', self.install(code=1))
        self.assertEqual(self.exec_line(), before)

    def test_same_entry_again_is_fine(self):
        self.install('--battery-icon')
        self.install('--battery-icon')

    def test_force_replaces_it(self):
        self.install('--battery-icon')
        self.install('--force')
        self.assertNotIn('--battery-icon', self.exec_line())

    def test_uninstall(self):
        self.install()
        self.install('--uninstall')
        self.assertFalse(os.path.exists(self.entry))
        self.install('--uninstall')

    def test_help_changes_nothing(self):
        self.assertIn('--uninstall', self.install('--help'))
        self.assertFalse(os.path.exists(self.entry))


if __name__ == '__main__':
    unittest.main()
