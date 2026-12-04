#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# ///
"""UserPromptSubmit helper: warn when a session gets expensive to continue.

Called by user-prompt-submit.sh with the hook's JSON on stdin. Whatever it
prints goes into the prompt's context, so Claude sees the warning as well as
the user. Two signals, both read from the transcript:

- Context size crossing 200k / 350k / 500k tokens. Each turn re-sends the
  whole context, so a long session pays for its history on every prompt.
  Each threshold warns once per crossing.
- An expired prompt cache. Past the TTL (1h normally, 5m in usage overage)
  this prompt re-writes the whole context instead of reading it from cache.

statusline.py shows the same cache countdown before the prompt is sent.
"""

import json
import sys
import time
from datetime import datetime
from pathlib import Path

THRESHOLDS = (200_000, 350_000, 500_000)
STATE_DIR = Path.home() / ".cache" / "claude" / "context-budget"
TRANSCRIPT_TAIL_BYTES = 2_000_000


def main() -> None:
    hook = json.load(sys.stdin)
    transcript = hook.get("transcript_path")
    if not transcript or not Path(transcript).exists():
        return
    usage, last_ts, ttl = _last_main_usage(Path(transcript))
    if usage is None:
        return  # first prompt of the session

    context = (
        usage.get("input_tokens", 0)
        + usage.get("cache_creation_input_tokens", 0)
        + usage.get("cache_read_input_tokens", 0)
    )

    notes = []
    if ttl is not None:
        idle = time.time() - last_ts
        if idle > ttl:
            notes.append(
                f"Prompt cache expired: {_fmt_idle(idle)} since the last response, "
                f"past the {ttl // 60}-minute TTL. This prompt re-writes the full "
                f"{_k(context)} context. If the next step is a new task, suggest "
                "a fresh session with a short summary of where things stand."
            )

    crossed = max((t for t in THRESHOLDS if context >= t), default=0)
    state = STATE_DIR / f"{hook['session_id']}.json"
    warned = json.loads(state.read_text())["warned"] if state.exists() else 0
    if crossed > warned:
        notes.append(
            f"Context budget: this session is at {_k(context)} tokens "
            f"(past {_k(crossed)}). Every turn re-sends all of it. At the next "
            "clean break, suggest a fresh session with a short summary of where things stand."
        )
    # Also lowers the mark after a /compact, so the next crossing warns again.
    if crossed != warned:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        state.write_text(json.dumps({"warned": crossed}))

    for note in notes:
        print(note)


def _last_main_usage(path: Path) -> tuple[dict | None, float | None, int | None]:
    """Usage and time of the last main-chain API response, and the cache TTL.

    Reads only the transcript's tail: image tool results push whole
    transcripts to tens of MB. The TTL is the bucket the most recent cache
    write went to (ephemeral_5m_input_tokens or ephemeral_1h_input_tokens).
    """
    with path.open("rb") as f:
        f.seek(0, 2)
        f.seek(max(0, f.tell() - TRANSCRIPT_TAIL_BYTES))
        lines = f.read().splitlines()
    usage = last_ts = None
    for raw in reversed(lines):
        if b'"assistant"' not in raw:
            continue
        try:
            entry = json.loads(raw)
        except json.JSONDecodeError:
            continue  # the seek lands mid-line, so the chunk's first line is cut
        message = entry.get("message") or {}
        entry_usage = message.get("usage")
        if (
            entry.get("type") != "assistant"
            or entry.get("isSidechain")
            or not entry_usage
            or message.get("model") == "<synthetic>"
        ):
            continue
        if usage is None:
            usage = entry_usage
            last_ts = datetime.fromisoformat(entry["timestamp"]).timestamp()
        buckets = entry_usage.get("cache_creation") or {}
        if buckets.get("ephemeral_5m_input_tokens"):
            return usage, last_ts, 300
        if buckets.get("ephemeral_1h_input_tokens"):
            return usage, last_ts, 3600
    return usage, last_ts, None


def _k(n: int) -> str:
    return f"{n // 1000}k"


def _fmt_idle(seconds: float) -> str:
    m = int(seconds // 60)
    return f"{m // 60}h{m % 60:02d}m" if m >= 60 else f"{m}m"


if __name__ == "__main__":
    main()
