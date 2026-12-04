#!/bin/bash
# .claude/hooks/session-start.sh
# SessionStart hook: plants the session marker that end-of-turn.sh needs, and
# prints a short project status. Stdout is added to Claude's context.

set -e

# Read the hook payload. `[ -t 0 ]` guards against blocking on `cat` when the
# script is run by hand from a terminal instead of by Claude Code.
INPUT=""
[ -t 0 ] || INPUT="$(cat || true)"

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-.}"

# Drop a session marker so Stop hooks can scope quality checks to files this
# session actually wrote, rather than to everything that differs from HEAD.
# `[ file -nt marker ]` is the portable way to ask "touched since then" without
# parsing timestamps across BSD/GNU date. See end-of-turn.sh for the consumer.
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/claude-hooks"
if command -v jq &>/dev/null && [ -n "$INPUT" ]; then
    SESSION_ID=$(printf '%s' "$INPUT" | jq -r '.session_id // empty' 2>/dev/null || true)
    if [ -n "$SESSION_ID" ]; then
        mkdir -p "$STATE_DIR" 2>/dev/null || true
        : > "$STATE_DIR/$SESSION_ID.start" 2>/dev/null || true
    fi
fi

echo "=== Project Status ==="

if git -C "$PROJECT_DIR" rev-parse --is-inside-work-tree &>/dev/null; then
    echo "Branch: $(git -C "$PROJECT_DIR" rev-parse --abbrev-ref HEAD 2>/dev/null || echo 'unknown')"
    echo "Last commit: $(git -C "$PROJECT_DIR" log --oneline -1 2>/dev/null || echo 'none')"
    UNCOMMITTED=$(git -C "$PROJECT_DIR" status --porcelain 2>/dev/null)
    if [ -n "$UNCOMMITTED" ]; then
        echo "Status: dirty ($(echo "$UNCOMMITTED" | wc -l | tr -d ' ') uncommitted files)"
    else
        echo "Status: clean"
    fi
fi

# Open GitHub issues, when gh is installed and logged in.
if command -v gh &>/dev/null && command -v jq &>/dev/null && gh auth status &>/dev/null; then
    ISSUES=$(cd "$PROJECT_DIR" && gh issue list --limit 5 --state open --json number,title 2>/dev/null || true)
    if [ -n "$ISSUES" ] && [ "$ISSUES" != "[]" ]; then
        echo "Open issues:"
        echo "$ISSUES" | jq -r '.[] | "  #\(.number) \(.title)"' 2>/dev/null || true
    fi
fi

# Open tasks, for projects that keep a TODO.org.
if [ -f "$PROJECT_DIR/TODO.org" ]; then
    TODO_COUNT=$(grep -c '^\*\+ \(TODO\|NEXT\)' "$PROJECT_DIR/TODO.org" 2>/dev/null || true)
    if [ "${TODO_COUNT:-0}" -gt 0 ]; then
        echo "Open tasks: $TODO_COUNT"
    fi
fi

echo "==="

exit 0
