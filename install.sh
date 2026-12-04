#!/usr/bin/env bash
# install.sh — install claude-tips skills, agents, hooks and statusline.
#
# Usage: ./install.sh [options] ITEM...
#
#   ITEM is a bundle (pipeline, or, docs, writing, research, dev, browser),
#   a skill name, an agent name, `hooks` (hooks + statusline + settings.json
#   wiring), or `all` (every skill, every agent, and hooks).
#   Dependencies from manifest.txt come along automatically.
#
# Options:
#   --project DIR   install skills and agents into DIR/.claude instead of ~/.claude
#   --copy          copy files instead of symlinking them to this checkout
#   --force         replace an existing skill/agent that is not a link to this
#                   checkout (the old one is moved to a .backup-* directory)
#   --dry-run       print what would happen, change nothing
#   --list          print bundles, skills and agents, then exit
#   -h, --help      this text
#
# Symlinks (the default) mean `git pull` here updates every install at once;
# they break if this checkout is moved or deleted. Re-run the script after a
# pull that adds new skills.
#
# Hooks always go to ~/.claude, because they are wired through
# ~/.claude/settings.json. The script backs that file up before merging.
#
# Runs on macOS bash 3.2: no associative arrays, no mapfile.

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MANIFEST="$REPO/manifest.txt"
TS="$(date +%Y%m%d-%H%M%S)"

TARGET="$HOME/.claude"
MODE=link
FORCE=0
DRY=0
ITEMS=""

die()  { echo "install.sh: $*" >&2; exit 1; }
note() { echo "  $*"; }
run()  { if (( DRY )); then echo "  [dry-run] $*"; else "$@"; fi; }

usage() { sed -n '2,/^$/p' "$0" | sed 's/^# \{0,1\}//'; }

# --- Parse arguments ------------------------------------------------------------
while (( $# )); do
    case "$1" in
        --project) [ $# -ge 2 ] || die "--project needs a directory"
                   [ -d "$2" ] || die "--project $2: no such directory"
                   TARGET="$(cd "$2" && pwd)/.claude"; shift 2 ;;
        --copy)    MODE=copy; shift ;;
        --force)   FORCE=1; shift ;;
        --dry-run) DRY=1; shift ;;
        --list)    ITEMS="__list__"; shift ;;
        -h|--help) usage; exit 0 ;;
        -*)        die "unknown option $1 (see --help)" ;;
        *)         ITEMS="$ITEMS $1"; shift ;;
    esac
done

[ -f "$MANIFEST" ] || die "manifest.txt not found next to install.sh ($MANIFEST)"

# --- Manifest lookups (plain text, read on demand) ------------------------------
is_skill() { [ -d "$REPO/skills/$1" ]; }
is_agent() { [ -f "$REPO/agents/$1.md" ]; }

bundle_members() { # name -> members, empty if not a bundle
    sed -n "s/^@$1:[[:space:]]*//p" "$MANIFEST"
}
deps_of() { # item -> its direct dependencies
    sed -n "s/^$1:[[:space:]]*//p" "$MANIFEST"
}
bundle_names() { sed -n 's/^@\([a-z0-9-]*\):.*/\1/p' "$MANIFEST"; }
all_skills() { (cd "$REPO/skills" && for d in */; do echo "${d%/}"; done); }
all_agents() { (cd "$REPO/agents" && for f in *.md; do echo "${f%.md}"; done); }

in_list() { case " $2 " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }

# Every name in the manifest must exist, or a typo silently installs nothing.
# Drop comments and bundle names; what is left (item keys and their members
# or deps) must all exist.
for name in $(grep -vE '^[[:space:]]*(#|$)' "$MANIFEST" | sed 's/^@[a-z0-9-]*://' | tr ':' ' '); do
    is_skill "$name" || is_agent "$name" || die "manifest.txt names '$name', which is neither skills/$name nor agents/$name.md"
done

if [ "$ITEMS" = "__list__" ]; then
    echo "Bundles:"
    for b in $(bundle_names); do printf '  %-10s %s\n' "$b" "$(bundle_members "$b")"; done
    echo; echo "Skills:"; all_skills | sed 's/^/  /'
    echo; echo "Agents:"; all_agents | sed 's/^/  /'
    echo; echo "Special: hooks, all"
    exit 0
fi

[ -n "${ITEMS// /}" ] || { usage; exit 1; }

# --- Expand bundles, then close over dependencies -------------------------------
WANT=""
HOOKS=0
for it in $ITEMS; do
    case "$it" in
        all)   WANT="$WANT $(all_skills | tr '\n' ' ') $(all_agents | tr '\n' ' ')"; HOOKS=1 ;;
        hooks) HOOKS=1 ;;
        *)     members="$(bundle_members "$it")"
               if [ -n "$members" ]; then WANT="$WANT $members"
               elif is_skill "$it" || is_agent "$it"; then WANT="$WANT $it"
               else die "'$it' is not a bundle, skill or agent (run ./install.sh --list)"
               fi ;;
    esac
done

RESOLVED=""
QUEUE="$WANT"
while [ -n "${QUEUE// /}" ]; do
    set -- $QUEUE; it="$1"; shift; QUEUE="$*"
    in_list "$it" "$RESOLVED" && continue
    RESOLVED="$RESOLVED $it"
    QUEUE="$QUEUE $(deps_of "$it")"
