"""Talks to the HeadsetControl binary. No GTK in here, so it can be tested without a desktop."""

import json
import os
import subprocess
from dataclasses import dataclass

# seconds; HeadsetControl waits up to 5 for each value it reads from a silent headset
TIMEOUT = 30


@dataclass(frozen=True)
class Status:
    """What HeadsetControl reports. The defaults mean "no headset found"."""
    device_id: str = None
    capabilities: frozenset = frozenset()
    battery_status: str = None
    battery_level: int = None
    battery_error: str = None
    chatmix: int = None
    sidetone: int = None
    presets: tuple = ()
    active_preset: int = None

    @property
    def charging(self):
        return self.battery_status == 'BATTERY_CHARGING'

    @property
    def online(self):
        if self.device_id is None:
            return False
        # The dongle answers for a headset that is off; only the battery gives it away. Any other
        # failure to read the battery is reported the same way, so look at the error too.
        return self.battery_status != 'BATTERY_UNAVAILABLE' or (
            self.battery_error is not None and 'offline' not in self.battery_error)

    @property
    def charge_text(self):
        if self.charging:
            # some headsets report a misleading level while charging
            return 'Chg'
        if self.battery_status == 'BATTERY_UNAVAILABLE' and not self.online:
            return 'Off'
        if self.battery_status == 'BATTERY_AVAILABLE' and self.battery_level is not None:
            return f'{self.battery_level}%'
        return 'N/A'


def run_json(binary, *arguments):
    """Run HeadsetControl and return its JSON output, or None if there is none."""
    try:
        result = subprocess.run([binary, *arguments, '-o', 'json'], stdout=subprocess.PIPE,
                                timeout=TIMEOUT, check=False)
        # the exit code is ignored: it can be an error while the output is still useful
        data = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        print(e)
        return None
    return data if isinstance(data, dict) else None


def valid_level(level):
    """HeadsetControl 3.1 does not limit the level of every headset. Below 0 it can't be right at all."""
    return min(level, 100) if isinstance(level, int) and level >= 0 else None


def preset_names(device):
    # some headsets have only a number of presets, without names
    return tuple(device.get('equalizer_presets')
                 or (f'preset {number + 1}' for number in range(device.get('equalizer_presets_count') or 0)))


def read_status(binary):
    """Read everything about the first headset in one call. Never raises for bad output."""
    data = run_json(binary)
    try:
        device = data['devices'][0]
        battery = device.get('battery') or {}
        return Status(
            device_id=':'.join(device[key].lower().removeprefix('0x') for key in ('id_vendor', 'id_product')),
            capabilities=frozenset(device.get('capabilities') or ()),
            battery_status=battery.get('status'),
            battery_level=valid_level(battery.get('level')),
            battery_error=(device.get('errors') or {}).get('battery'),
            chatmix=device.get('chatmix'),
            sidetone=(device.get('sidetone') or {}).get('level'),
            presets=preset_names(device),
            active_preset=device.get('equalizer_preset'),
        )
    except (AttributeError, IndexError, KeyError, TypeError):
        return Status()


# HeadsetControl does not report how many sidetone steps a headset has. These are the values its
# drivers report for each step, so the mark always matches the choice.
NOVA5_SIDETONE = (0, 16, 27, 38, 49, 60, 71, 82, 93, 104, 128)
SIDETONE_CHOICES = {
    device: tuple(('off' if step == 0 else str(step), value) for step, value in enumerate(values))
    for device, values in {
        '1038:2232': NOVA5_SIDETONE,        # Arctis Nova 5
        '1038:2253': NOVA5_SIDETONE,        # Arctis Nova 5X
        '1038:227e': (0, 43, 85, 128),      # Arctis Nova 7 Gen 2
    }.items()
}
DEFAULT_SIDETONE_CHOICES = (('off', 0), ('low', 32), ('medium', 64), ('high', 96), ('max', 128))


@dataclass(frozen=True)
class Setting:
    """A value the headset lets us change, and the choices to offer for it."""
    name: str
    label: str
    capability: str
    option: str
    fixed_choices: tuple = ()

    def choices(self, status):
        return self.fixed_choices

    def current(self, status, saved):
        """The value to mark in the menu. Most settings can't be read, so that is the last one set here."""
        return saved


