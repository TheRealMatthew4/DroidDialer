#!/bin/sh
# Runs the tests on two private message buses, with an empty home folder, so nothing on this computer is touched.
cd "$(dirname "$0")/.." || exit 1
export PYTHONDONTWRITEBYTECODE=1 PYTHONWARNINGS=ignore::ResourceWarning
HOME=$(mktemp -d) && export HOME                  # programs started by the bus must not see the real one
unset XDG_DATA_HOME XDG_CONFIG_HOME XDG_CACHE_HOME
exec dbus-run-session -- sh -c 'export DBUS_SYSTEM_BUS_ADDRESS="$DBUS_SESSION_BUS_ADDRESS"; exec python3 tests/test_service.py "$@"' - "$@"
