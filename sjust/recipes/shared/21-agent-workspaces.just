# vim: set ft=make :

# Agent workspaces: the per-task clones and worktrees agents keep in
# ~/.local/spark/agent-workspaces (SPARKDOCK_AGENT_WORKSPACES overrides it).

_agent_workspaces_py := clean(source_directory() / "../../..") / "sjust/scripts/lib/agent_workspaces.py"

# Show every agent workspace with its size, age and cleanup verdict.
[group('agent-workspaces')]
[no-exit-message]
[positional-arguments]
agent-workspaces-status *args:
    @python3 "{{_agent_workspaces_py}}" status "$@"

# Show the total size, size per verdict and the largest agent workspaces.
[group('agent-workspaces')]
[no-exit-message]
agent-workspaces-size:
    @python3 "{{_agent_workspaces_py}}" size

# Delete idle, fully pushed agent workspaces after confirmation (--dry-run to preview).
[group('agent-workspaces')]
[no-exit-message]
[positional-arguments]
agent-workspaces-cleanup *args:
    @python3 "{{_agent_workspaces_py}}" cleanup "$@"

# Mark an agent workspace so cleanup never removes it.
[group('agent-workspaces')]
[no-exit-message]
[positional-arguments]
agent-workspaces-keep name:
    @python3 "{{_agent_workspaces_py}}" keep "$1"
