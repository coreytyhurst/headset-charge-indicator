"""Runs the user's command for switching between audio devices. No GTK in here."""

import os
import signal
import subprocess

# seconds; a stuck command must not block the indicator for long
TIMEOUT = 10


def run_switch_command(command, argument, show_output=False):
    """Return the exit code, or None if the command could not run or did not finish.

    What the command prints is shown if show_output is set, or if it fails to switch.
    """
    # the exit code is the answer to -1, so only the other calls can fail with one
    if show_output or argument == -1:
        return run(command, argument, None if show_output else subprocess.DEVNULL)
    # a file in memory and not a pipe, because a program that the command leaves running would keep a pipe open
    with open(os.memfd_create('switch-output'), 'w+b') as output:
        code = run(command, argument, output)
        if code != 0:
            output.seek(0)
            print(output.read().decode(errors='replace'), end='')
        return code


def run(command, argument, stdout):
    try:
        # its own process group, so that whatever a script has started can be stopped with it
        process = subprocess.Popen([command, str(argument)], start_new_session=True, stdout=stdout)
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
