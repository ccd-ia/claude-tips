#!/usr/bin/env bash
# .claude/hooks/claim-check.sh
# Stop-event hook: verification-before-completion gate.
#
# Scans the assistant's last message for completion-claim phrases
# ("all tests pass", "fixed", "done", "listo", "funciona", ...).
# If a claim is present AND no verification command (pytest, ruff, ty,
# mypy, just test, npm test, cargo test, ...) ran since the most recent
# user message, emits `exit 2` to send Claude back to actually run the
# command that would prove the claim.
#
# Unattended mode (CLAUDE_UNATTENDED=1): warn on stderr but exit 0.
# Dry-run mode    (CLAIM_CHECK_DRY_RUN=1): warn on stderr but exit 0,
#                 regardless of attended/unattended state. Intended
#                 for the first few sessions after deployment so false
#                 positives can be observed without blocking real work.
#
# Wiring lives in dotfiles/.claude/settings.json under hooks.Stop.
#
# Rationale: adapted from obra/superpowers' verification-before-completion
# skill (MIT © 2025 Jesse Vincent). A hook enforces the rule mechanically
# instead of relying on prose that Claude can rationalise around.

set -u

INPUT="$(cat || true)"
UNATTENDED="${CLAUDE_UNATTENDED:-0}"
DRY_RUN="${CLAIM_CHECK_DRY_RUN:-0}"
PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$PWD}"
TIMESTAMP=$(date +%Y-%m-%dT%H:%M:%S%z)

# Trace log lives outside the project so it never shows up in `git status`.
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/claude-hooks"
TRACE_FILE="$STATE_DIR/trace.log"
log() {
    mkdir -p "$STATE_DIR" 2>/dev/null || true
    echo "[$TIMESTAMP] $(basename "$PROJECT_DIR"): CLAIM_CHECK: $1" >> "$TRACE_FILE" 2>/dev/null || true
}

# --- jq is required to parse the transcript. No jq → skip silently. -----
if ! command -v jq >/dev/null 2>&1; then
    log "skipped: jq not installed"
    exit 0
fi

# --- Circuit breaker ----------------------------------------------------
# stop_hook_active=true means Claude Code is already continuing because a Stop
# hook blocked the previous stop. This hook exits 2 as well, so without this
# guard it carries the same unbounded-loop exposure end-of-turn.sh just hit.
# One block per turn; the model gets the feedback once and the turn can end.
if [[ "$(printf '%s' "$INPUT" | jq -r '.stop_hook_active // false' 2>/dev/null)" == "true" ]]; then
    log "skipped: stop_hook_active (already blocked once this turn)"
    exit 0
fi

# --- Locate the transcript ----------------------------------------------
TRANSCRIPT_PATH=$(printf '%s' "$INPUT" | jq -r '.transcript_path // empty' 2>/dev/null || true)
if [[ -z "$TRANSCRIPT_PATH" || ! -r "$TRANSCRIPT_PATH" ]]; then
    log "skipped: no readable transcript_path in Stop payload"
    exit 0
fi

# --- Extract "what happened since the last user message" ---------------
# Transcript is JSONL. Find the index of the most recent user message,
# then slice from there to the end. `type == "user"` marks user turns;
# `type == "assistant"` marks assistant turns.
LAST_USER_LINE=$(grep -n '"type":"user"' "$TRANSCRIPT_PATH" 2>/dev/null | tail -1 | cut -d: -f1)
if [[ -z "$LAST_USER_LINE" ]]; then
    log "skipped: no user message in transcript"
    exit 0
fi

# Slice the transcript from (LAST_USER_LINE+1) to end.
RECENT=$(tail -n +$((LAST_USER_LINE + 1)) "$TRANSCRIPT_PATH" 2>/dev/null || true)
if [[ -z "$RECENT" ]]; then
    log "skipped: empty tail after last user message"
    exit 0
fi

