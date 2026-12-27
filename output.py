"""Keeps the indicator running when the terminal it was started from is closed. No GTK in here."""

import os
import sys


class Output:
    """Shows text right away. Once that fails, the rest is thrown away instead of raising an error."""

    def __init__(self, stream):
        self.stream = stream

    def write(self, text):
        try:
            self.stream.write(text)
            self.stream.flush()
        except OSError:
            # for the commands that are started from here too
            null = os.open(os.devnull, os.O_WRONLY)
            os.dup2(null, self.stream.fileno())
            os.close(null)
        return len(text)

    def flush(self):
        """Nothing to do, write has done it."""

    def __getattr__(self, name):
        return getattr(self.stream, name)


def survive_closed_terminal():
    sys.stdout, sys.stderr = Output(sys.stdout), Output(sys.stderr)