class SidetoneSetting(Setting):
    def choices(self, status):
        return SIDETONE_CHOICES.get(status.device_id, DEFAULT_SIDETONE_CHOICES)

    def current(self, status, saved):
        level = status.sidetone
        if level is None:
            return saved
        if level == 0:
            return 0
        return min((value for _, value in self.choices(status) if value), key=lambda value: abs(value - level))


class PresetSetting(Setting):
    def choices(self, status):
        return tuple((name.capitalize(), index) for index, name in enumerate(status.presets))

    def current(self, status, saved):
        return saved if status.active_preset is None else status.active_preset


OFF_ON = (('off', 0), ('on', 1))

SETTINGS = (
    SidetoneSetting('sidetone', 'Sidetone', 'CAP_SIDETONE', '-s'),
    Setting('microphone_volume', 'Microphone volume', 'CAP_MICROPHONE_VOLUME', '--microphone-volume',
            tuple((str(step), step * 16) for step in range(1, 9))),
    Setting('mute_led_brightness', 'Mute LED brightness', 'CAP_MICROPHONE_MUTE_LED_BRIGHTNESS',
            '--microphone-mute-led-brightness', (('off', 0), ('low', 1), ('medium', 2), ('high', 3))),
    Setting('volume_limiter', 'Volume limiter', 'CAP_VOLUME_LIMITER', '--volume-limiter', OFF_ON),
    PresetSetting('equalizer_preset', 'Equalizer preset', 'CAP_EQUALIZER_PRESET', '-p'),
    Setting('led', 'LED', 'CAP_LIGHTS', '-l', OFF_ON),
    Setting('inactive_time', 'Inactive time', 'CAP_INACTIVE_TIME', '-i',
            (('off', 0), ('5 min', 5), ('15 min', 15), ('30 min', 30), ('60 min', 60), ('90 min', 90))),
)


def apply_setting(binary, device_id, setting, value):
    """Change a setting. Returns whether HeadsetControl reports that it worked."""
    # versions before 4.2 don't find the device without the 0x
    device = ':'.join('0x' + number for number in device_id.split(':'))
    data = run_json(binary, '-d', device, setting.option, str(value))
    try:
        actions = data['actions']
        return bool(actions) and all(action['status'] == 'success' for action in actions)
    except (KeyError, TypeError):
        return False


class SavedSettings:
    """The values picked in the menu, per headset, kept across restarts."""

    def __init__(self, path=None):
        if path is None:
            state = os.environ.get('XDG_STATE_HOME') or os.path.expanduser('~/.local/state')
            path = os.path.join(state, 'headset-charge-indicator', 'settings.json')
        self.path = path
        self.devices = {}
        try:
            with open(path, encoding='utf-8') as f:
                data = json.load(f)
            self.devices = {device: {name: value for name, value in values.items() if isinstance(value, int)}
                            for device, values in data.items()}
        except FileNotFoundError:
            pass
        except (OSError, ValueError, AttributeError) as e:
            print(f'Ignoring {path}: {e}')

    def get(self, device_id):
        return dict(self.devices.get(device_id, {}))

    def set(self, device_id, name, value):
        self.devices.setdefault(device_id, {})[name] = value
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            # write a new file and swap it in, so a crash can't leave half a file
            with open(self.path + '.new', 'w', encoding='utf-8') as f:
                json.dump(self.devices, f, indent=2)
            os.replace(self.path + '.new', self.path)
        except OSError as e:
            print(f'Could not save {self.path}: {e}')


class LowBatteryAlert:
    """Decides when to warn: once per discharge, not on every refresh below the threshold."""
    REARM_MARGIN = 5

    def __init__(self, threshold):
        self.threshold = threshold
        self.armed = threshold > 0

    def rearm(self):
        """Warn again at the next check, for when the notification could not be shown."""
        self.armed = True

    def check(self, status):
        if self.threshold <= 0:
            return False
        if status.charging:
            self.armed = True
        elif status.battery_status == 'BATTERY_AVAILABLE' and status.battery_level is not None:
            if self.armed and status.battery_level <= self.threshold:
                self.armed = False
                return True
            if status.battery_level >= self.threshold + self.REARM_MARGIN:
                self.armed = True
        return False
