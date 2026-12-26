"""Runs the user's command for switching between audio devices. No GTK in here."""

import os
import signal
import subprocess

# seconds; a stuck command must not block the indicator for long
TIMEOUT = 10


def run_switch_command(command, argument, show_output=False):
    """Return the exit code, or None if the command could not run or did not finish."""
    try:
        # its own process group, so that whatever a script has started can be stopped with it
        process = subprocess.Popen([command, str(argument)], start_new_session=True,
                                   stdout=None if show_output else subprocess.DEVNULL)
    except OSError as e:
        print(f'Switch command failed: {e}')
        return None
    try:
        return process.wait(TIMEOUT)
    except subprocess.TimeoutExpired as e:
        print(f'Switch command failed: {e}')
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        return None
