#!/bin/bash
#
# Creates or removes the autostart entry for the indicator

set -euo pipefail

SCRIPT_DIR="$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")"
INDICATOR_APP_PATH="${SCRIPT_DIR}/headset-charge-indicator.py"
ENTRY=~/.config/autostart/headset-charge-indicator.desktop

usage() {
    cat <<EOF
Usage: ./install.sh [--force] [indicator options]
       ./install.sh --uninstall

Starts the indicator at login. Indicator options are added to the autostart entry, for example:

    ./install.sh --battery-icon --low-battery 10

  --force      replace an existing entry even if it is different
  --uninstall  remove the autostart entry
  -h, --help   show this help
EOF
}

# Put one argument in quotes, for the Exec line of a desktop entry
quote() {
    local s=$1
    s=${s//\\/\\\\}
    s=${s//\"/\\\"}
    s=${s//\`/\\\`}
    s=${s//\$/\\\$}
    s=${s//%/%%}
    # backslashes are special in every value of a desktop entry, so escape them once more
    s=${s//\\/\\\\}
    printf '"%s"' "$s"
}

fail() {
    echo "$1" >&2
    echo "Nothing was changed. See ./install.sh --help" >&2
    exit 2
}

flags=
add_flag() {
    local argument
    for argument in "$@"; do
        if [[ $argument =~ ^[A-Za-z0-9_./:=-]+$ ]]; then
            flags+=" $argument"
        else
            flags+=" $(quote "$argument")"
        fi
    done
}

# A mistake in the entry would only show at the next login, as a missing icon. So check the options here.
force=
while (($#)); do
    option=$1
    shift
    case "$option" in
        --low-battery=*|--switch-command=*|--headsetcontrol-binary=*)
            # split --option=value
            set -- "${option#*=}" "$@"
            option=${option%%=*}
            ;;
        --low-battery|--switch-command|--headsetcontrol-binary)
            (($#)) || fail "$option needs a value"
            ;;
    esac

    case "$option" in
        -h|--help)
            usage
            exit
            ;;
        --uninstall)
            rm -f "$ENTRY"
            echo "Removed $ENTRY"
            exit
            ;;
        --force)
            force=1
            ;;
        --battery-icon|--verbose)
            add_flag "$option"
            ;;
        --low-battery)
            [[ $1 =~ ^[0-9]+$ ]] || fail "$option needs a number, not: $1"
            add_flag "$option" "$1"
            shift
            ;;
        --switch-command|--headsetcontrol-binary)
            command=$1
            shift
            [[ -n $(type -P -- "$command") ]] || fail "$option: there is no command $command"
            # the current directory is a different one at login
            [[ $command != */* ]] || command=$(realpath -s -- "$command")
            add_flag "$option" "$command"
            ;;
        *)
            fail "Unknown option: $option"
            ;;
    esac
done

content="[Desktop Entry]
Name=Wireless headset app-indicator
Type=Application
Exec=python3 $(quote "$INDICATOR_APP_PATH")${flags}
X-GNOME-Autostart-enabled=true"

if [[ -e $ENTRY && -z $force && $(<"$ENTRY") != "$content" ]]; then
    {
        echo "There is already a different entry in $ENTRY:"
        echo
        grep '^Exec=' "$ENTRY" || true
        echo
        echo "It was not changed. The new one would be:"
        echo
        grep '^Exec=' <<<"$content"
        echo
        echo "Add the options you want to keep, and --force to replace the entry."
    } >&2
    exit 1
fi

echo "Creating $ENTRY"
mkdir -p "$(dirname "$ENTRY")"
printf '%s\n' "$content" >"$ENTRY"
