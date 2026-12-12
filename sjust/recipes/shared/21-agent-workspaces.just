# vim: set ft=make :

# Agent workspaces: the per-task clones and worktrees agents keep in
# ~/sparkfabrik/agents-ws (SPARKDOCK_AGENT_WORKSPACES overrides it).

_agent_workspaces_py := clean(source_directory() / "../../..") / "sjust/scripts/lib/agent_workspaces.py"

# Report, clean up or keep agent workspaces (status|size|cleanup|keep|migrate|noindex; --help for options).
[group('ai-coding-harness')]
[no-exit-message]
[positional-arguments]
sf-harness-agent-workspaces *args:
    @python3 "{{_agent_workspaces_py}}" "$@"
