#!/bin/bash
# .claude/hooks/notification.sh
# Notification hook: desktop alert when Claude Code needs you (a permission
# prompt, a question). macOS uses osascript, Linux uses notify-send; anything
# else is a silent no-op.
#
# The idle reminder "Claude is waiting for your input" fires after every quiet
# minute and is skipped: alerting on it trains people to ignore the alert.
# Set CLAUDE_NOTIFY=0 to turn alerts off without editing settings.json.

set -u

INPUT="$(cat || true)"
[ "${CLAUDE_NOTIFY:-1}" = "0" ] && exit 0
command -v jq >/dev/null 2>&1 || exit 0

MESSAGE=$(printf '%s' "$INPUT" | jq -r '.message // "Claude needs your attention"' 2>/dev/null)
[ "$MESSAGE" = "Claude is waiting for your input" ] && exit 0

PROJECT=$(basename "${CLAUDE_PROJECT_DIR:-$PWD}")
TITLE="Claude Code — $PROJECT"

case "$(uname -s)" in
    Darwin)
        # Pass the text as arguments, never spliced into the AppleScript source,
        # so quotes in a message cannot break or inject into the script.
        osascript - "$TITLE" "$MESSAGE" >/dev/null 2>&1 <<'APPLESCRIPT' &
on run argv
    display notification (item 2 of argv) with title (item 1 of argv)
end run
APPLESCRIPT
        ;;
    Linux)
        if command -v notify-send >/dev/null 2>&1; then
            notify-send -u normal -t 5000 "$TITLE" "$MESSAGE" >/dev/null 2>&1 &
        fi
        ;;
esac

exit 0
