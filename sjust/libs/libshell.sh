#!/usr/bin/env bash
# Sparkdock Shell Utilities
# Shared functions for shell configuration management

# Source shared logging library (BASH_SOURCE for bash, $0 fallback for zsh)
# shellcheck source=../../bin/common/logging.sh
source "$(dirname "${BASH_SOURCE[0]:-$0}")/../../bin/common/logging.sh"

# Resolve SPARKDOCK_ROOT: honor env override, otherwise derive from this script's location.
# libshell.sh lives at <sparkdock_root>/sjust/libs/libshell.sh
: "${SPARKDOCK_ROOT:=$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/../.." && pwd)}"
export SPARKDOCK_ROOT

# Render tab-separated data as a formatted table.
# Reads TSV from stdin, outputs formatted table to stdout.
# Uses gum table when available, falls back to column(1).
# Note: gum table leaks \e[1m on the first data row; we strip it here.
# Usage: render_table <<< "${tsv_data}"
render_table() {
    local data
    data="$(cat)"

    if [[ "${HAS_GUM}" = true ]]; then
        printf '%s\n' "${data}" | gum table --print \
            --separator=$'\t' \
            --border.foreground 240 | sed $'s/\033\\[1m//g'
    else
        printf '%s\n' "${data}" | column -t -s $'\t'
    fi
}

# Check if a user file is symlinked to Sparkdock's default
# Usage: check_sparkdock_symlink <user_file> <sparkdock_file>
# Returns:
#   0 - Managed by Sparkdock (symlinked to our file)
#   1 - Custom configuration (user's file or external symlink)
#   2 - Does not exist (needs setup)
check_sparkdock_symlink() {
    local user_file="$1"
    local sparkdock_file="$2"

    if [[ ! -e "${user_file}" ]]; then
        return 2
    fi

    if [[ -L "${user_file}" ]]; then
        local link_target
        link_target="$(readlink "${user_file}")"
        if [[ "${link_target}" == "${sparkdock_file}" ]]; then
            return 0
        fi
    fi
    return 1
}

# Print configuration status message
# Args: program_name, status (0=managed, 1=custom, 2=not exists), user_file, sparkdock_file, config_name
print_config_status() {
    local program_name="${1}"
    local status="${2}"
    local user_file="${3}"
    local sparkdock_file="${4}"
    local config_name="${5}"
    local prefix=""

    if [[ -n "${program_name}" ]]; then
        prefix="${program_name}: "
    fi

    if [[ ${status} -eq 0 ]]; then
        echo "ℹ️ ${prefix}managed ${config_name} (auto-updates with Sparkdock)"
    else
        echo "ℹ️ ${prefix}custom ${config_name} detected, this file cannot be managed, skipping."
        echo "💡 ${prefix}to use Sparkdock defaults: rm ${user_file} && ln -s ${sparkdock_file} ${user_file}"
    fi
}

# Print setup completion message for newly created config files
# Usage: print_setup_complete <user_file> <sparkdock_file> <extra_info>
# extra_info: Optional additional info (e.g., "Based on Catppuccin color scheme")
print_setup_complete() {
    local user_file="$1"
    local sparkdock_file="$2"
    local extra_info="${3:-}"

    echo ""
    echo "💡 This uses Sparkdock's default (auto-updates with Sparkdock)"
    echo "💡 To customize: rm ${user_file} && cp ${sparkdock_file} ${user_file}"
    if [[ -n "${extra_info}" ]]; then
        echo "💡 ${extra_info}"
    fi
}

# Create a timestamped backup of a file
# Usage: sparkdock_backup_file <file_path>
# Returns: The backup file path via stdout
sparkdock_backup_file() {
    local file_path="$1"
    local backup_file
    backup_file="${file_path}.backup.$(date +%Y%m%d%H%M%S)"

    cp "${file_path}" "${backup_file}"
    echo "✅ Backup created: ${backup_file}"
    echo ""

    # Return the backup file path for potential use
    echo "${backup_file}"
}

