# vim: set ft=make :

# Path to the helper script, resolved from this recipe file's location:
# shared/10-harness-guards.just lives at <sparkdock_root>/sjust/recipes/shared/
_harness_guards_py := clean(source_directory() / "../../..") / "sjust/scripts/harness-guards.py"

# Install, remove or inspect the agent guards: writing guards for Claude Code and Codex, Codex agent kubeconfig.
[group('ai-coding-harness')]
sf-harness-guards $action="install":
    @python3 "{{_harness_guards_py}}" "${action}"
