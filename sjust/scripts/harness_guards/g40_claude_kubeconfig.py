from .base import Guard

GUARD = Guard(
    name="Claude Code agent kubeconfig",
    description="Claude Code commands use the same agent-only kubeconfig.",
    managed_by="managed by SparkFabrik settings",
)