sparkdock_has_starship() {
    if grep -qE "starship init (zsh|bash)" "${1}"; then
        return 0
    else
        return 1
    fi
}

sparkdock_has_omz() {
    if grep -qE "(source.*oh-my-zsh\.sh|ZSH=)" "${1}"; then
        return 0
    else
        return 1
    fi
}

sparkdock_has_atuin() {
    if grep -qE "atuin init (zsh|bash)" "${1}"; then
        return 0
    else
        return 1
    fi
}

sparkdock_has_fzf() {
    if grep -qE "(\[ -f.*fzf\.zsh \]|source.*fzf)" "${1}"; then
        return 0
    else
        return 1
    fi
}

# Compute default values for shell enhancements based on existing configuration
# Arguments:
#   $1 - Path to user's zshrc
# Sets global variables: DEFAULT_STARSHIP, DEFAULT_FZF, DEFAULT_ATUIN
sparkdock_compute_defaults() {
    local zshrc_file="$1"

    HAS_OMZ=false
    HAS_STARSHIP=false
    HAS_ATUIN=false
    HAS_FZF=false

    if [[ -f "${zshrc_file}" ]]; then
        if sparkdock_has_omz "${zshrc_file}"; then
            HAS_OMZ=true
        fi
        if sparkdock_has_starship "${zshrc_file}"; then
            HAS_STARSHIP=true
        fi
        if sparkdock_has_atuin "${zshrc_file}"; then
            HAS_ATUIN=true
        fi
        if sparkdock_has_fzf "${zshrc_file}"; then
            HAS_FZF=true
        fi
    fi

    DEFAULT_STARSHIP="1"
    DEFAULT_FZF="1"
    DEFAULT_ATUIN="0"

    if [[ "${HAS_STARSHIP}" == "true" ]]; then
        DEFAULT_STARSHIP="0"
    fi

    if [[ "${HAS_ATUIN}" == "true" ]]; then
        DEFAULT_ATUIN="0"
        DEFAULT_FZF="0"
    fi

    if [[ "${HAS_FZF}" == "true" ]]; then
        DEFAULT_FZF="0"
    fi
}

# Write the Sparkdock shell configuration block to a file
# Arguments:
#   $1 - Path to the zshrc file to append to
sparkdock_write_shell_config() {
    local zshrc_file="$1"

    # Create backup
    sparkdock_backup_file "${zshrc_file}" > /dev/null

    # Compute defaults first
    sparkdock_compute_defaults "${zshrc_file}"

    # The ${SPARKDOCK_ENABLE_*:-default} expansions are written literally, so
    # .zshrc keeps any value set before the block runs. They are not exported, so
    # a child shell does not inherit a value that .zshrc no longer sets.
    # shellcheck disable=SC2016
    {
        echo ""
        echo "# Sparkdock shell enhancements"
        echo "if [ -f \"${SPARKDOCK_ROOT}/config/shell/sparkdock.zshrc\" ]; then"
        printf '    SPARKDOCK_ENABLE_STARSHIP="${SPARKDOCK_ENABLE_STARSHIP:-%s}"\n' "${DEFAULT_STARSHIP}"
        printf '    SPARKDOCK_ENABLE_FZF="${SPARKDOCK_ENABLE_FZF:-%s}"\n' "${DEFAULT_FZF}"
        printf '    SPARKDOCK_ENABLE_ATUIN="${SPARKDOCK_ENABLE_ATUIN:-%s}"\n' "${DEFAULT_ATUIN}"
        echo "    source \"${SPARKDOCK_ROOT}/config/shell/sparkdock.zshrc\""
        echo "fi"
    } >> "${zshrc_file}"
}

# Create the user shell folder and explain how to list, turn off and add aliases.
sparkdock_print_alias_help() {
    mkdir -p "${HOME}/.config/spark/shell"
    echo "💡 Aliases:"
    echo "   See them all:   sparkdock-aliases"
    echo "   Turn some off:  add their names to ~/.config/spark/shell/disabled-aliases, one per line:"
    echo "                     ls"
    echo "                     cat"
    echo "   Add your own:   ~/.config/spark/shell/custom.zsh"
    echo "   Then run:       exec zsh"
}

