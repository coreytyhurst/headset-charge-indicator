"""Runs the user's command for switching between audio devices. No GTK in here."""

import subprocess

# seconds; a stuck command must not block the indicator for long
TIMEOUT = 10


def run_switch_command(command, argument, show_output=False):
    """Return the exit code, or None if the command could not run or did not finish."""
    try:
        return subprocess.run([command, str(argument)], timeout=TIMEOUT, check=False,
                              stdout=None if show_output else subprocess.DEVNULL).returncode
    except (OSError, subprocess.SubprocessError) as e:
        print(f'Switch command failed: {e}')
        return None
