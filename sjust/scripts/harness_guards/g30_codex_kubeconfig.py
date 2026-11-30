from .base import Guard

GUARD = Guard(
    name="Codex agent kubeconfig",
    script="agent-kubeconfig.py",
    description=(
        "Codex commands use ~/.local/state/agents/kube/config instead of your\n"
        "~/.kube/config, so gcloud and kubectl never change your clusters."
    ),
)