# Warns when the terminal uses the agent the oh-my-zsh ssh-agent plugin started
# itself, while the login session has its own agent (launchd on macOS, the
# desktop keyring on Linux): apps such as Docker Desktop use the session agent,
# so they miss the keys added in the terminal.
sparkdock_print_ssh_agent_status() {
    local session_sock=""
    local env_file

    if [[ -n "${SSH_CONNECTION:-}" || -z "${SSH_AUTH_SOCK:-}" ]]; then
        return 0
    fi
    if [[ "$(uname -s)" == "Darwin" ]]; then
        session_sock="$(find /var/run/ /private/tmp/ -maxdepth 2 -path '*/com.apple.launchd.*/Listeners' -user "$(id -u)" 2>/dev/null | head -n 1 || true)"
    elif command -v systemctl >/dev/null 2>&1; then
        session_sock="$(systemctl --user show-environment 2>/dev/null | sed -n 's/^SSH_AUTH_SOCK=//p' || true)"
    fi
    if [[ -z "${session_sock}" || "${session_sock}" == "${SSH_AUTH_SOCK}" ]]; then
        return 0
    fi

    for env_file in "${HOME}"/.ssh/environment-*; do
        if [[ -f "${env_file}" ]] && grep -qF "SSH_AUTH_SOCK=${SSH_AUTH_SOCK};" "${env_file}"; then
            echo "  🟡 ssh-agent: the terminal uses the oh-my-zsh plugin's own agent, so apps such as Docker Desktop miss its keys"
            echo "     Fix: zstyle :omz:plugins:ssh-agent honor-existing yes, set in ~/.zshrc before oh-my-zsh loads (see the shell README)"
            return 0
        fi
    done
}

