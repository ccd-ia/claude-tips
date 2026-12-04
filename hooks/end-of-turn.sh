#!/bin/bash
# .claude/hooks/end-of-turn.sh
# Quality gate that runs after Claude finishes responding
# Exit 2 sends feedback to Claude so it can fix issues

set -e

# Read the hook payload. `[ -t 0 ]` guards against blocking on `cat` when the
# script is run by hand from a terminal instead of by Claude Code.
INPUT=""
[ -t 0 ] || INPUT="$(cat || true)"

UNATTENDED="${CLAUDE_UNATTENDED:-0}"
PROJECT_DIR="${CLAUDE_PROJECT_DIR:-.}"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/claude-hooks"
TIMESTAMP=$(date +%Y-%m-%dT%H:%M:%S%z)

# Trace log lives outside the project so it never shows up in `git status`.
LOG_FILE="$STATE_DIR/trace.log"
log() {
    mkdir -p "$STATE_DIR" 2>/dev/null || true
    echo "[$TIMESTAMP] $(basename "$PROJECT_DIR"): $1" >> "$LOG_FILE" 2>/dev/null || true
}

HAVE_JQ=0
command -v jq &>/dev/null && HAVE_JQ=1

payload() {
    [ "$HAVE_JQ" = "1" ] && [ -n "$INPUT" ] || return 0
    printf '%s' "$INPUT" | jq -r "$1 // empty" 2>/dev/null || true
}

# --- Circuit breaker ----------------------------------------------------
# Claude Code sets stop_hook_active=true when it is already continuing because
# THIS hook blocked the previous stop. Blocking a second time is how you get an
# unbounded loop: the hook re-fires every few seconds, re-injecting the same
# lint dump, and nothing the model does can end the turn. One block per turn is
# the contract — if the feedback didn't land the first time, that is a
# conversation for the user, not a retry.
# (hutchi/containers, 2026-08-29: 24 files, 38 pre-existing errors, 6+ re-fires.)
if [ "$(payload '.stop_hook_active')" = "true" ]; then
    log "END_OF_TURN: skipped (stop_hook_active — already blocked once this turn)"
    exit 0
fi

# --- Scope: files THIS SESSION wrote ------------------------------------
# `git diff HEAD` alone means "everything differing from HEAD", which is not the
# same question. They coincide in a normal editing session and diverge the
# moment anything moves HEAD — git reset --mixed, a branch checkout, a rebase,
# or a fresh `git init` + fetch + reset. In hutchi that turned 0 edited files
# into 24 lint targets the session had never opened.
#
# The session marker (written by session-start.sh) plus `-nt` answers the real
# question, and covers both write channels: the Edit/Write tools AND files
# written through Bash heredocs or sed, which a transcript scan would miss.
if ! git rev-parse --is-inside-work-tree &>/dev/null; then
    log "END_OF_TURN: not a git work tree"
    exit 0
fi

# git --name-only emits repo-root-relative paths; run from the root so the
# `-f` / `-nt` tests below resolve regardless of the hook's cwd.
REPO_ROOT=$(git rev-parse --show-toplevel 2>/dev/null || true)
[ -n "$REPO_ROOT" ] && cd "$REPO_ROOT"

SESSION_ID="$(payload '.session_id')"
MARKER="$STATE_DIR/$SESSION_ID.start"

if [ -z "$SESSION_ID" ] || [ ! -f "$MARKER" ]; then
    # No marker: cannot distinguish this session's work from pre-existing
    # divergence. Fail OPEN — a quality gate that cannot scope itself must not
    # block work. Plant the marker so the gate self-heals from the next turn on.
    if [ -n "$SESSION_ID" ]; then
        mkdir -p "$STATE_DIR" 2>/dev/null || true
        : > "$MARKER" 2>/dev/null || true
    fi
    log "END_OF_TURN: skipped (no session marker — cannot scope to this session)"
    exit 0
fi

# Changed-vs-HEAD plus untracked (a brand-new .py is exactly what needs linting),
# intersected with "modified since this session started".
MODIFIED_PY=""
for f in $( { git diff --name-only HEAD 2>/dev/null || true
              git diff --cached --name-only 2>/dev/null || true
              git ls-files --others --exclude-standard 2>/dev/null || true
            } | grep '\.py$' | sort -u ); do
    if [ -f "$f" ] && [ "$f" -nt "$MARKER" ]; then
        MODIFIED_PY="$MODIFIED_PY $f"
    fi
done

# Skip if this session wrote no Python
if [ -z "$(echo $MODIFIED_PY | xargs)" ]; then
    log "END_OF_TURN: no Python changes from this session"
    exit 0
fi

log "END_OF_TURN: checking Python files"

