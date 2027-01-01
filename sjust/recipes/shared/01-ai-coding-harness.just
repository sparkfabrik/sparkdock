# vim: set ft=make :

# Sync AI coding harness skills and profiles from upstream (fast, no sudo).
# Pass "force" or "--force" to overwrite local modifications.
[group('ai-coding-harness')]
sf-harness-sync $force="":
    #!/usr/bin/env bash
    set -euo pipefail
    if [[ "${force}" == "force" || "${force}" == "--force" ]]; then
        {{sparkdock_path}}/bin/sparkdock-agents-sync --force
    else
        {{sparkdock_path}}/bin/sparkdock-agents-sync
    fi

# List, enable, or disable globally managed optional skill categories.
# Examples: sf-harness-category list
#           sf-harness-category list cloud
#           sf-harness-category enable angular
#           sf-harness-category disable angular --force
[group('ai-coding-harness')]
[no-exit-message]
sf-harness-category $action="list" $category="" $force="":
    #!/usr/bin/env bash
    set -euo pipefail
    case "${action}" in
        -h|--help|help) action="help" ;;
    esac
    args=(category "${action}")
    if [[ "${action}" == "list" && -n "${category}" ]]; then
        args+=("${category}")
    elif [[ "${action}" != "list" && "${action}" != "help" ]]; then
        [[ -n "${category}" ]] || { echo "ERROR: category name is required for ${action}."; exit 2; }
        args+=("${category}")
    fi
    if [[ "${force}" == "force" || "${force}" == "--force" ]]; then
        args+=(--force)
    fi
    {{sparkdock_path}}/bin/sparkdock-agents-sync "${args[@]}"

# Turn a single skill off for this user. A disabled skill stays installed in
# ~/.agents/skills/ and only loses its per-tool symlinks, so re-enabling is instant.
# Examples: sf-harness-skill list
#           sf-harness-skill help
#           sf-harness-skill disable adr-creator
#           sf-harness-skill enable adr-creator
[group('ai-coding-harness')]
[no-exit-message]
sf-harness-skill $action="list" $skill="" $force="":
    #!/usr/bin/env bash
    set -euo pipefail
    case "${action}" in
        -h|--help|help) action="help" ;;
    esac
    args=(skill "${action}")
    if [[ "${action}" != "list" && "${action}" != "help" ]]; then
        [[ -n "${skill}" ]] || { echo "ERROR: skill name is required for ${action}. Run 'sf-harness-skill help'."; exit 2; }
        args+=("${skill}")
    fi
    if [[ "${force}" == "force" || "${force}" == "--force" ]]; then
        args+=(--force)
    fi
    {{sparkdock_path}}/bin/sparkdock-agents-sync "${args[@]}"

# Upgrade the full AI coding harness: brew formulae, skills, agent profiles,
# RTK hooks, caveman, and the OpenSpec CLI + global skills. Runs via Ansible (no sudo required).
# Pass "force" or "--force" to overwrite locally modified resources.
[group('ai-coding-harness')]
sf-harness-upgrade $force="":
    #!/usr/bin/env bash
    set -euo pipefail
    if [[ "${force}" == "force" || "${force}" == "--force" ]]; then
        export SPARKDOCK_AGENTS_FORCE=true
    fi
    source "{{sparkdock_path}}/bin/common/utils.sh"
    run_ansible_playbook -i "{{sparkdock_path}}/ansible/inventory.ini" \
        "{{sparkdock_path}}/ansible/macos/macos/base.yml" \
        -e "dev_env_dir={{sparkdock_path}}" \
        -e ansible_become_pass= \
        --tags "ai-harness-sync"

# Show full AI coding harness status: token optimization tools, skills, and agent profiles.
[group('ai-coding-harness')]
sf-harness-status:
    @{{sparkdock_path}}/sjust/scripts/harness-status.sh

# Deprecated aliases (hidden from --list, silently route to new names)
[private]
alias sf-agents-sync := sf-harness-sync
[private]
alias sf-agents-upgrade := sf-harness-upgrade
[private]
alias sf-agents-status := sf-harness-status
[private]
alias sf-agents-refresh := sf-harness-sync

# Install/update caveman output compression for Claude Code, OpenCode, and Copilot.
# Clones (or updates) the caveman repo, writes default config, then installs
# hooks/plugins/skills per agent. Safe to re-run — always deploys latest.
[group('ai-coding-harness')]
sf-caveman-install:
    @{{sparkdock_path}}/sjust/scripts/caveman/setup.sh install

# Remove caveman from all AI coding tools.
[group('ai-coding-harness')]
sf-caveman-uninstall:
    @{{sparkdock_path}}/sjust/scripts/caveman/setup.sh uninstall

# The skill's manuals are generated from the installed binaries (`herdr --skill`,
# `hc --skill`, `herdr-app --skill`), so re-running after a Herdr upgrade, or after
# the Herdr app installs herdr-core, refreshes them.
# Install/update the herdr agent skill for the AI coding tools.
[group('ai-coding-harness')]
sf-herdr-skill-install:
    @{{sparkdock_path}}/sjust/scripts/herdr/setup.sh install

# Remove the herdr agent skill from all AI coding tools.
[group('ai-coding-harness')]
sf-herdr-skill-uninstall:
    @{{sparkdock_path}}/sjust/scripts/herdr/setup.sh uninstall

# Also selects the layout once per machine (SPARKDOCK_HERDR_LAYOUT_SELECT=0 turns
# that off); later runs keep the person's choice. Restart Herdr after installing.
# Install/update the SparkFabrik layout for the Herdr desktop app.
[group('ai-coding-harness')]
herdr-layout-install:
    @{{sparkdock_path}}/sjust/scripts/herdr-app/setup.sh install

# Remove the SparkFabrik layout from the Herdr desktop app.
[group('ai-coding-harness')]
herdr-layout-uninstall:
    @{{sparkdock_path}}/sjust/scripts/herdr-app/setup.sh uninstall