# Print shared shell enable overview and compute defaults.
# Arguments:
#   $1 - Path to user's zshrc
#   $2 - (optional) Print next steps prompt ("yes" | "no"), defaults to "yes"
sparkdock_print_shell_overview() {
    local zshrc_file="$1"
    local show_next_steps="${2:-yes}"

    # Compute defaults first
    sparkdock_compute_defaults "${zshrc_file}"

    echo ""
    log_section "✨ Sparkdock Shell Enhancement Installer"
    echo ""

    echo "Included capabilities:"
    echo ""
    echo "  • Modern aliases: ls→eza, cat→bat, cd→zoxide, img2terminal (chafa)"
    echo "    (list them with sparkdock-aliases, turn any off in ~/.config/spark/shell/disabled-aliases)"
    echo "  • Toolchain on PATH: fd, ripgrep, oh-my-zsh"
    echo "  • Optional modules (managed via SPARKDOCK_ENABLE_*):"
    echo "    - starship prompt — https://starship.rs"
    echo "    - fzf fuzzy finder — https://github.com/junegunn/fzf"
    echo "    - atuin history sync — https://atuin.sh"
    echo "    (defaults: starship=ON, fzf=ON, atuin=OFF — override by setting SPARKDOCK_ENABLE_* before sourcing)"
    echo "  • Profiles Sparkdock keeps in sync (only if not already present):"
    echo "    - ~/.config/ghostty/config"
    echo "    - ~/.config/eza/theme.yml"
    echo "    - ~/.config/starship.toml (when starship is enabled)"
    echo ""

    echo "Detected shell configuration (${zshrc_file}):"
    if [[ "${HAS_OMZ}" == "true" ]]; then
        echo "  🟢 oh-my-zsh: detected — Sparkdock retains your plugin setup"
    else
        echo "  ⚪ oh-my-zsh: not detected — run 'sjust shell-omz-setup' to install (Sparkdock keeps defaults otherwise)"
    fi

    if [[ "${HAS_STARSHIP}" == "true" ]]; then
        echo "  🟢 starship: detected — Sparkdock skips its prompt initialization"
    else
        echo "  ⚪ starship: not detected — default SPARKDOCK_ENABLE_STARSHIP=1 (prompt turns ON unless you set it to 0)"
    fi

    if [[ "${HAS_ATUIN}" == "true" ]]; then
        echo "  🟢 atuin: detected — Sparkdock leaves SPARKDOCK_ENABLE_ATUIN=0 (history stays opt-in)"
        echo "  🟡 fzf: managed by atuin — Sparkdock sets SPARKDOCK_ENABLE_FZF=0 to avoid conflicts"
    else
        echo "  ⚪ atuin: not detected — default SPARKDOCK_ENABLE_ATUIN=0 (set to 1 before sourcing to enable history sync)"
    fi

    if [[ "${HAS_FZF}" == "true" ]]; then
        echo "  🟢 fzf: detected — existing setup is left untouched (Sparkdock leaves SPARKDOCK_ENABLE_FZF=0)"
    elif [[ "${HAS_ATUIN}" != "true" ]]; then
        echo "  ⚪ fzf: not detected — default SPARKDOCK_ENABLE_FZF=1 (fuzzy finder turns ON unless you set it to 0)"
    fi

    sparkdock_print_ssh_agent_status

    if [[ "$(uname -s)" == "Darwin" ]]; then
        if [[ -f "${HOME}/.ssh/config" ]] && grep -qF "# BEGIN sparkdock ssh-keychain" "${HOME}/.ssh/config"; then
            echo "  🟢 SSH keys: loaded from the Keychain on first use (sjust shell-ssh-keychain-disable to remove)"
        else
            echo "  ⚪ SSH keys: not loaded from the Keychain — run 'sjust shell-ssh-keychain-enable' to load them on first use"
        fi
    fi

    echo ""
    echo "📚 Reference files:"
    echo "   • Primary config: ${SPARKDOCK_ROOT}/config/shell/sparkdock.zshrc"
    echo "   • Documentation:  ${SPARKDOCK_ROOT}/config/shell/README.md"
    echo "   • Alias catalog:  ${SPARKDOCK_ROOT}/config/shell/aliases.zsh"
    echo ""
    echo "✏️ Personal overrides (auto-sourced after Sparkdock):"
    echo "   ~/.config/spark/shell/custom.zsh      — personal aliases and exports (single file)"
    echo "   ~/.config/spark/shell/custom.d/*.zsh  — drop-in snippets for MDM/tool-managed config"
    echo "                                           (each owner manages its own file; sourced after custom.zsh)"
    echo ""
    echo "Block to be appended to ${zshrc_file}:"
    echo ""
    echo "+ if [ -f \"${SPARKDOCK_ROOT}/config/shell/sparkdock.zshrc\" ]; then"
    echo "+     SPARKDOCK_ENABLE_STARSHIP=\"\${SPARKDOCK_ENABLE_STARSHIP:-${DEFAULT_STARSHIP}}\""
    echo "+     SPARKDOCK_ENABLE_FZF=\"\${SPARKDOCK_ENABLE_FZF:-${DEFAULT_FZF}}\""
    echo "+     SPARKDOCK_ENABLE_ATUIN=\"\${SPARKDOCK_ENABLE_ATUIN:-${DEFAULT_ATUIN}}\""
    echo "+     source \"${SPARKDOCK_ROOT}/config/shell/sparkdock.zshrc\""
    echo "+     # Set SPARKDOCK_ENABLE_* above this block to change defaults"
    echo "+ fi"
    echo ""

    if [[ "${show_next_steps}" == "yes" ]]; then
        echo "Proceed with installation by pressing \"y\", or cancel with \"n\"."
        echo "To revisit this summary at any time, run: sjust shell-info"
        echo ""
    fi
}

