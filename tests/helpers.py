"""Shared helpers: a fake headsetcontrol binary that prints prepared output."""

import copy
import json
import os
import shlex
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

with open(os.path.join(HERE, 'fixtures', 'nova5_online.json'), encoding='utf-8') as f:
    NOVA5 = json.load(f)


def nova5(**changes):
    """The captured Nova 5 output, with fields of its device entry replaced.

    A value of None removes the field.
    """
    data = copy.deepcopy(NOVA5)
    device = data['devices'][0]
    for key, value in changes.items():
        if value is None:
            device.pop(key, None)
        else:
            device[key] = value
    return data


class FakeBinaryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.args_file = os.path.join(self.dir, 'args')

    def fake_binary(self, output, exit_code=0, sleep=0):
        """Create the fake binary. output is text, or data to print as JSON."""
        if not isinstance(output, str):
            output = json.dumps(output)
        out_file = os.path.join(self.dir, 'output')
        with open(out_file, 'w', encoding='utf-8') as f:
            f.write(output)
        path = os.path.join(self.dir, 'headsetcontrol')
        with open(path, 'w', encoding='utf-8') as f:
            f.write('#!/bin/sh\n'
                    f'echo "$@" >> {shlex.quote(self.args_file)}\n'
                    + (f'exec sleep {sleep}\n' if sleep else '')
                    + f'cat {shlex.quote(out_file)}\n'
                    f'exit {exit_code}\n')
        os.chmod(path, 0o755)
        return path

    def calls(self):
        """The arguments of every call to the fake binary."""
        if not os.path.exists(self.args_file):
            return []
        with open(self.args_file, encoding='utf-8') as f:
            return f.read().splitlines()
