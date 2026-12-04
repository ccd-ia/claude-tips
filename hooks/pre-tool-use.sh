#!/bin/bash
# .claude/hooks/pre-tool-use.sh
# Security blocking hook — runs before every tool call
# Exit 2 = block tool + show error to Claude
set -e

INPUT=$(cat)

TOOL_NAME=$(echo "$INPUT" | jq -r '.tool_name // empty' 2>/dev/null)
TOOL_INPUT=$(echo "$INPUT" | jq -r '.tool_input // empty' 2>/dev/null)

# --- Helper: extract file path from tool input ---
get_file_path() {
    echo "$TOOL_INPUT" | jq -r '.file_path // empty' 2>/dev/null
}

# --- Helper: extract bash command ---
get_command() {
    echo "$TOOL_INPUT" | jq -r '.command // empty' 2>/dev/null
}

# --- Helper: strip heredoc bodies from a command ---
#
# A heredoc body is DATA fed to a process on stdin, never a shell word: not a
# command name, not a path argument. Guards that ask "does this command RUN x"
# or "does this command reference path x" must therefore not see it, or every
# script that merely MENTIONS a guarded name is blocked.
#
# Used by LAYER 0 (.env / .secrets paths) and LAYER 0b (`pass`). Deliberately
# NOT applied to the other layers: LAYER 2's dangerous-command checks should
# still read heredoc contents, because a heredoc can carry a destructive
# payload to a shell.

