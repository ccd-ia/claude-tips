#!/usr/bin/env bash
# .claude/hooks/permission-request.sh
# PermissionRequest hook — auto-allow read-only + known-safe patterns,
# log every request, defer everything else to the user.
#
# Input:  JSON on stdin {tool_name, tool_input, hook_event_name, ...}
# Output: On auto-allow, emits:
#   {"hookSpecificOutput":{"hookEventName":"PermissionRequest",
#                          "decision":{"behavior":"allow"}}}
# Otherwise: exits 0 with no output (Claude Code prompts the user).
#
# Matches the current Claude Code permission contract (disler reference
# uses the same `hookSpecificOutput.decision.behavior` shape), NOT the
# legacy `{"allow": true}` shape.
#
# Whitelist extends disler's reference with commands the claude-tips skills
# run: emacs --batch, pdftoppm, pdfinfo, convert, just, uv sync/run,
# playwright-cli.
#
# Patterns match the START of the command, so a command that chains, pipes,
# redirects or substitutes (`ls; rm x`, `echo x > f`, `cat $(…)`) is never
# auto-allowed: it falls through to the normal permission prompt.

set -u

INPUT="$(cat || true)"
# Log outside the project so it never shows up in `git status`.
LOG_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/claude-hooks"
mkdir -p "$LOG_DIR" 2>/dev/null || true
LOG_FILE="$LOG_DIR/permission_request.jsonl"

# --- Log every request, one JSON object per line ---------------------------
if command -v jq >/dev/null 2>&1 && [[ -n "$INPUT" ]]; then
    TS=$(date +%Y-%m-%dT%H:%M:%S%z)
    printf '%s' "$INPUT" | jq -c --arg ts "$TS" '. + {timestamp:$ts}' >> "$LOG_FILE" 2>/dev/null || true
fi

# --- Extract fields --------------------------------------------------------
TOOL_NAME=""
COMMAND=""
EVENT=""
if command -v jq >/dev/null 2>&1 && [[ -n "$INPUT" ]]; then
    TOOL_NAME=$(printf '%s' "$INPUT" | jq -r '.tool_name // ""' 2>/dev/null)
    EVENT=$(    printf '%s' "$INPUT" | jq -r '.hook_event_name // ""' 2>/dev/null)
    COMMAND=$(  printf '%s' "$INPUT" | jq -r '.tool_input.command // ""' 2>/dev/null)
fi

# Verify this is a PermissionRequest event; if not, exit silently
if [[ -n "$EVENT" && "$EVENT" != "PermissionRequest" ]]; then
    exit 0
fi

# --- Helpers ---------------------------------------------------------------
allow() {
    # Emit the allow-decision JSON and exit
    if command -v jq >/dev/null 2>&1; then
        jq -cn '{hookSpecificOutput:{hookEventName:"PermissionRequest",decision:{behavior:"allow"}}}'
    else
        printf '{"hookSpecificOutput":{"hookEventName":"PermissionRequest","decision":{"behavior":"allow"}}}\n'
    fi
    exit 0
}

# Unconditional auto-allow for read-only tools
case "$TOOL_NAME" in
    Read|Glob|Grep)
        allow
        ;;
esac

# --- Bash pattern whitelist -----------------------------------------------
if [[ "$TOOL_NAME" == "Bash" && -n "$COMMAND" ]]; then
    # Strip leading whitespace
    CMD="${COMMAND#"${COMMAND%%[![:space:]]*}"}"

    # A prefix match says nothing about what follows a separator: `ls; rm -rf x`
    # starts with `ls`. Leave any compound command to the user.
    case "$CMD" in
        *';'*|*'&'*|*'|'*|*'`'*|*'$('*|*'>'*|*'<'*|*$'\n'*)
            exit 0
            ;;
    esac

    # Disler reference patterns (system info / read-only)
    SAFE_PATTERNS=(
        '^ls( |$)'         '^pwd( |$)'       '^echo( |$)'    '^cat( |$)'
        '^head( |$)'       '^tail( |$)'      '^wc( |$)'      '^which( |$)'
        '^whereis( |$)'    '^type( |$)'      '^file( |$)'    '^stat( |$)'
        '^date( |$)'       '^uname( |$)'     '^hostname( |$)' '^whoami( |$)'
        '^id( |$)'         '^df( |$)'        '^du( |$)'      '^free( |$)'
        '^uptime( |$)'     '^ps( |$)'        '^top( |$)'     '^htop( |$)'
        '^env( |$)'        '^printenv( |$)'

        # Git read-only
        '^git +(status|log|diff|show|branch|tag|describe|rev-parse|ls-files|ls-tree|shortlog|blame)( |$)'
        '^git +remote +-v( |$)'

        # Package manager read-only
        '^pip +(list|show|freeze)( |$)'
        '^npm +(list|ls|outdated|view)( |$)'
        '^uv +(pip +list|tree|--version)( |$)'
        '^cargo +(tree|metadata|--version)( |$)'

        # Version queries
        '^python3? +--version( |$)'
        '^node +--version( |$)'
        '^npm +--version( |$)'
        '^emacs +--version( |$)'
        '^just +--version( |$)'

        # Test runners / linters (standard)
        '^pytest( |$)'
        '^python3? +-m +pytest( |$)'
        '^npm +test( |$)'
        '^cargo +test( |$)'
        '^make +test( |$)'
        '^ruff( |$)'
        '^flake8( |$)'
        '^pylint( |$)'
        '^mypy( |$)'
        '^pyright( |$)'
        '^eslint( |$)'
        '^shellcheck( |$)'
        '^black( |$)'
        '^isort( |$)'

        # --- Commands the claude-tips skills run ---

        # org-export, org-fix — emacs batch mode
        '^emacs +--batch( |$)'

        # pdf-review — PDF rendering and inspection
        '^pdftoppm( |$)'
        '^pdfinfo( |$)'
        '^convert( |$)'        # ImageMagick fallback in pdf-review

        # Task runner — project recipes
        '^just( |$)'

        # Python env management (uv-first workflow)
        '^uv +(sync|run|lock|venv|init|pip|tree|export)( |$)'

        # ui-review — headless browser automation
        '^playwright-cli( |$)'
        '^playwright( |$)'

        # Document tooling used by several skills
        '^pandoc( |$)'
        '^dot( |$)'
        '^gnuplot( |$)'
        '^plantuml( |$)'
        '^quarto( |$)'

        # File housekeeping
        '^mkdir( |$)'
        '^touch( |$)'
        '^cp( |$)'
        '^mv( |$)'          # no rm — rm stays user-decision
    )

    for pat in "${SAFE_PATTERNS[@]}"; do
        if [[ "$CMD" =~ $pat ]]; then
            allow
        fi
    done
fi

# Default: no decision, let the user decide
exit 0
