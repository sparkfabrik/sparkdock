from .base import Guard

GUARD = Guard(
    name="Codex writing guard",
    script="codex-writing-guard.py",
    description="The same check for Codex before it writes to GitHub, GitLab or Slack.",
    next_steps=["Open Codex, run /hooks and trust the new hooks."],
)