# --- Collect the assistant's final text block ---------------------------
# The Stop event fires after the last assistant turn. Concatenate all
# assistant text content since the last user message — this handles
# multi-message turns (tool call → text → tool call → text).
LAST_ASSISTANT_TEXT=$(printf '%s\n' "$RECENT" \
    | jq -rs '
        map(select(.type == "assistant"))
        | map(.message.content // [] | map(select(.type == "text") | .text) | join(" "))
        | join(" ")
      ' 2>/dev/null || true)

if [[ -z "$LAST_ASSISTANT_TEXT" ]]; then
    log "skipped: no assistant text since last user message"
    exit 0
fi

# --- Check for a completion claim --------------------------------------
# The claim must be ANCHORED to a technical subject (tests/build/lint/the
# bug/an error). Bare prose words — "green", "done", "complete", "resolved",
# "passed", "fixed", "works" — are NOT claims on their own: they appear
# constantly in ordinary writing ("Phase 1 complete", "resolved the symlink",
# "CI was green last week", "fixed-width layout") and previously tripped this
# gate on every doc/config/planning turn. Anchoring kills those false
# positives while keeping real completion claims. Case-insensitive (grep -iE).
CLAIM_PATTERN='\b(all (tests|checks|linters?) (pass(ing|ed|es)?|are green)|tests? (pass(ing|ed|es)?|are green)|(bug|regression|issue|error|failure|crash|test|build|lint) (is |are |now )?(fixed|resolved|passing|green|gone)|(fixed|resolved) the (bug|regression|issue|error|failure|crash|test|typo|lint)|no (more )?(errors|failures|test failures|lint errors|type errors|warnings)|ready to (commit|merge|ship|deploy)|shipped|(prueba|pruebas) (pasan|pasaron|corregidas|arregladas)|(el )?(error|bug) (corregido|resuelto|arreglado)|sin errores|ya funciona|funciona (ahora|correctamente|bien))\b'

if ! printf '%s' "$LAST_ASSISTANT_TEXT" | grep -iqE "$CLAIM_PATTERN"; then
    log "no completion claim detected"
    exit 0
fi

CLAIM_SAMPLE=$(printf '%s' "$LAST_ASSISTANT_TEXT" \
    | grep -ioE "$CLAIM_PATTERN" \
    | head -3 \
    | tr '\n' ',' \
    | sed 's/,$//')

# --- Gate: did this turn actually edit CODE? ---------------------------
# The verify-before-done contract only applies to code changes that have a
# mechanical verification path (a test/lint/build to run). Turns that only
# touched docs/config/prose (.md, .org, .html, .toml, .json, .csv, .txt)
# have nothing to "run" — a claim there is not something this gate can or
# should police. Look at Edit/Write/MultiEdit/NotebookEdit targets since the
# last user message; if none is a source-code file, skip.
CODE_EDIT=$(printf '%s\n' "$RECENT" \
    | jq -rs '
        map(select(.type == "assistant"))
        | map(.message.content // []
              | map(select(.type == "tool_use"
                     and (.name == "Edit" or .name == "Write"
                          or .name == "MultiEdit" or .name == "NotebookEdit"))
                    | (.input.file_path // .input.notebook_path // ""))
              | join("\n"))
        | join("\n")
      ' 2>/dev/null \
    | grep -iE '\.(py|pyi|sql|el|sh|bash|zsh|js|jsx|ts|tsx|mjs|cjs|rs|go|rb|java|kt|kts|c|h|cpp|cc|hpp|hh|scm|lisp|clj|cljs|ex|exs|php|swift|scala|pl|lua|jl|dbt)$' \
    || true)

if [[ -z "$CODE_EDIT" ]]; then
    log "claim ok: no source-code file edited this turn (doc/config/prose turn)"
    exit 0
fi

# --- Check whether a verification command ran since the last user msg --
# Look at Bash tool invocations in the sliced transcript.
VERIF_PATTERN='(pytest|ruff\s+check|ruff\s+format|\bty\b|\bmypy\b|uv run (pytest|ruff|ty|mypy|pylint|black|isort)|just\s+(test|lint|check|typecheck|format)|make\s+(test|check|lint)|npm\s+(test|run\s+(test|lint|typecheck))|yarn\s+test|cargo\s+(test|check|clippy|fmt)|go\s+test|dbt\s+(test|build|run)|py_compile|python3?\s+-m\s+unittest|pre-commit\s+run)'

VERIF_RAN=$(printf '%s\n' "$RECENT" \
    | jq -rs '
        map(select(.type == "assistant"))
        | map(.message.content // [] | map(select(.type == "tool_use" and .name == "Bash") | .input.command // "") | join("\n"))
        | join("\n")
      ' 2>/dev/null \
    | grep -iE "$VERIF_PATTERN" \
    || true)

if [[ -n "$VERIF_RAN" ]]; then
    log "claim ok: verification command(s) ran since last user msg"
    exit 0
fi

# --- Claim without verification. Warn or block. -----------------------
MESSAGE="Completion-claim guard: you wrote '${CLAIM_SAMPLE}' in this turn, but no verification command (pytest, ruff, ty, just test, etc.) has run since the last user message. Before ending the turn, run the test/build/lint command that would prove this claim — or explicitly state what can't be mechanically verified and why."

log "CLAIM WITHOUT VERIFICATION: '$CLAIM_SAMPLE'"

if [[ "$DRY_RUN" = "1" || "$UNATTENDED" = "1" ]]; then
    echo "⚠ claim-check (non-blocking): $MESSAGE" >&2
    exit 0
fi

echo "$MESSAGE" >&2
exit 2
