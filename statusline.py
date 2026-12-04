#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# ///
"""Claude Code statusline — single-line format with context, cost, git, and lines."""

import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path


def main() -> None:
    raw = sys.stdin.read()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        print("Claude Code")
        return

    # --- ANSI codes ---
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    CYAN = "\033[36m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    RED = "\033[31m"
    MAGENTA = "\033[35m"
    BLUE = "\033[34m"
    WHITE = "\033[97m"

    # --- Parse fields ---
    model_id = _get(data, "model.id", "unknown")
    model_display = _get(data, "model.display_name", "Claude")
    context_size = int(_get(data, "context_window.context_window_size", 200000))
    usage = _get(data, "context_window.current_usage", None)
    total_duration_ms = int(_get(data, "cost.total_duration_ms", 0))
    lines_added = int(_get(data, "cost.total_lines_added", 0))
    lines_removed = int(_get(data, "cost.total_lines_removed", 0))
    total_cost = _get(data, "cost.total_cost_usd", None)
    output_style = _get(data, "output_style.name", None)
    agent_name = _get(data, "agent.name", None)

    # Reasoning effort. Absent when the model has no effort parameter, so a
    # missing value means "not applicable" rather than "low" — don't default it.
    # Ultracode is not its own level; it reports as xhigh.
    effort_level = _get(data, "effort.level", None)
    # Extended thinking. Present as a real bool, so read it without coercing:
    # the interesting state is False, and `or None` would hide it.
    thinking_enabled = _get(data, "thinking.enabled", None)
    # Subscription limits. Each window is independently absent — they only
    # appear for Pro/Max after the session's first API response.
    rl_5h = _get(data, "rate_limits.five_hour.used_percentage", None)
    rl_5h_reset = _get(data, "rate_limits.five_hour.resets_at", None)
    rl_7d = _get(data, "rate_limits.seven_day.used_percentage", None)
    rl_7d_reset = _get(data, "rate_limits.seven_day.resets_at", None)
    fast_mode = _get(data, "fast_mode", None)
    session_id = _get(data, "session_id", None)
    transcript_path = _get(data, "transcript_path", None)

    # Project name from launch directory (stays constant during session)
    project_dir = _get(data, "workspace.project_dir", os.getcwd())
    project_name = os.path.basename(project_dir) if project_dir else "~"

    # Model version from id (e.g. "claude-opus-4-6-20251101" -> "4.6")
    model_version = ""
    m = re.search(r"(\d+)-(\d+)", model_id)
    if m:
        model_version = f"{m.group(1)}.{m.group(2)}"

    # Auto-detect Max plan from context window size (1M+ = Max)
    is_max_plan = context_size >= 1_000_000

    # Auto-compact threshold
    compact_threshold = int(os.environ.get("CLAUDE_AUTOCOMPACT_PCT_OVERRIDE", "80"))

    # --- Context usage ---
    if usage and isinstance(usage, dict):
        input_tokens = int(usage.get("input_tokens", 0))
        cache_creation = int(usage.get("cache_creation_input_tokens", 0))
        cache_read = int(usage.get("cache_read_input_tokens", 0))

        current_tokens = input_tokens + cache_creation + cache_read
        context_percent = current_tokens * 100 // context_size if context_size else 0
        until_compact = max(0, compact_threshold - context_percent)

    else:
        current_tokens = 0
        context_percent = 0
        until_compact = compact_threshold

    # --- Helpers ---
    def fmt_tokens(n: int) -> str:
        if n >= 1_000_000:
            return f"{n // 1_000_000}M"
        if n >= 1000:
            return f"{n // 1000}k"
        return str(n)

    def fmt_duration(ms: int) -> str:
        s = ms // 1000
        m = s // 60
        h = m // 60
        if h > 0:
            return f"{h}h{m % 60}m"
        if m > 0:
            return f"{m}m{s % 60}s"
        return f"{s}s"

    # Box-drawing lines, not shade blocks: "░" renders as a dither pattern and
    # "⏻" falls back to another font, so both looked broken in the terminal.
    def progress_bar(pct: int, color: str, width: int = 10) -> str:
        filled = min(width, pct * width // 100)
        return f"{color}{'━' * filled}{RESET}{DIM}{'─' * (width - filled)}{RESET}"

    # Context color
    if context_percent < 50:
        ctx_color = GREEN
    elif context_percent < 80:
        ctx_color = YELLOW
    else:
        ctx_color = RED

    # Until-compact color
    if until_compact > 20:
        compact_color = GREEN
    elif until_compact > 5:
        compact_color = YELLOW
    else:
        compact_color = RED

    # --- Model label ---
    if model_version and model_version not in model_display:
        model_label = f"{model_display} {model_version}"
    else:
        model_label = model_display

    # --- Single line: model | progress | context | project [branch] | lines | duration | cost/Max ---
    parts = []
    parts.append(f"{BOLD}{CYAN}{model_label}{RESET}")
    parts.append(
        f"{progress_bar(context_percent, ctx_color)} {ctx_color}{context_percent}%{RESET}"
    )
    parts.append(f"{compact_color}{until_compact}% left{RESET}")
    parts.append(f"{DIM}{fmt_tokens(current_tokens)}/{fmt_tokens(context_size)}{RESET}")

    # Project name + git branch as a single segment: "project [branch*]"
    git_info = _git_info()
    if git_info:
        parts.append(f"{BLUE}{project_name}{RESET} {MAGENTA}[{git_info}]{RESET}")
    else:
        parts.append(f"{BLUE}{project_name}{RESET}")

    # Lines
    parts.append(f"{GREEN}+{lines_added}{RESET}/{RED}-{lines_removed}{RESET}")

    # Duration
    parts.append(f"{DIM}{fmt_duration(total_duration_ms)}{RESET}")

    # Cost or Max label
    if is_max_plan:
        parts.append(f"{BOLD}{MAGENTA}Max{RESET}")
    elif total_cost is not None:
        try:
            cost_val = float(total_cost)
            parts.append(f"{BOLD}{WHITE}${cost_val:.2f}{RESET}")
        except (ValueError, TypeError):
            pass

    # Reasoning effort — abbreviated, coloured by how expensive it is to run.
    if effort_level:
        eff_abbrev = {
            "low": "L",
            "medium": "M",
            "high": "H",
            "xhigh": "XH",
            "max": "MAX",
        }.get(effort_level, effort_level)
        eff_color = {
            "low": DIM,
            "medium": GREEN,
            "high": YELLOW,
            "xhigh": MAGENTA,
            "max": RED,
        }.get(effort_level, WHITE)
        parts.append(f"{eff_color}eff {eff_abbrev}{RESET}")

    # Extended thinking. Only shown when OFF: enabled is the normal state, and a
    # badge that is always lit teaches you nothing. Silence means thinking is on.
    if thinking_enabled is False:
        parts.append(f"{BOLD}{RED}no-think{RESET}")

    # Fast mode, same reasoning — worth a mark only when it's on.
    if fast_mode:
        parts.append(f"{BOLD}{CYAN}fast{RESET}")

    # Rate limits. Labels mirror the wording in Settings → Usage ("Current
    # session" / "Weekly limits"): "5h"/"7d" name a WINDOW, but they read as a
    # time remaining, which is exactly how they were misread.
    #
    # Show whichever exposed window sits nearest its ceiling. Caveat worth
    # keeping in mind: the payload carries only these two. The per-model weekly
    # bucket that Settings lists separately (e.g. Fable) is absent from the
    # data, so a higher per-model figure can exist without ever showing here.
    windows = [(rl_5h, rl_5h_reset, "ses"), (rl_7d, rl_7d_reset, "wk")]
    windows = [w for w in windows if isinstance(w[0], (int, float))]
    if windows:
        pct, resets_at, label = max(windows, key=lambda w: w[0])
        rl_color = GREEN if pct < 50 else (YELLOW if pct < 80 else RED)
        seg = f"{rl_color}{label} {int(pct)}%{RESET}"
        if pct >= 50 and isinstance(resets_at, (int, float)):
            remaining = int(resets_at - time.time())
            if remaining > 0:
                # Match how Settings phrases each: a countdown for the session
                # window ("Resets in 1 hr 25 min"), a weekday and hour for the
                # weekly one ("Resets Fri 8:59 PM"). Past a day, "2d7h" is a
                # subtraction the reader has to do to answer "which evening?".
                if remaining >= 86400:
                    when = time.strftime("%a %-I%p", time.localtime(resets_at)).lower()
                else:
                    hrs, mins = remaining // 3600, (remaining % 3600) // 60
                    when = f"{hrs}h{mins:02d}m" if hrs else f"{mins}m"
                seg += f"{DIM}→{when}{RESET}"
        parts.append(seg)

    # Spend past the limit. The payload carries overage dollars only on
    # enterprise gateways (rate_limits.spend_limit), so on a subscription the
    # best available figure is this session's API-priced cost since the
    # status line first saw a window at 100%. Per session, not per week.
    over_limit = any(w[0] >= 100 for w in windows)
    if session_id and total_cost is not None:
        over_cost = _overage_cost(session_id, float(total_cost), over_limit)
        if over_cost is not None:
            parts.append(f"{BOLD}{RED}over ${over_cost:.2f}{RESET}")

    # Prompt cache. Every request re-reads the context; once the cache entry
    # expires the next prompt re-writes all of it at full price. The TTL is
    # 1h normally and 5m in usage overage, read from the last cache write.
    # Needs statusLine.refreshInterval to count down while idle.
    if transcript_path:
        last_ts, ttl = _last_cache_write(transcript_path)
        if last_ts is not None and ttl is not None:
            left = ttl - (time.time() - last_ts)
            if left <= 0:
                parts.append(f"{RED}cache cold{RESET}")
            else:
                cache_color = GREEN if left > ttl / 2 else YELLOW
                left_str = f"{int(left // 60)}m" if left >= 60 else "<1m"
                parts.append(f"{cache_color}cache {left_str}/{ttl // 60}m{RESET}")

    # Output style
    if output_style:
        parts.append(f"{BOLD}{YELLOW}[{output_style}]{RESET}")

    # Agent name
    if agent_name:
        parts.append(f"{BOLD}{CYAN}[{agent_name}]{RESET}")

    sep = f" {DIM}|{RESET} "
    print(sep.join(parts))


def _get(d: dict, path: str, default=None):
    """Safely navigate nested dict with dot-separated path."""
    keys = path.split(".")
    current = d
    for k in keys:
        if isinstance(current, dict) and k in current:
            current = current[k]
        else:
            return default
    return current if current is not None else default


STATE_DIR = Path.home() / ".cache" / "claude" / "statusline"
TRANSCRIPT_TAIL_BYTES = 2_000_000


def _overage_cost(session_id: str, cost: float, over_limit: bool) -> float | None:
    """Session cost accrued since a limit window first read 100%, or None.

    The baseline sits in a per-session state file so it survives between
    renders, and is dropped when the window resets so the next crossing
    starts a fresh count.
    """
    state = STATE_DIR / f"{session_id}.json"
    if not over_limit:
        state.unlink(missing_ok=True)
        return None
    base = json.loads(state.read_text())["cost_base"] if state.exists() else None
    # No baseline yet, or a resumed process restarted total_cost_usd at zero.
    if base is None or cost < base:
        base = cost if base is None else 0.0
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        state.write_text(json.dumps({"cost_base": base}))
    return cost - base


def _last_cache_write(transcript_path: str) -> tuple[float | None, int | None]:
    """Time of the last main-chain API response and the cache TTL in force.

    Reads only the transcript's tail: image tool results push whole
    transcripts to tens of MB. The TTL is the bucket the most recent cache
    write went to (ephemeral_5m_input_tokens or ephemeral_1h_input_tokens).
    """
    path = Path(transcript_path)
    if not path.exists():
        return None, None
    with path.open("rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - TRANSCRIPT_TAIL_BYTES))
        lines = f.read().splitlines()
    last_ts = None
    for raw in reversed(lines):
        if b'"assistant"' not in raw:
            continue
        try:
            entry = json.loads(raw)
        except json.JSONDecodeError:
            continue  # the seek lands mid-line, so the chunk's first line is cut
        message = entry.get("message") or {}
        usage = message.get("usage")
        if (
            entry.get("type") != "assistant"
            or entry.get("isSidechain")
            or not usage
            or message.get("model") == "<synthetic>"
        ):
            continue
        if last_ts is None:
            last_ts = datetime.fromisoformat(entry["timestamp"]).timestamp()
        buckets = usage.get("cache_creation") or {}
        if buckets.get("ephemeral_5m_input_tokens"):
            return last_ts, 300
        if buckets.get("ephemeral_1h_input_tokens"):
            return last_ts, 3600
    return last_ts, None


def shorten_path(path, max_length=20):
    """Shorten a path for display."""
    if not path:
        return "~"

    # Replace home directory with ~
    home = str(Path.home())
    if path.startswith(home):
        path = "~" + path[len(home) :]

    # If still too long, show only last parts
    if len(path) > max_length:
        parts = path.split(os.sep)
        if len(parts) > 2:
            # Show first and last parts
            return f"{parts[0]}/.../{parts[-1]}"

    return path


def _git_info() -> str:
    """Get git branch + dirty indicator."""
    try:
        branch = subprocess.run(
            ["git", "branch", "--show-current"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if branch.returncode != 0 or not branch.stdout.strip():
            return ""
        name = branch.stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if dirty.stdout.strip():
            return f"{name}*"
        return name
    except Exception:
        return ""


if __name__ == "__main__":
    main()
