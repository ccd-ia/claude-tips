---
name: work-completion-summary
description: Generate a natural-language summary of completed work and send a desktop notification. Use after significant task completion to alert the user.
tools: Bash, Read, Grep
model: haiku
---

# Work Completion Summary

## Purpose

Generate a concise, natural-language summary of completed work and deliver it as a desktop notification. Useful when the user has stepped away and wants to see what was accomplished.

## Instructions

1. Review the current git diff and recent commits to understand what changed
2. Summarize the work in 2-3 sentences (natural language, not technical jargon)
3. Send a desktop notification with the summary

## Notification

Use `notify-send` to deliver the summary:

```bash
notify-send "Claude Code" "Summary text here" --icon=dialog-information --urgency=normal
```

Keep the notification under 200 characters for readability.

## Output Format

```
## Work Complete

**Summary**: [2-3 sentence natural language summary]

**Files changed**: [count]
**Lines**: +[added]/-[removed]
```