# --- Dump cap -----------------------------------------------------------
# Every byte a Stop hook writes to stderr enters the conversation once and is
# then re-billed on every later request in that session. Unbounded dumps are
# therefore not "verbose", they are a compounding cost, and they were the
# actual token sink in meio on 2026-09-01 — not the re-fires the circuit
# breaker was built for (the breaker worked: 4 blocks, 4 clean skips).
#
# basedpyright expands each overload candidate inline, so one bad pandas or
# pyplot call site is ~10 lines / ~760 bytes (measured), and a genuine
# 87-error block is ~66KB. `--level error` alone does not bound that.
#
# Cap per file and say what was withheld: the first N lines are enough to act
# on, and the model can run the checker itself for the tail.
MAX_DUMP_LINES="${CLAUDE_HOOK_MAX_DUMP_LINES:-40}"
clamp() {
    local text="$1" n
    n=$(printf '%s\n' "$text" | wc -l | tr -d ' ')
    if [ "$n" -le "$MAX_DUMP_LINES" ]; then
        printf '%s' "$text"
    else
        printf '%s\n... [%s more lines withheld — rerun the checker on this file for the full list]' \
            "$(printf '%s\n' "$text" | head -n "$MAX_DUMP_LINES")" "$((n - MAX_DUMP_LINES))"
    fi
}

# Track errors
ERRORS=""

# 1. Syntax check (fast, always do this)
for f in $MODIFIED_PY; do
    if [ -f "$f" ]; then
        if ! python3 -m py_compile "$f" 2>&1; then
            ERRORS="${ERRORS}Syntax error in $f\n"
        fi
    fi
done

# 2. Type checking.
#
# This block used to call `pyright`, which is not installed here, so
# `command -v` failed and type checking silently never ran.
#
# `basedpyright` is preferred because it is the server eglot and the
# basedpyright-lsp plugin already use: a Stop hook that disagrees with the
# diagnostics shown inline in the editor is worse than no hook.  `ty` is the
# fallback for machines without it (and is ~8x faster, if that ever matters
# more than agreeing with the editor).
#
# `--level error` is load-bearing, not cosmetic.  basedpyright's default
# "recommended" mode sets failOnWarnings, so a file with 0 errors and 1
# warning (e.g. reportUnusedCallResult on a bare `f()`) still exits 1 — the
# gate blocked the turn, dumped the warning, and the model burned a turn
# "fixing" style advisories.  (meio, 2026-09-01: ~50% of a 1M-token session.)
# With the flag, warnings are neither reported nor counted, so the exit status
# means errors and only errors — no grepping stdout for "error:".  `ty` needs
# no equivalent: it fails on errors only unless --error-on-warning is passed.
#
# cwd is the repo root (see the scoping section above), so pyproject.toml is
# looked up there rather than under CLAUDE_PROJECT_DIR, which can differ.
TYPECHECK=""
if command -v basedpyright &>/dev/null; then
    TYPECHECK="basedpyright --level error"
elif command -v ty &>/dev/null; then
    TYPECHECK="ty check"
fi

if [ -n "$TYPECHECK" ] && [ -f "pyproject.toml" ]; then
    for f in $MODIFIED_PY; do
        if [ -f "$f" ]; then
            if ! TYPE_OUT=$($TYPECHECK "$f" 2>&1); then
                ERRORS="${ERRORS}Type errors in $f:\n$(clamp "$TYPE_OUT")\n"
            fi
        fi
    done
fi

# 3. Ruff check (if available) - fast linting
#
# Report only; never `--fix`. A hook that rewrites source is only safe while its
# file list is exactly "what this turn wrote" — and the list has already been
# wrong once. Auto-fixing there would have silently rewritten 24 files of
# upstream code that no one in the session had read.
#
# Single invocation: the previous version ran ruff, then re-ran it into
# `RUFF_OUT=$(... || true)` and read `RUFF_EXIT=$?`, which is the status of the
# assignment (always 0, because `|| true` swallowed ruff's). The gate survived
# only on the `grep "^Found N error"` fallback beside it.
if command -v ruff &>/dev/null; then
    for f in $MODIFIED_PY; do
        if [ -f "$f" ]; then
            if ! RUFF_OUT=$(ruff check "$f" 2>&1); then
                ERRORS="${ERRORS}Lint errors in $f:\n$(clamp "$RUFF_OUT")\n"
            fi
        fi
    done
fi

# Report errors to Claude (exit 2 = feedback to Claude)
if [ -n "$ERRORS" ]; then
    if [ "$UNATTENDED" = "1" ]; then
        log "END_OF_TURN: errors found (unattended mode, non-blocking)"
        echo "Quality check warnings (unattended mode):" >&2
        echo -e "$ERRORS" >&2
        exit 0
    fi
    log "END_OF_TURN: errors found"
    echo "Quality check failed:" >&2
    echo -e "$ERRORS" >&2
    exit 2
fi

log "END_OF_TURN: all checks passed"
echo "✓ Python quality checks passed" >&2
exit 0