# Setup Ghostty configuration using config-file directive
# This creates a two-file setup: main config + user overrides file.
# This ensures proper load order per Ghostty's documentation:
# 1. Main config is parsed (including config-file directives)
# 2. Sparkdock base config is loaded (first config-file)
# 3. User overrides are loaded (second config-file = user)
# Arguments: None (uses standard paths)
sparkdock_setup_ghostty_config() {
    local USER_CONFIG="${HOME}/.config/ghostty/config"
    local USER_OVERRIDES="${HOME}/.config/ghostty/user"
    local SPARKDOCK_CONFIG="${SPARKDOCK_ROOT}/config/shell/config/ghostty/config"

    # Check if user config already exists and is not empty
    if [[ -f "${USER_CONFIG}" && -s "${USER_CONFIG}" ]]; then
        # Check if it's a symlink
        if [[ -L "${USER_CONFIG}" ]]; then
            echo "⚠️  Ghostty config is a symlink, removing to create config-file based setup..."
            rm "${USER_CONFIG}"
        else
            # Check if it already has the proper two-file setup
            if grep -qE "config-file = \??user" "${USER_CONFIG}" 2>/dev/null; then
                echo "✅ Ghostty config already properly configured with two-file setup"
                echo "📄 Main config: ${USER_CONFIG}"
                echo "📄 User overrides: ${USER_OVERRIDES}"
                echo "📄 Sparkdock config: ${SPARKDOCK_CONFIG}"
                echo ""
                echo "ℹ️  You can customize your Ghostty configuration by editing:"
                echo "   ${USER_OVERRIDES}"
                echo ""
                echo "   Any settings you add will override Sparkdock defaults."
                return 0
            else
                echo "✅ Ghostty config already exists (user-managed)"
                echo "📄 Config location: ${USER_CONFIG}"
                echo ""
                echo "ℹ️  To use Sparkdock's managed Ghostty configuration, follow these steps:"
                echo ""
                echo "   1. Move your current customizations to the overrides file:"
                echo "      cp ${USER_CONFIG} ${USER_OVERRIDES}"
                echo ""
                echo "   2. Replace the contents of ${USER_CONFIG} with:"
                echo "      config-file = ${SPARKDOCK_CONFIG}"
                echo "      config-file = ?user"
                echo ""
                echo "   This loads Sparkdock defaults first, then your overrides from the 'user' file."
                echo "   The '?' prefix means the overrides file is optional (no error if missing)."
                echo "   See: https://ghostty.org/docs/config#splitting-into-multiple-files"
                return 0
            fi
        fi
    fi

    # Create new config with two config-file directives
    echo "📦 Setting up Ghostty configuration with two-file setup..."
    mkdir -p "$(dirname "${USER_CONFIG}")"

    cat > "${USER_CONFIG}" << EOF
# Ghostty Configuration
# This file loads Sparkdock's base configuration and allows you to override settings.
# Documentation: https://ghostty.org/docs/config

# Load Sparkdock base configuration
config-file = ${SPARKDOCK_CONFIG}

# Load user configuration/overrides (? prefix = optional, no error if missing)
config-file = ?user
EOF

    # Create user overrides file
    cat > "${USER_OVERRIDES}" << 'EOF'
# Ghostty User Overrides
# Add your custom overrides below this line.
# These settings will override Sparkdock defaults.
# Documentation: https://ghostty.org/docs/config
#
# Example:
# font-size = 16
# theme = Nord
EOF

    echo "✅ Ghostty config created at ${USER_CONFIG}"
    echo "✅ User overrides file created at ${USER_OVERRIDES}"
    echo "📄 Sparkdock config: ${SPARKDOCK_CONFIG}"
    echo ""
    echo "ℹ️  Configuration uses two-file setup for proper override support:"
    echo "   - Base settings loaded from: ${SPARKDOCK_CONFIG}"
    echo "   - Customize by editing: ${USER_OVERRIDES}"
    echo "   - Your settings in '?user' file override Sparkdock defaults"
    echo "   - Changes reload automatically in Ghostty"
}