done

SKILLS=""; AGENTS=""
for it in $RESOLVED; do
    if is_skill "$it"; then SKILLS="$SKILLS $it"; else AGENTS="$AGENTS $it"; fi
done

# --- Install one entry (skill dir or agent file) ---------------------------------
place() { # src dest
    local src="$1" dest="$2"
    if [ -L "$dest" ]; then
        if [ "$(readlink "$dest")" = "$src" ] && [ "$MODE" = link ]; then
            note "ok       ${dest#$TARGET/} (already linked)"; return
        fi
        run rm "$dest"
    elif [ -e "$dest" ]; then
        if (( ! FORCE )); then
            note "SKIP     ${dest#$TARGET/} exists and is not a link to this checkout (--force replaces it)"
            return
        fi
        local bak; bak="$(dirname "$dest")/.backup-$TS"
        run mkdir -p "$bak"
        run mv "$dest" "$bak/"
        note "backup   ${dest#$TARGET/} -> ${bak#$TARGET/}/"
    fi
    if [ "$MODE" = link ]; then run ln -s "$src" "$dest"; else run cp -R "$src" "$dest"; fi
    note "$MODE     ${dest#$TARGET/}"
}

echo "Target: $TARGET ($MODE)"
run mkdir -p "$TARGET/skills" "$TARGET/agents"

[ -n "${SKILLS// /}" ] && echo "Skills:"
for s in $SKILLS; do
    if [ -f "$REPO/skills/$s/SKILL.md" ]; then
        place "$REPO/skills/$s" "$TARGET/skills/$s"
    else
        # A container such as skills/research/ has no SKILL.md of its own.
        # Claude Code only loads skills/<name>/SKILL.md, so each sub-skill is
        # installed as its own entry.
        for sub in "$REPO/skills/$s"/*/; do
            sub="${sub%/}"
            [ -f "$sub/SKILL.md" ] && place "$sub" "$TARGET/skills/$(basename "$sub")"
        done
    fi
done
[ -n "$AGENTS" ] && echo "Agents:"
for a in $AGENTS; do place "$REPO/agents/$a.md" "$TARGET/agents/$a.md"; done

# --- Hooks, statusline, settings.json -------------------------------------------
if (( HOOKS )); then
    command -v jq >/dev/null 2>&1 || die "hooks need jq (brew install jq / apt install jq)"
    command -v uv >/dev/null 2>&1 || echo "  warning: uv not found; statusline.py and context-budget.py need it" >&2
    U="$HOME/.claude"
    SAVED_TARGET="$TARGET"; TARGET="$U"
    echo "Hooks: $U/hooks"
    run mkdir -p "$U/hooks"
    for f in "$REPO"/hooks/*.sh "$REPO"/hooks/*.py; do
        place "$f" "$U/hooks/$(basename "$f")"
    done
    place "$REPO/statusline.py" "$U/statusline.py"

    SETTINGS="$U/settings.json"
    echo "Settings: $SETTINGS"
    CURRENT='{}'
    [ -f "$SETTINGS" ] && CURRENT="$(cat "$SETTINGS")"
    printf '%s' "$CURRENT" | jq empty 2>/dev/null || die "$SETTINGS is not valid JSON; fix it before installing hooks"

    # Append each example hook unless a hook with the same command is already
    # wired for that event. Keep an existing statusLine unless --force.
    MERGED="$(jq -n --argjson cur "$CURRENT" --slurpfile ex "$REPO/settings.example.json" --argjson force "$FORCE" '
        $ex[0] as $ex
        | ($cur.hooks // {}) as $h
        | $cur
        | .hooks = reduce ($ex.hooks | to_entries[]) as $e ($h;
            (.[$e.key] // []) as $arr
            | ([$arr[].hooks[]?.command]) as $have
            | .[$e.key] = $arr + [ $e.value[]
                | .hooks |= map(select(.command as $c | ($have | any(. == $c)) | not))
                | select(.hooks | length > 0) ])
        | if (.statusLine == null) or ($force == 1) then .statusLine = $ex.statusLine else . end
    ')"
    if [ "$MERGED" = "$(printf '%s' "$CURRENT" | jq .)" ]; then
        note "ok       settings.json already has every hook"
    else
        if [ -f "$SETTINGS" ]; then
            run cp "$SETTINGS" "$SETTINGS.bak-$TS"
            note "backup   settings.json -> settings.json.bak-$TS"
        fi
        if (( DRY )); then
            echo "  [dry-run] would write settings.json; the change:"
            diff <(printf '%s' "$CURRENT" | jq .) <(printf '%s\n' "$MERGED") | sed 's/^/    /' || true
        else
            printf '%s\n' "$MERGED" > "$SETTINGS"
            note "merged   hooks and statusLine into settings.json"
        fi
    fi
    if printf '%s' "$CURRENT" | jq -e '.statusLine != null' >/dev/null && (( ! FORCE )); then
        note "kept     your existing statusLine (--force replaces it with statusline.py)"
    fi
    TARGET="$SAVED_TARGET"
fi

echo "Done. Restart Claude Code to load new skills, agents and hooks."
