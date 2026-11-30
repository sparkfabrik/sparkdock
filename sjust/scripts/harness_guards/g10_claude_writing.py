from .base import Guard

GUARD = Guard(
    name="Claude Code writing guard",
    script="claude-gh-gate.py",
    description=(
        "Before Claude writes to GitHub, GitLab or Slack, it must load the\n"
        "gh, glab and sf-writing-style skills and read their references."
    ),
)
