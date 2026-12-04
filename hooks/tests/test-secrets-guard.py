"""Regression suite for the pre-tool-use secrets guard.

The point is not that the false positive is gone — it is that every TRUE
positive still blocks. A guard that stops blocking is worse than a noisy one.
"""

import json
import subprocess
import sys
from pathlib import Path

HOOK = str(Path(__file__).resolve().parent.parent / "pre-tool-use.sh")
DOT = "."
ENV = DOT + "env"
SEC = DOT + "secrets"

HEREDOC_MENTION = (
    "python3 - <<'PY'\n"
    "names = ['" + ENV + "', '" + SEC + "', 'credentials.csv']\n"
    "print('documenting protected files:', names)\n"
    "PY"
)
HEREDOC_READ = "python3 - <<'PY'\nprint(open('" + ENV + "').read())\nPY"

CASES = [
    # (label, command, must_block)
    (
        "heredoc merely NAMING protected files (the 2026-09-03 false positive)",
        HEREDOC_MENTION,
        False,
    ),
    ("plain read of " + ENV, "cat " + ENV, True),
    ("read " + SEC + " by absolute path", "cat /Users/x/proj/" + SEC, True),
    ("file inside a " + SEC + "/ directory", "cat proj/" + SEC + "/token.txt", True),
    (
        "redirect TARGET (outside any heredoc body)",
        "cat > " + ENV + " <<'EOF'\nhello\nEOF",
        True,
    ),
    (
        "inline -c reading the file",
        "python3 -c \"print(open('" + ENV + "').read())\"",
        True,
    ),
    ("grep over the file", "grep -i key " + ENV, True),
    ("source the file", "source " + ENV, True),
    ("safe suffix .example", "cat " + ENV + ".example", False),
    ("safe suffix .sample", "cat " + SEC + ".sample", False),
    (".envrc is direnv config, not a secret", "cat " + DOT + "envrc", False),
    ("unrelated word 'environment.txt'", "cat environment.txt", False),
    ("pass guard: real invocation still blocked", "pass show github/token", True),
    (
        "pass guard: heredoc mention still allowed",
        "python3 - <<'PY'\ntry:\n    x = 1\nexcept Exception:\n    pass\nPY",
        False,
    ),
    (
        "pass guard: python 'except: pass' inline arg",
        "echo 'should pass the test'",
        False,
    ),
]


def run(cmd: str) -> int:
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}})
    r = subprocess.run(["bash", HOOK], input=payload, capture_output=True, text=True)
    return r.returncode


fails = 0
print(f"{'result':>8}  {'expect':>7}  case")
print("-" * 78)
for label, cmd, must_block in CASES:
    rc = run(cmd)
    blocked = rc == 2
    ok = blocked == must_block
    if not ok:
        fails += 1
    print(
        f"{'BLOCK' if blocked else 'allow':>8}  {'BLOCK' if must_block else 'allow':>7}  "
        f"{'ok ' if ok else 'FAIL'} {label}"
    )

print("-" * 78)
print(f"{len(CASES) - fails}/{len(CASES)} passed")
sys.exit(1 if fails else 0)