strip_heredocs() {
    awk '
        BEGIN { indoc = 0; tag = "" }
        indoc == 0 {
            if (match($0, /<<-?[[:space:]]*["\047]?[A-Za-z_][A-Za-z0-9_]*["\047]?/)) {
                tag = substr($0, RSTART, RLENGTH)
                sub(/^<<-?[[:space:]]*/, "", tag)
                gsub(/["\047]/, "", tag)
                indoc = 1
            }
            print
            next
        }
        {
            line = $0
            gsub(/^[[:space:]]+|[[:space:]]+$/, "", line)
            if (line == tag) { indoc = 0 }
            next
        }
    '
}

# ============================================================
# LAYER 1: Zero-access paths (block Read/Edit/Write/Bash)
# ============================================================

ZERO_ACCESS_DIRS=(
    "$HOME/.ssh"
    "$HOME/.aws"
    "$HOME/.azure"
    "$HOME/.gnupg"
    "$HOME/.docker"
    "$HOME/.kube"
    "$HOME/.password-store"
)

ZERO_ACCESS_FILES=(
    "$HOME/.netrc"
    "$HOME/.npmrc"
    "$HOME/.pypirc"
    "$HOME/.git-credentials"
)

ZERO_ACCESS_PATTERNS=(
    '\.tfstate$'
    '\.tfstate\.backup$'
    '\.pem$'
    '\.key$'
    '\.p12$'
    '\.pfx$'
    'serviceAccount.*\.json$'
    'firebase-adminsdk.*\.json$'
    'kubeconfig$'
)

if [ "$TOOL_NAME" = "Read" ] || [ "$TOOL_NAME" = "Edit" ] || [ "$TOOL_NAME" = "Write" ] || [ "$TOOL_NAME" = "MultiEdit" ]; then
    FILE_PATH=$(get_file_path)
    if [ -n "$FILE_PATH" ]; then
        # Check zero-access directories
        for dir in "${ZERO_ACCESS_DIRS[@]}"; do
            if [[ "$FILE_PATH" == "$dir"* ]]; then
                echo "BLOCKED: Access to $dir is prohibited" >&2
                exit 2
            fi
        done
        # Check zero-access files
        for zfile in "${ZERO_ACCESS_FILES[@]}"; do
            if [ "$FILE_PATH" = "$zfile" ]; then
                echo "BLOCKED: Access to $zfile is prohibited" >&2
                exit 2
            fi
        done
        # Check zero-access patterns
        for pattern in "${ZERO_ACCESS_PATTERNS[@]}"; do
            if echo "$FILE_PATH" | grep -qE "$pattern"; then
                echo "BLOCKED: Access to files matching $pattern is prohibited" >&2
                exit 2
            fi
        done
    fi
fi

# Check Bash commands that reference zero-access paths
if [ "$TOOL_NAME" = "Bash" ]; then
    COMMAND=$(get_command)
    for dir in "${ZERO_ACCESS_DIRS[@]}"; do
        if echo "$COMMAND" | grep -qF "$dir"; then
            echo "BLOCKED: Bash command references prohibited path $dir" >&2
            exit 2
        fi
    done
    for pattern in "${ZERO_ACCESS_PATTERNS[@]}"; do
        if echo "$COMMAND" | grep -qE "$pattern"; then
            echo "BLOCKED: Bash command references prohibited file pattern" >&2
            exit 2
        fi
    done
fi

# ============================================================
# LAYER 2: Dangerous Bash commands
# ============================================================

if [ "$TOOL_NAME" = "Bash" ]; then
    COMMAND=$(get_command)
    CMD_LOWER=$(echo "$COMMAND" | tr '[:upper:]' '[:lower:]')

    # Block rm -rf / rm -fr with dangerous paths
    if echo "$CMD_LOWER" | grep -qE '\brm\s+.*-[a-z]*r[a-z]*f|\brm\s+.*-[a-z]*f[a-z]*r|\brm\s+--recursive\s+--force|\brm\s+--force\s+--recursive'; then
        if echo "$CMD_LOWER" | grep -qE '(\s/\s|\s/\*|\s~/|\s\$HOME|\s\.\.|/\.\.)'; then
            echo "BLOCKED: Dangerous rm command targeting sensitive path" >&2
            exit 2
        fi
    fi

    # SQL destructive commands (without WHERE clause for DELETE)
    if echo "$CMD_LOWER" | grep -qE '\bdelete\s+from\s+\S+\s*;'; then
        echo "BLOCKED: DELETE FROM without WHERE clause" >&2
        exit 2
    fi
    if echo "$CMD_LOWER" | grep -qE '\btruncate\s+table\b'; then
        echo "BLOCKED: TRUNCATE TABLE is prohibited" >&2
        exit 2
    fi
    if echo "$CMD_LOWER" | grep -qE '\bdrop\s+table\b'; then
        echo "BLOCKED: DROP TABLE is prohibited" >&2
        exit 2
    fi
    if echo "$CMD_LOWER" | grep -qE '\bdrop\s+database\b'; then
        echo "BLOCKED: DROP DATABASE is prohibited" >&2
        exit 2
    fi
    if echo "$CMD_LOWER" | grep -qE '\bdrop\s+schema\b'; then
        echo "BLOCKED: DROP SCHEMA is prohibited (use selective DROP TABLE on a branch if needed)" >&2
        exit 2
    fi

    # Neo4j / Cypher destructive commands — mass deletes via MATCH.
    # Matches "match (n) delete ..." and "match (n) detach delete ...".
    if echo "$CMD_LOWER" | grep -qE '\bmatch\s*\([^)]*\)\s+(detach\s+)?delete\b'; then
        echo "BLOCKED: Cypher MATCH ... DELETE is prohibited (mass-delete risk)" >&2
        exit 2
    fi

    # Cloud destructive commands
    if echo "$CMD_LOWER" | grep -qE '\baws\s+s3\s+rm\s+.*--recursive'; then
        echo "BLOCKED: Recursive S3 deletion is prohibited" >&2
        exit 2
    fi
    if echo "$CMD_LOWER" | grep -qE '\baws\s+s3\s+rm\s+s3://'; then
        echo "BLOCKED: aws s3 rm is prohibited (use --dryrun first or restore from versioning)" >&2
        exit 2
    fi
    if echo "$CMD_LOWER" | grep -qE '\baws\s+s3\s+rb\b'; then
        echo "BLOCKED: aws s3 rb (remove bucket) is prohibited" >&2
        exit 2
    fi
    if echo "$CMD_LOWER" | grep -qE '\baws\s+s3api\s+(delete-bucket|delete-object|delete-objects|put-bucket-lifecycle)\b'; then
        echo "BLOCKED: S3 API delete-* / put-bucket-lifecycle is prohibited" >&2
        exit 2
    fi
    if echo "$CMD_LOWER" | grep -qE '\bgcloud\s+projects\s+delete\b'; then
        echo "BLOCKED: GCloud project deletion is prohibited" >&2
        exit 2
    fi
    if echo "$CMD_LOWER" | grep -qE '\bfirebase\s+projects:delete\b'; then
        echo "BLOCKED: Firebase project deletion is prohibited" >&2
        exit 2
    fi

    # System destructive commands
    if echo "$CMD_LOWER" | grep -qE '\bchmod\s+777\b'; then
        echo "BLOCKED: chmod 777 is prohibited" >&2
        exit 2
    fi
    if echo "$CMD_LOWER" | grep -qE '\bmkfs\b'; then
        echo "BLOCKED: mkfs is prohibited" >&2
        exit 2
    fi
    if echo "$CMD_LOWER" | grep -qE '\bdd\s+.*of=/dev/'; then
        echo "BLOCKED: dd to device is prohibited" >&2
        exit 2
    fi
    if echo "$CMD_LOWER" | grep -qE '\bkill\s+-9\s+-1\b'; then
        echo "BLOCKED: kill -9 -1 (kill all) is prohibited" >&2
        exit 2
    fi

    # Git destructive commands
    if echo "$CMD_LOWER" | grep -qE '\bgit\s+stash\s+clear\b'; then
        echo "BLOCKED: git stash clear is prohibited" >&2
        exit 2
    fi
    if echo "$CMD_LOWER" | grep -qE '\bgit\s+reflog\s+expire\b'; then
        echo "BLOCKED: git reflog expire is prohibited" >&2
        exit 2
    fi
    if echo "$CMD_LOWER" | grep -qE '\bgit\s+filter-branch\b'; then
        echo "BLOCKED: git filter-branch is prohibited" >&2
        exit 2
    fi

    # Database CLI destructive commands
    if echo "$CMD_LOWER" | grep -qE '\bredis-cli\s+flushall\b'; then
        echo "BLOCKED: redis-cli FLUSHALL is prohibited" >&2
        exit 2
    fi
    if echo "$CMD_LOWER" | grep -qE '\bdropdb\b'; then
        echo "BLOCKED: dropdb is prohibited" >&2
        exit 2
    fi
    if echo "$CMD_LOWER" | grep -qE '\bdropdatabase\b'; then
        echo "BLOCKED: dropDatabase is prohibited" >&2
        exit 2
    fi
    if echo "$CMD_LOWER" | grep -qE '\bneo4j-admin\s+database\s+(delete|drop)\b'; then
        echo "BLOCKED: neo4j-admin database delete/drop is prohibited" >&2
        exit 2
    fi

    # SQLite database file deletion — blocks rm on *.db / *.sqlite / *.sqlite3.
    # Tune or remove this block if it fires on legitimate backup cleanup.
    if echo "$CMD_LOWER" | grep -qE '\brm\s+[^|;&]*\.(db|sqlite|sqlite3)\b'; then
        echo "BLOCKED: rm of SQLite database file is prohibited (rename or move instead)" >&2
        exit 2
    fi
fi

# ============================================================
# LAYER 3: Read-only paths (block Edit/Write only)
# ============================================================

READ_ONLY_FILES=(
    'package-lock.json'
    'yarn.lock'
    'poetry.lock'
    'Cargo.lock'
    'go.sum'
    'uv.lock'
    'flake.lock'
)

READ_ONLY_DIRS=(
    'dist/'
    'build/'
    'node_modules/'
    '__pycache__/'
    '.venv/'
)

if [ "$TOOL_NAME" = "Edit" ] || [ "$TOOL_NAME" = "Write" ] || [ "$TOOL_NAME" = "MultiEdit" ]; then
    FILE_PATH=$(get_file_path)
    if [ -n "$FILE_PATH" ]; then
        BASENAME=$(basename "$FILE_PATH")
        # Check read-only files
        for rofile in "${READ_ONLY_FILES[@]}"; do
            if [ "$BASENAME" = "$rofile" ]; then
                echo "BLOCKED: $rofile is read-only (lock file / generated artifact)" >&2
                exit 2
            fi
        done
        # Check read-only directories. Carve-out (user-authorized 2026-07-06):
        # anything under .claude/skills/ is hand-authored skill source, never a
        # build artifact — e.g. the former /build skill lived at
        # .claude/skills/build/ and Phase-7 edits to it were false-positive
        # blocked. dist/, node_modules/, etc. stay protected everywhere else.
        for rodir in "${READ_ONLY_DIRS[@]}"; do
            if echo "$FILE_PATH" | grep -qF "/$rodir" \
               && ! echo "$FILE_PATH" | grep -qF "/.claude/skills/"; then
                echo "BLOCKED: Writing to $rodir is prohibited (build artifact / vendor)" >&2
                exit 2
            fi
        done
    fi
fi

# ============================================================
# LAYER 4: No-delete paths (block rm only)
# ============================================================

NO_DELETE_PATTERNS=(
    '\.git/'
    '\.gitignore$'
    '\.gitattributes$'
    '\.github/'
    '\.gitlab-ci\.yml$'
    'Dockerfile$'
    'docker-compose\.yml$'
    'docker-compose\.yaml$'
    'compose\.yml$'
    'compose\.yaml$'
    'README\.md$'
    'LICENSE$'
    'CHANGELOG\.md$'
)

if [ "$TOOL_NAME" = "Bash" ]; then
    COMMAND=$(get_command)
    if echo "$COMMAND" | grep -qE '\brm\b'; then
        for pattern in "${NO_DELETE_PATTERNS[@]}"; do
            if echo "$COMMAND" | grep -qE "$pattern"; then
                echo "BLOCKED: Deleting files matching $pattern is prohibited" >&2
                exit 2
            fi
        done
    fi
fi

# ============================================================
# LAYER 0: Block .env and .secrets file access
# ============================================================
#
# Rules:
#
#  1. Any file whose basename matches .env or .env.<anything> is blocked,
#     unless the filename ends in a "safe suffix" (.sample, .example,
#     .template, .dist, .tmpl) — those are documentation stubs safe to
#     commit and read.
#
#  2. Any file whose basename matches .secrets or .secrets.<anything>
#     is blocked with the same safe-suffix exception.
#
#  3. Any file inside a .secrets/ directory is blocked UNCONDITIONALLY.
#     The directory is treated as zero-access; no safe-suffix override.
#     This is stricter than rule 2 — once a directory is named .secrets
#     the whole thing is presumed secret regardless of the filename.
#
#  4. These rules apply to both file tools (Read/Edit/Write/MultiEdit)
#     and to Bash commands that reference such paths AS ARGUMENTS.
#
#     "As arguments" is enforced, not just described: heredoc bodies are
#     stripped before tokenizing (see `strip_heredocs`). A heredoc body is
#     stdin data, not a shell word, so a script that merely NAMES one of
#     these files -- documentation, a comment, a list of filenames to warn
#     about -- is no longer blocked. This fired as a false positive on
#     2026-09-03 against a script whose only offence was listing the
#     protected filenames in a string it was writing into a config file.
#
#     RESIDUAL GAP, accepted knowingly: a heredoc body that READS one of
#     these files is now invisible to this layer --
#       python3 <<'PY'
#       print(open('.env').read())
#       PY
#     is not caught here, while the inline form `python3 -c "..."` still is
#     (its quotes are token separators, so the path surfaces as a token).
#     The same trade-off was already accepted for the `pass` guard in
#     679550c. What still covers the gap: the Read/Edit/Write branch above,
#     the Read(**/.env) deny rules in settings.json, and auto mode's
#     Credential Materialization / Sensitive-Source Provenance rules. Closing
#     it here would mean parsing script bodies per language -- more surface
#     and more false positives than the gap is worth.
#
# Why: real secrets live in these files (or in pass/direnv). Tightening
# this beyond the original check catches broader Bash coverage (source,
# head, tail, less, grep, vim, cp, redirects, etc. — not just `cat`) and
# extends the same protection to .secrets files and a .secrets/ dir,
# which is a common convention for team-level credential bundles. Reach
# for pass/direnv at runtime instead of reading these files directly.

is_secret_path() {
    local p="$1"
    [ -z "$p" ] && return 1
    # Rule 3: anything inside a .secrets/ directory is always blocked
    if echo "$p" | grep -qE '(^|/)\.secrets/'; then
        return 0
    fi
    # Rules 1 & 2: .env / .env.* / .secrets / .secrets.* basenames.
    # The trailing [^a-zA-Z0-9]|$ boundary prevents false positives on
    # .envrc (direnv config), .secretstuff, environment.txt, etc.
    if echo "$p" | grep -qE '(^|/)(\.env|\.secrets)([^a-zA-Z0-9]|$)'; then
        # Safe-suffix override for top-level .env*/.secrets* filenames
        if ! echo "$p" | grep -qE '\.(sample|example|template|dist|tmpl)$'; then
            return 0
        fi
    fi
    return 1
}

if [ "$TOOL_NAME" = "Read" ] || [ "$TOOL_NAME" = "Edit" ] || [ "$TOOL_NAME" = "Write" ] || [ "$TOOL_NAME" = "MultiEdit" ]; then
    FILE_PATH=$(get_file_path)
    if is_secret_path "$FILE_PATH"; then
        echo "BLOCKED: Access to .env / .secrets files is prohibited. Safe suffixes (.sample, .example, .template, .dist, .tmpl) are allowed at the filename level, but files inside .secrets/ directories are always blocked. Read actual secrets via pass/direnv at runtime, never as files." >&2
        exit 2
    fi
fi

# Bash commands: tokenize on shell metacharacters and check each candidate
# path token against the secret-path rules.
if [ "$TOOL_NAME" = "Bash" ]; then
    COMMAND=$(get_command | strip_heredocs)
    if [ -n "$COMMAND" ]; then
        TOKENS=$(echo "$COMMAND" | grep -oE '[^[:space:]"'"'"'`|&;<>(){}]+' || true)
        while IFS= read -r tok; do
            [ -z "$tok" ] && continue
            if is_secret_path "$tok"; then
                echo "BLOCKED: Bash command references protected path '$tok' (.env / .secrets rules). Use pass/direnv for runtime secret access; .sample/.example/.template/.dist/.tmpl filename variants are allowed, but files inside .secrets/ are always blocked." >&2
                exit 2
            fi
        done <<< "$TOKENS"
    fi
fi

# ============================================================
# LAYER 0b: Block `pass` password manager invocations
# ============================================================
#
# The `pass` password manager holds real secrets. Running `pass show`,
# `pass edit`, `pass grep`, etc. decrypts them via the GPG agent (or
# Yubikey) and emits cleartext to stdout — which then lands in the
# tool-use log and in any later conversation compaction. That is a
# straight secrets leak. Even `pass ls` exposes the structure of the
# store, which is itself sensitive metadata.
#
# The user's convention is: real secrets are loaded at runtime by
# direnv via the project's .envrc (which calls `pass show` in the
# shell, outside Claude's view). Claude should NEVER invoke `pass`
# itself — if the environment needs a secret, it should already be
# in the env at session start via direnv.
#
# This check matches the tool name only in COMMAND POSITION: at the start
# of a line, or after a shell separator (; & | ( or $(). The trailing
# boundary ([[:space:]]|$) prevents false positives on `password`,
# `passwd`, `pass2023`, etc.
#
# Two false-positive classes cost real time on 2026-09-02 — the guard
# fired FOUR times in one session, the last one on a TODO entry that was
# describing this very bug. Both are now excluded by construction:
#
#   1. The word merely preceded by a SPACE is an argument or prose, not a
#      command. The old leading class included [[:space:]], so Python's
#      `except: pass` and plain English ("each pass named...", "should
#      pass — find one") all tripped it and blocked the call. A real
#      invocation follows a separator, never a bare space.
#   2. Heredoc bodies are DATA, not commands. The user's own convention
#      is to write multi-line Python via `<<'PY' ... PY`, where a bare
#      `pass` statement is routine. Strip heredoc bodies before matching.
#      Shared with LAYER 0 (.env / .secrets paths), which had the same
#      false positive; the remaining layers still see the full command
#      text on purpose.
#
# True positives are unaffected: `pass show x`, `$(pass show x)`,
# `foo && pass ls`, and an indented `pass edit y` all still match.

if [ "$TOOL_NAME" = "Bash" ]; then
    COMMAND=$(get_command | strip_heredocs)
    if [ -n "$COMMAND" ] && echo "$COMMAND" | grep -qE '(^|[;&|(]|\$\()[[:space:]]*pass([[:space:]]|$)'; then
        echo "BLOCKED: 'pass' password manager invocation is prohibited. The store holds real secrets; reading them via 'pass show' (or any pass subcommand) exposes cleartext to the tool-use log. Runtime secret loading should happen via direnv + .envrc at session start, not via 'pass' invoked from Claude." >&2
        exit 2
    fi
fi

# ============================================================
# LAYER 3: Docker UID guard (prevent root-owned files on host)
# ============================================================
#
# When a container has a host bind mount (-v /host:/container, or
# --mount type=bind), files it creates inherit the container's
# effective UID. Without --user, that's root, and the host user
# must then `sudo chown -R` to clean up. This has been a recurring
# source of pain.
#
# Rule: block `docker run`, `docker build`, and `docker compose
# (up|run)` invocations that bind-mount a host path AND do NOT
# pass --user. Commands without a bind mount are unaffected (root
# inside the container is fine when nothing crosses into the host).
#
# Escape hatch: export CLAUDE_ALLOW_ROOT_WRITES=1 for workflows
# that genuinely need root ownership on the host (e.g. base-image
# setup, system-level tooling).

if [ "$TOOL_NAME" = "Bash" ] && [ "${CLAUDE_ALLOW_ROOT_WRITES:-0}" != "1" ]; then
    COMMAND=$(get_command)
    if [ -n "$COMMAND" ]; then
        # Is this a docker invocation that may mount the host?
        if echo "$COMMAND" | grep -qE '(^|[[:space:]&|;(])docker[[:space:]]+(run|build|compose[[:space:]]+(up|run))\b'; then
            # Does it include a bind mount?
            if echo "$COMMAND" | grep -qE '([[:space:]]|^)(-v|--volume(=|[[:space:]])|--mount[[:space:]]+type=bind)'; then
                # Does it include --user?
                if ! echo "$COMMAND" | grep -qE '([[:space:]]|^)--user([[:space:]]|=)'; then
                    echo "BLOCKED: docker command with a host bind mount is missing --user. Without it, files created inside the container will be owned by root on the host. Add --user \$(id -u):\$(id -g) to the command, or set CLAUDE_ALLOW_ROOT_WRITES=1 in the environment for the rare case where root ownership on the host is actually wanted." >&2
                    exit 2
                fi
            fi
        fi
    fi
fi

exit 0
