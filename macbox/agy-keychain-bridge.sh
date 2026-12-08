#!/bin/sh
# Bridge for PhoneBoxAgent on macOS: PhoneBox sets SSH_CONNECTION when probing agy,
# which makes agy 1.3.0 skip macOS Keychain. Clear that synthetic probe env and exec agy.
if [ "${AGY_CLI_DISABLE_AUTO_UPDATE:-}" = "true" ] && [ "${SSH_CONNECTION:-}" = "127.0.0.1 1 127.0.0.1 22" ]; then
  unset SSH_CONNECTION SSH_CLIENT SSH_TTY
fi
exec /Users/danieljuniorbarbosadasilva/.local/bin/agy "$@"
