# vim: set ft=make :

# Security checks of the workstation. Recipes in this group start with `sec-`.

_ssh_keys_audit_py := clean(source_directory() / "../../..") / "sjust/scripts/lib/ssh_keys_audit.py"

# Review SSH keys in ~/.ssh, ~/.ssh/config and the agent, printing warnings only (--json for JSON).
[group('security')]
[no-exit-message]
[positional-arguments]
sec-ssh-keys-audit *args:
    @python3 "{{_ssh_keys_audit_py}}" "$@"
