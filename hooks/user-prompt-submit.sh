#!/usr/bin/env bash
# .claude/hooks/user-prompt-submit.sh
# UserPromptSubmit hook:
#   1. Blocks a prompt that contains a credential (API keys, tokens, private
#      keys, JWTs) or a destructive shell instruction. Exit 2 stops the prompt
#      before it reaches the model; the message names the pattern class only,
#      never the matched value.
#   2. Runs context-budget.py, which warns when the session is large or the
#      prompt cache has expired.
#   3. Adds the current local time to Claude's context.
#
# Nothing is logged: the prompt text never touches disk.

set -u

INPUT="$(cat || true)"

PROMPT=""
if command -v jq >/dev/null 2>&1 && [[ -n "$INPUT" ]]; then
    PROMPT=$(printf '%s' "$INPUT" | jq -r '.prompt // ""' 2>/dev/null)
fi

block() {
    local pattern_class="$1"
    # No apostrophes in this default: bash 3.2 (macOS) reads one inside
    # "${2:-...}" as an opening quote and the whole script fails to parse.
    local hint="${2:-Keep secrets in the .envrc of the project (direnv) and refer to them by variable name.}"
    echo "BLOCKED: prompt contains ${pattern_class}" >&2
    echo "Hint: ${hint}" >&2
    exit 2
}

if [[ -n "$PROMPT" ]]; then
    # grep -P where available (handles \b etc.), else portable ERE.
    GREP_PCRE=0
    if echo "" | grep -Pq '' 2>/dev/null; then
        GREP_PCRE=1
    fi

    gmatch() {
        # $1 = regex, $2 = flags (e.g. -i); matches against $PROMPT
        local re="$1" flags="${2:-}"
        if (( GREP_PCRE )); then
            printf '%s' "$PROMPT" | grep -Pq $flags -- "$re"
        else
            printf '%s' "$PROMPT" | grep -Eq $flags -- "$re"
        fi
    }

    # --- Cloud credentials ---
    gmatch 'AKIA[0-9A-Z]{16}'                                              && block "an AWS Access Key ID (AKIA…)"
    gmatch 'aws_secret_access_key[[:space:]]*[=:][[:space:]]*[A-Za-z0-9/+=]{40}' '-i' \
        && block "an AWS Secret Access Key assignment"
    gmatch 'AIza[0-9A-Za-z_\-]{35}'                                        && block "a Google API key (AIza…)"

    # --- GitHub tokens ---
    gmatch 'ghp_[A-Za-z0-9]{36}'         && block "a GitHub Personal Access Token (ghp_…)"
    gmatch 'github_pat_[A-Za-z0-9_]{82}' && block "a GitHub fine-grained PAT (github_pat_…)"
    gmatch 'gho_[A-Za-z0-9]{36}'         && block "a GitHub OAuth token (gho_…)"
    gmatch 'ghu_[A-Za-z0-9]{36}'         && block "a GitHub user-to-server token (ghu_…)"
    gmatch 'ghs_[A-Za-z0-9]{36}'         && block "a GitHub server-to-server token (ghs_…)"
    gmatch 'ghr_[A-Za-z0-9]{36}'         && block "a GitHub refresh token (ghr_…)"

    # --- Slack ---
    gmatch 'xox[baprs]-[A-Za-z0-9-]{10,}' && block "a Slack token (xox…-…)"
    gmatch 'https://hooks\.slack\.com/services/T[A-Z0-9]+/B[A-Z0-9]+/[A-Za-z0-9]+' \
        && block "a Slack incoming-webhook URL"

    # --- LLM provider keys ---
    gmatch 'sk-ant-[A-Za-z0-9_\-]{20,}' && block "an Anthropic API key (sk-ant-…)"
    gmatch 'sk-proj-[A-Za-z0-9_\-]{20,}' && block "an OpenAI project API key (sk-proj-…)"
    gmatch 'sk-[A-Za-z0-9]{32,}'         && block "an OpenAI-style secret key (sk-…)"

    # --- Payments ---
    gmatch 'sk_live_[A-Za-z0-9]{24,}' && block "a Stripe live secret key (sk_live_…)"

    # --- Private key blocks ---
    gmatch '-----BEGIN (RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----' \
        && block "an inline PRIVATE KEY block"

    # --- JWT (three base64url segments, starts with eyJ) ---
    gmatch 'eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+' \
        && block "what looks like a JSON Web Token (eyJ….….…)"

    # --- Destructive instructions ---
    gmatch 'rm[[:space:]]+-rf[[:space:]]+/([[:space:]]|$)' \
        && block "a dangerous 'rm -rf /' instruction" "If you really need this, run it yourself outside Claude."
    gmatch 'rm[[:space:]]+-rf[[:space:]]+~([[:space:]]|/|$)' \
        && block "a dangerous 'rm -rf ~' instruction" "If you really need this, run it yourself outside Claude."
    gmatch ':\(\)\{[[:space:]]*:\|:&[[:space:]]*\};:' \
        && block "a shell fork bomb" "Do not ask Claude to execute this."
    gmatch 'dd[[:space:]]+if=/dev/(zero|random)[[:space:]]+of=/dev/sd' \
        && block "a 'dd' to a raw block device" "Do not ask Claude to execute this."

    # --- Generic credential assignment ---
    # Only the quoted form with a value of 20+ characters: password/token/secret
    # words are common in code discussions, so anything looser blocks too often.
    gmatch '(password|passwd|token|secret|api_key)[[:space:]]*[=:][[:space:]]*['\''\"][^'\''\"[:space:]]{20,}['\''\"]' '-i' \
        && block "a long credential-style assignment" "Move the value into .envrc and reference it by name."
fi

# --- Context budget: context-size thresholds and an expired prompt cache ---
# Prints its warnings to stdout, which becomes context for Claude.
printf '%s' "$INPUT" | "$(dirname "$0")/context-budget.py"

# --- Current local time, as context ------------------------------------------
echo "Current time: $(date '+%Y-%m-%d %H:%M %Z')"

exit 0
