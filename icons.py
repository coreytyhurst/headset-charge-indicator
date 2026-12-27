"""Draws the battery level into an icon. No GTK in here, so it can be tested without a desktop.

Some panels (e.g. COSMIC) show only the indicator icon and ignore its label. With --battery-icon the
charge is drawn into the icon as seven-segment digits. Digits are drawn as strokes, not SVG text, so
no font is needed to render them.
"""

import os

# segment endpoints in a cell 1 wide and 2 high
SEGMENTS = {
    'a': ((0, 0), (1, 0)),
    'b': ((1, 0), (1, 1)),
    'c': ((1, 1), (1, 2)),
    'd': ((0, 2), (1, 2)),
    'e': ((0, 1), (0, 2)),
    'f': ((0, 0), (0, 1)),
    'g': ((0, 1), (1, 1)),
}
DIGIT_SEGMENTS = {
    '0': 'abcdef', '1': 'bc', '2': 'abdeg', '3': 'abcdg', '4': 'bcfg',
    '5': 'acdfg', '6': 'acdefg', '7': 'abc', '8': 'abcdefg', '9': 'abcdfg',
}
# KDE Plasma replaces the contents of this style with the colours of its theme. COSMIC recolours the whole icon.
# Other panels show it as it is, in a light grey.
SVG_START = ('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">'
             '<style type="text/css" id="current-color-scheme">.ColorScheme-Text{color:#bebebe}</style>')
# lightning bolt for "charging"
BOLT_PATH = 'M13.5 3L6 13.5h5L9.5 21L18 10h-5.5z'


def battery_icon_svg(digits):
    count = len(digits)
    # (digit width, gap between digits, stroke width) on a 24x24 canvas
    width, gap, stroke = {1: (7, 0, 2.6), 2: (6.5, 3, 2.4)}.get(count, (5, 2.5, 2))
    height = 14
    top = (24 - height) / 2
    left = (24 - (count * width + (count - 1) * gap)) / 2

    path = []
    for i, digit in enumerate(digits):
        x = left + i * (width + gap)
        for segment in DIGIT_SEGMENTS[digit]:
            (ax, ay), (bx, by) = SEGMENTS[segment]
            path.append(f'M{x + ax * width:g} {top + ay * height / 2:g}'
                        f'L{x + bx * width:g} {top + by * height / 2:g}')

    return (SVG_START +
            f'<path d="{" ".join(path)}" class="ColorScheme-Text" fill="none" stroke="currentColor"'
            f' stroke-width="{stroke}"'
            ' stroke-linecap="round" stroke-linejoin="round"/></svg>')


def bolt_svg():
    return (SVG_START +
            f'<path d="{BOLT_PATH}" class="ColorScheme-Text" fill="currentColor"/></svg>')


def icon_dir():
    # both are private to the user, unlike the shared temporary directory
    base = (os.environ.get('XDG_RUNTIME_DIR') or os.environ.get('XDG_CACHE_HOME')
            or os.path.expanduser('~/.cache'))
    return os.path.join(base, 'headset-charge-indicator')


def read_file(path):
    try:
        with open(path, 'rb') as f:
            return f.read()
    except FileNotFoundError:
        return None


def battery_icon(charge_text):
    """Return the path of an icon for a text like "42%" or "Chg", or None if there is no level to show."""
    digits = charge_text.rstrip('%')
    if digits.isdigit():
        name, svg = digits, battery_icon_svg(digits)
    elif charge_text == 'Chg':
        name, svg = 'charging', bolt_svg()
    else:
        return None

    # a new file name per value, so the panel does not reuse a cached image
    path = os.path.join(icon_dir(), f'battery-{name}.svg')
    try:
        if read_file(path) != svg.encode():
            os.makedirs(icon_dir(), exist_ok=True)
            # under another name first, so the panel never sees a file that is only partly written
            new_path = f'{path}.{os.getpid()}'
            with open(new_path, 'w', encoding='utf-8') as f:
                f.write(svg)
            os.replace(new_path, path)
    except OSError as e:
        print(f'Could not write {path}: {e}')
        return None
    return path
