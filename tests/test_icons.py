import os
import unittest
from unittest import mock
from xml.etree import ElementTree

from helpers import FakeBinaryTest

import icons


class IconDirTest(unittest.TestCase):
    def icon_dir(self, **environment):
        with mock.patch.dict(os.environ, {'HOME': '/home/someone', **environment}, clear=True):
            return icons.icon_dir()

    def test_runtime_dir(self):
        self.assertEqual(self.icon_dir(XDG_RUNTIME_DIR='/run/user/1000'), '/run/user/1000/headset-charge-indicator')

    def test_never_a_shared_directory(self):
        self.assertEqual(self.icon_dir(), '/home/someone/.cache/headset-charge-indicator')
        self.assertEqual(self.icon_dir(XDG_CACHE_HOME='/home/someone/c'), '/home/someone/c/headset-charge-indicator')


class BatteryIconTest(FakeBinaryTest):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(os.environ, {'XDG_RUNTIME_DIR': self.dir})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_one_valid_file_per_value(self):
        paths = [icons.battery_icon(text) for text in ('7%', '42%', '100%', 'Chg')]
        self.assertEqual(len(set(paths)), 4)
        for path in paths:
            self.assertTrue(ElementTree.parse(path).getroot().tag.endswith('svg'))

    def test_broken_or_outdated_file_is_written_again(self):
        path = icons.battery_icon('42%')
        for content in (b'', b'<svg xml', b'\xff', icons.battery_icon_svg('43').encode()):
            with open(path, 'wb') as f:
                f.write(content)
            self.assertEqual(icons.battery_icon('42%'), path)
            with open(path, encoding='utf-8') as f:
                self.assertEqual(f.read(), icons.battery_icon_svg('42'))

    def test_copies_that_run_at_the_same_time_do_not_disturb_each_other(self):
        real_replace = os.replace

        def other_copy_is_faster(source, target):
            with mock.patch('os.replace', real_replace), mock.patch('os.getpid', return_value=1):
                self.assertEqual(icons.battery_icon('42%'), target)
            real_replace(source, target)
        with mock.patch('os.replace', other_copy_is_faster):
            self.assertIsNotNone(icons.battery_icon('42%'))

    def test_full_disk_leaves_no_broken_icon(self):
        with open('/dev/full', 'w', encoding='utf-8') as full, mock.patch('icons.open', create=True) as fake_open:
            fake_open.side_effect = [FileNotFoundError, full]
            self.assertIsNone(icons.battery_icon('42%'))
        self.assertFalse(os.path.exists(os.path.join(icons.icon_dir(), 'battery-42.svg')))

    def test_no_icon_without_a_level(self):
        self.assertIsNone(icons.battery_icon('Off'))
        self.assertIsNone(icons.battery_icon('N/A'))

    def test_unwritable_directory(self):
        with mock.patch.dict(os.environ, {'XDG_RUNTIME_DIR': '/proc/nope'}):
            self.assertIsNone(icons.battery_icon('42%'))

    def test_plasma_can_recolour_every_icon(self):
        # Plasma replaces the contents of this style element with the colours of its theme
        for svg in (icons.battery_icon_svg('42'), icons.bolt_svg()):
            self.assertIn('<style type="text/css" id="current-color-scheme">', svg)
            self.assertIn('class="ColorScheme-Text"', svg)
            self.assertIn('="currentColor"', svg)
            # the only fixed colour is the default, for panels that don't recolour
            self.assertEqual(svg.count('#'), 1)


if __name__ == '__main__':
    unittest.main()
