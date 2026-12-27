"""Runs the scripts as a user would."""

import os
import re
import subprocess
import sys
import unittest

from helpers import HERE, FakeBinaryTest

ROOT = os.path.dirname(HERE)


class MissingLibraryTest(FakeBinaryTest):
    def run_script(self, script, gi_module, *arguments, output=subprocess.PIPE):
        """Run it with a stand-in for the gi module, which wins over an installed one."""
        os.makedirs(os.path.join(self.dir, 'gi'), exist_ok=True)
        with open(os.path.join(self.dir, 'gi', '__init__.py'), 'w', encoding='utf-8') as f:
            f.write(gi_module)
        return subprocess.run([sys.executable, os.path.join(ROOT, script), *arguments], stdout=output, stderr=output,
                              text=True, timeout=20, check=False, env={**os.environ, 'PYTHONPATH': self.dir})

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

    def test_falls_back_to_the_older_appindicator(self):
        only_old = ('import sys, types\n'
                    'repository = sys.modules["gi.repository"] = types.ModuleType("gi.repository")\n'
                    'repository.Gtk = repository.GLib = None\n'
                    'repository.AppIndicator3 = "the old one"\n'
                    'def require_version(name, version):\n'
                    '    if name == "AyatanaAppIndicator3":\n'
                    '        raise ValueError(name + " not available")\n')
        with open(os.path.join(self.dir, 'load.py'), 'w', encoding='utf-8') as f:
            f.write(f'import sys\nsys.path.append({ROOT!r})\nimport desktop_libs\nprint(desktop_libs.load()[2])\n')
        result = self.run_script(os.path.join(self.dir, 'load.py'), only_old)
        self.assertEqual(result.stdout, 'Using AppIndicator\nthe old one\n', result.stderr)
    def test_startup(self):
        """Runs the real startup code, with stand-ins for the libraries, up to the main loop."""
        gi_module = ('import sys, types\n'
                     'from unittest.mock import MagicMock\n'
                     'repository = sys.modules["gi.repository"] = types.ModuleType("gi.repository")\n'
                     'repository.Gtk = Gtk = MagicMock()\n'
                     'repository.GLib = repository.AyatanaAppIndicator3 = MagicMock()\n'
                     'require_version = lambda name, version: None\n'
                     'def main():\n'
                     '    app = sys.modules["__main__"]\n'
                     '    assert app.switch_worker is not app.worker\n'
                     '    print("main loop")\n'
                     'Gtk.main = main\n')
        result = self.run_script('headset-charge-indicator.py', gi_module, '--switch-command', 'true',
                                 '--headsetcontrol-binary', self.fake_binary('{}'))
        self.assertEqual((result.returncode, result.stdout.splitlines()[-1]), (0, 'main loop'), result.stderr)
    def test_exit_and_worker_survive_a_closed_terminal(self):
        # every write to /dev/full fails, like one to a terminal that is gone
        marker = os.path.join(self.dir, 'marker')
        gi_module = ('import sys, threading, types\n'
                     'from unittest.mock import MagicMock\n'
                     'repository = sys.modules["gi.repository"] = types.ModuleType("gi.repository")\n'
                     'repository.Gtk = Gtk = MagicMock()\n'
                     'repository.GLib = repository.AyatanaAppIndicator3 = MagicMock()\n'
                     'require_version = lambda name, version: None\n'
                     'def main():\n'
                     '    app = sys.modules["__main__"]\n'
                     '    app.worker.submit(lambda: 1 / 0)\n'
                     '    alive = threading.Event()\n'
                     '    app.worker.submit(alive.set)\n'
                     '    worker_works = alive.wait(5)\n'
                     '    app.quit_app(None)\n'
                     f'    open({marker!r}, "w").write(f"{{worker_works}} {{Gtk.main_quit.called}}")\n'
                     'Gtk.main = main\n')
        with open('/dev/full', 'w', encoding='utf-8') as full:
            self.run_script('headset-charge-indicator.py', gi_module, '--verbose',
                            '--headsetcontrol-binary', self.fake_binary('no json'), output=full)
        self.assertTrue(os.path.exists(marker))
        with open(marker, encoding='utf-8') as f:
            self.assertEqual(f.read(), 'True True')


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

    def customise(self, line):
        self.install('--force')
        with open(self.entry, 'a', encoding='utf-8') as f:
            f.write(line + '\n')

    def read(self, path):
        with open(path, encoding='utf-8') as f:
            return f.read()

    def test_force_keeps_a_backup_of_every_replaced_entry(self):
        for number in (1, 2):
            self.customise(f'X-Mine={number}')
            self.assertIn(self.entry + '.bak', self.install('--force'))
            self.assertNotIn('X-Mine', self.read(self.entry))
        directory = os.path.dirname(self.entry)
        names = [name for name in os.listdir(directory) if '.bak' in name]
        self.assertEqual(len(names), 2, names)
        self.assertIn('X-Mine=2', self.read(self.entry + '.bak'))
        self.assertIn('X-Mine=1', self.read(os.path.join(directory, next(n for n in names if not n.endswith('.bak')))))
        # a name ending in .desktop would be started at login too
        self.assertFalse([name for name in names if name.endswith('.desktop')])

    def test_force_without_a_difference_makes_no_backup(self):
        self.install()
        self.install('--force')
        self.assertEqual(os.listdir(os.path.dirname(self.entry)), [os.path.basename(self.entry)])

    def test_shows_a_difference_outside_the_exec_line(self):
        self.customise('X-GNOME-Autostart-Delay=5')
        self.assertIn('-X-GNOME-Autostart-Delay=5', self.install(code=1))

    def test_uninstall(self):
        self.install()
        self.assertIn('Removed', self.install('--uninstall'))
        self.assertFalse(os.path.exists(self.entry))
        self.assertNotIn('Removed', self.install('--uninstall'))

    def test_uninstall_comes_last(self):
        self.install()
        self.install('--uninstall', '--help')
        self.install('--uninstall', '--bogus', code=2)
        self.assertTrue(os.path.exists(self.entry))

    def test_link_to_a_missing_file_is_not_followed(self):
        os.makedirs(os.path.dirname(self.entry))
        target = os.path.join(self.dir, 'dotfiles')
        os.symlink(target, self.entry)
        self.install(code=1)
        self.install('--force')
        self.assertFalse(os.path.exists(target))
        self.assertFalse(os.path.islink(self.entry))

    def test_uninstall_shows_what_was_in_the_entry(self):
        self.customise('X-GNOME-Autostart-Delay=5')
        self.assertIn('X-GNOME-Autostart-Delay=5', self.install('--uninstall'))
        self.assertFalse(os.path.exists(self.entry))

    def test_help_changes_nothing(self):
        self.assertIn('--uninstall', self.install('--help'))
        self.assertFalse(os.path.exists(self.entry))


if __name__ == '__main__':
    unittest.main()
