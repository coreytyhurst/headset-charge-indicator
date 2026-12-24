"""Talks to the HeadsetControl binary. No GTK in here, so it can be tested without a desktop."""

import json
import subprocess
from dataclasses import dataclass

# seconds; HeadsetControl itself gives up on a silent headset after 5
TIMEOUT = 15


@dataclass(frozen=True)
class Status:
    """What HeadsetControl reports. The defaults mean "no headset found"."""
    device_id: str = None
    capabilities: frozenset = frozenset()
    battery_status: str = None
    battery_level: int = None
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
        # the dongle answers for a headset that is off; only the battery gives it away
        return (self.battery_status in ('BATTERY_AVAILABLE', 'BATTERY_CHARGING')
                or 'CAP_BATTERY_STATUS' not in self.capabilities)

    @property
    def charge_text(self):
        if self.charging:
            # some headsets report a misleading level while charging
            return 'Chg'
        if self.battery_status == 'BATTERY_UNAVAILABLE':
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
            battery_level=battery.get('level'),
            chatmix=device.get('chatmix'),
            sidetone=(device.get('sidetone') or {}).get('level'),
            presets=tuple(device.get('equalizer_presets') or ()),
            active_preset=device.get('equalizer_preset'),
        )
    except (AttributeError, IndexError, KeyError, TypeError):
        return Status()