# Picks which Command Line Tools package to install from a `softwareupdate --list`
# listing: the newest offered, which is the release Homebrew treats as current.
# Usage: clt_pick_softwareupdate_label <update_list>
clt_pick_softwareupdate_label() {
    local update_list="$1"
    local labels versioned

    labels="$(printf '%s\n' "${update_list}" \
        | sed -n 's/^[[:space:]]*\*\{0,1\}[[:space:]]*Label:[[:space:]]*//p' \
        | grep 'Command Line Tools for Xcode' || true)"
    if [[ -z "${labels}" ]]; then
        return 1
    fi

    # Each label carries its version, e.g. "Command Line Tools for Xcode 26.6-26.6".
    versioned="$(printf '%s\n' "${labels}" | awk '
        { if (match($0, /[0-9]+\.[0-9]+/)) print substr($0, RSTART, RLENGTH) "\t" $0 }
    ')"
    printf '%s\n' "${versioned}" | sort -t. -k1,1n -k2,2n | tail -n 1 | cut -f2-
}

# Reject missing, unreadable, or older compilers before starting a menu bar build.
check_swift_minimum_version() {
    local minimum="${1}" output actual major minor patch required_major required_minor required_patch
    if [[ ! "${minimum}" =~ ^([0-9]+)\.([0-9]+)(\.([0-9]+))?$ ]]; then
        printf 'Invalid minimum Swift version: %s\n' "${minimum}" >&2
        return 1
    fi
    required_major="${BASH_REMATCH[1]}"
    required_minor="${BASH_REMATCH[2]}"
    required_patch="${BASH_REMATCH[4]:-0}"
    if ! output="$(swift --version 2>&1)"; then
        printf 'Swift %s or newer is required; swift --version failed: %s\n' "${minimum}" "${output}" >&2
        return 1
    fi
    if [[ ! "${output}" =~ Swift[[:space:]]version[[:space:]]([0-9]+)\.([0-9]+)(\.([0-9]+))? ]]; then
        printf 'Cannot read the Swift compiler version; require %s or newer: %s\n' "${minimum}" "${output}" >&2
        return 1
    fi
    actual="${BASH_REMATCH[0]}"
    major="${BASH_REMATCH[1]}"
    minor="${BASH_REMATCH[2]}"
    patch="${BASH_REMATCH[4]:-0}"
    if (( 10#${major} > 10#${required_major} ||
          (10#${major} == 10#${required_major} && 10#${minor} > 10#${required_minor}) ||
          (10#${major} == 10#${required_major} && 10#${minor} == 10#${required_minor} && 10#${patch} >= 10#${required_patch}) )); then
        return 0
    fi
    printf '%s is too old; Sparkdock Manager requires Swift %s or newer. Update Command Line Tools or select a supported Xcode toolchain.\n' "${actual}" "${minimum}" >&2
    return 1
}

# Install one advertised CLT package and retain existing tools until verification succeeds.
clt_install_softwareupdate() (
    set -euo pipefail
    local marker updates label diagnosis backup="" previous_developer="" installation_started=false
    local clt_dir=/Library/Developer/CommandLineTools
    marker=/tmp/.com.apple.dt.CommandLineTools.installondemand.in-progress
    previous_developer="$(xcode-select -p 2>/dev/null || true)"

    # shellcheck disable=SC2329
    cleanup_clt_install() {
        local result=$?
        trap - EXIT
        sudo rm -f "${marker}"
        if [[ "${result}" -ne 0 && "${installation_started}" == true ]]; then
            sudo rm -rf "${clt_dir}"
            if [[ -n "${backup}" && -d "${backup}" ]]; then
                sudo mv "${backup}" "${clt_dir}"
                echo "Restored the previous Command Line Tools" >&2
            fi
            if [[ -n "${previous_developer}" ]]; then
                sudo xcode-select -s "${previous_developer}"
            else
                sudo xcode-select --reset
            fi
        fi
        if [[ "${result}" -eq 0 && -n "${backup}" && -d "${backup}" ]]; then
            sudo rm -rf "${backup}"
        fi
        exit "${result}"
    }
    trap cleanup_clt_install EXIT
    sudo touch "${marker}"
    updates="$(softwareupdate --list)"
    if ! label="$(clt_pick_softwareupdate_label "${updates}")" || [[ -z "${label}" ]]; then
        echo "Software Update offers no Command Line Tools package" >&2
        return 1
    fi
    if [[ -d "${clt_dir}" ]]; then
        backup="${clt_dir}.broken-$(date +%Y%m%d%H%M%S)-$$"
        sudo mv "${clt_dir}" "${backup}"
    fi
    installation_started=true
    printf 'Installing Command Line Tools: %s\n' "${label}"
    sudo softwareupdate -i "${label}"
    sudo xcode-select -s "${clt_dir}"
    sudo rm -f "${marker}"
    # shellcheck source=../../bin/common/utils.sh
    source "${SPARKDOCK_ROOT}/bin/common/utils.sh"
    if ! diagnosis="$(SPARKDOCK_SWIFT_BIN="${clt_dir}/usr/bin/swift" SPARKDOCK_SWIFTC_BIN="${clt_dir}/usr/bin/swiftc" check_clt_health)"; then
        printf '%s\n' "${diagnosis}" >&2
        return 1
    fi
)

# Checks that the menu bar LaunchAgent actually runs after a start. launchctl
# bootstrap/enable/kickstart exit 0 even when the program aborts right after
# launch, so the start commands must not report success from those alone.
# Prints a diagnosis with the last exit code when the agent is not running.
# Usage: menubar_agent_verify_running [settle_seconds]
menubar_agent_verify_running() {
    local settle="${1:-3}"
    local service print_output state last_exit
    service="gui/$(id -u)/com.sparkfabrik.sparkdock.menubar"

    # A launch abort happens within the first second; give it time to show.
    sleep "${settle}"

    print_output="$(launchctl print "${service}" 2>&1)" || {
        echo "❌ Menu bar LaunchAgent is not loaded: ${print_output}"
        return 1
    }
    state="$(printf '%s\n' "${print_output}" | sed -n -E 's/^[[:space:]]*state = (.*)$/\1/p' | head -n 1)"
    if [[ "${state}" == "running" ]]; then
        return 0
    fi

    last_exit="$(printf '%s\n' "${print_output}" | sed -n -E 's/^[[:space:]]*last exit code = (.*)$/\1/p' | head -n 1)"
    echo "❌ Menu bar LaunchAgent is loaded but not running (state: ${state:-unknown}, last exit code: ${last_exit:-unknown})"
    echo "💡 Run '/opt/homebrew/bin/sparkdock-manager' in a terminal to see why it exits"
    return 1
}

# Stop installed copies without terminating development bundles in other directories.
menubar_stop_installed_processes() {
    local pid command executable elapsed remaining pids=""
    while read -r pid command; do
        for executable in /opt/homebrew/bin/sparkdock-manager /usr/local/bin/sparkdock-manager "${HOME}/Applications/Sparkdock Manager.app/Contents/MacOS/sparkdock-manager"; do
            # Match argv[0], including spaces in the bundle path, with an argument boundary.
            if [[ "${command}" == "${executable}" || "${command}" == "${executable} "* ]]; then
                kill -TERM "${pid}" 2>/dev/null || true
                pids="${pids} ${pid}"
                break
            fi
        done
    done < <(ps -axww -o pid=,command=)

    for ((elapsed = 0; elapsed < 5; elapsed++)); do
        remaining=""
        for pid in ${pids}; do
            if kill -0 "${pid}" 2>/dev/null; then
                remaining="${remaining} ${pid}"
            fi
        done
        [[ -n "${remaining}" ]] || return 0
        pids="${remaining}"
        sleep 1
    done
    for pid in ${pids}; do
        kill -KILL "${pid}" 2>/dev/null || true
    done
    for ((elapsed = 0; elapsed < 5; elapsed++)); do
        remaining=""
        for pid in ${pids}; do
            if kill -0 "${pid}" 2>/dev/null; then
                remaining="${remaining} ${pid}"
            fi
        done
        [[ -n "${remaining}" ]] || return 0
        pids="${remaining}"
        sleep 1
    done
    printf 'Menu bar processes did not exit:%s\n' "${remaining}" >&2
    return 1
}
