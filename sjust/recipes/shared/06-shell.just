# vim: set ft=make :

# Sparkdock root, resolved from this recipe file's location.
# shared/06-shell.just lives at <sparkdock_root>/sjust/recipes/shared/
_sparkdock_root := clean(source_directory() / "../../..")

# Enable Sparkdock shell enhancements in your zshrc.
# Pass "force" as argument to override declined state: sjust shell-enable force
[group('shell')]
shell-enable $force="false":
    #!/usr/bin/env bash
    set -euo pipefail
    export SPARKDOCK_ROOT="{{_sparkdock_root}}"
    source "{{source_directory()}}/../../libs/libshell.sh"

    ZSHRC_FILE="${HOME}/.zshrc"
    DECLINED_FILE="${HOME}/.config/spark/.shell-enable-declined"

    # Create zshrc if it doesn't exist
    touch "${ZSHRC_FILE}"

    # Check if user previously declined (unless force is true)
    if [[ -f "${DECLINED_FILE}" ]] && [[ "${force}" != "force" ]]; then
        echo "ℹ️ You previously declined to enable Sparkdock shell enhancements"
        echo "💡 To enable anyway, run: sjust shell-enable force"
        exit 0
    fi

    # Remove declined file if forcing installation
    if [[ -f "${DECLINED_FILE}" ]] && [[ "${force}" == "force" ]]; then
        rm -f "${DECLINED_FILE}"
        echo "🔄 Removed declined marker, proceeding with installation..."
        echo ""
    fi

    # Check if already enabled, at any path: a hand-written block can source
    # Sparkdock through a symlink such as /opt/sparkdock.
    if grep -qE '^[^#]*/config/shell/sparkdock\.zshrc' "${ZSHRC_FILE}"; then
        echo "ℹ️  Sparkdock shell enhancements are already enabled in ${ZSHRC_FILE}"
        echo ""
        echo "If you want reinstall again:"
        echo "  1) Run 'sjust shell-disable' to remove existing configuration"
        echo "  2) Run 'sjust shell-enable' to enable again"
        echo ""
        sparkdock_print_alias_help
        exit 0
    fi

    sparkdock_print_shell_overview "${ZSHRC_FILE}"

    read -p "Do you want to enable Sparkdock shell enhancements? (y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Nn]$ ]]; then
        echo "❌ Shell enhancement setup cancelled"
        echo ""
        mkdir -p "${HOME}/.config/spark"
        touch "${DECLINED_FILE}"
        echo "💡 If you change your mind later, run: sjust shell-enable force"
        exit 0
    fi

    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        echo "❌ Invalid response. Please run the command again and answer 'y' or 'n'"
        exit 1
    fi

    # Install oh-my-zsh if not already installed
    if [[ ! -d "$HOME/.oh-my-zsh" ]]; then
        echo ""
        echo "📦 Installing oh-my-zsh..."
        just --justfile "{{justfile()}}" shell-omz-setup
        echo ""
    fi

    sparkdock_write_shell_config "${ZSHRC_FILE}"
    echo "✅ Sparkdock shell enhancements enabled in ${ZSHRC_FILE}"
    echo ""

    # Setup configurations for tools
    just --justfile "{{justfile()}}" shell-starship-setup 2>/dev/null || true
    just --justfile "{{justfile()}}" shell-eza-setup 2>/dev/null || true
    just --justfile "{{justfile()}}" shell-ghostty-setup 2>/dev/null || true

    echo "💡 Run 'source ~/.zshrc' or restart your terminal to activate"
    echo ""
    sparkdock_print_alias_help

# Disable Sparkdock shell enhancements from your zshrc.
[group('shell')]
shell-disable:
    #!/usr/bin/env bash
    set -euo pipefail
    export SPARKDOCK_ROOT="{{_sparkdock_root}}"
    source "{{source_directory()}}/../../libs/libshell.sh"

    ZSHRC_FILE="${HOME}/.zshrc"

    # Same check as shell-enable, so the two commands always agree.
    if ! SPARKDOCK_LINES="$(grep -nE '^[^#]*/config/shell/sparkdock\.zshrc' "${ZSHRC_FILE}")"; then
        echo "ℹ️  Sparkdock shell enhancements are not enabled in ${ZSHRC_FILE}"
        exit 0
    fi

    # Only the block written by shell-enable can be removed safely.
    if ! grep -A1 '^# Sparkdock shell enhancements$' "${ZSHRC_FILE}" | grep -q '/config/shell/sparkdock\.zshrc'; then
        echo "ℹ️  Sparkdock shell enhancements are enabled in ${ZSHRC_FILE} by a block you wrote yourself:"
        echo ""
        printf '%s\n' "${SPARKDOCK_LINES}" | sed 's/^/  /'
        echo ""
        echo "Nothing was changed. To disable them:"
        echo "  1) Remove that block from ${ZSHRC_FILE}"
        echo "  2) Restart your terminal"
        exit 0
    fi

    # Create a backup
    BACKUP_FILE=$(sparkdock_backup_file "${ZSHRC_FILE}" | grep '^/' | head -n 1)

    # Remove the entire Sparkdock configuration block from zshrc
    # This removes the comment line and the entire if block
    sed -i.tmp -e '/# Sparkdock shell enhancements/,/^fi$/d' "${ZSHRC_FILE}"
    rm -f "${ZSHRC_FILE}.tmp"

    echo "✅ Sparkdock shell enhancements disabled from ${ZSHRC_FILE}"
    echo "💡 You can remove \"~/.oh-my-zsh\" if you no longer need it."
    echo "💡 Backup saved to ${BACKUP_FILE}"
    echo "💡 Run 'source ~/.zshrc' or restart your terminal to deactivate"

# Load SSH key passphrases from the macOS Keychain into the session agent.
[group('shell')]
shell-ssh-keychain-enable:
    #!/usr/bin/env bash
    set -euo pipefail
    export SPARKDOCK_ROOT="{{_sparkdock_root}}"
    source "{{source_directory()}}/../../libs/libshell.sh"

    if [[ "$(uname -s)" != "Darwin" ]]; then
        echo "ℹ️  The Keychain exists only on macOS: nothing to do"
        exit 0
    fi

    SSH_CONFIG="${HOME}/.ssh/config"
    MARKER_BEGIN="# BEGIN sparkdock ssh-keychain"
    MARKER_END="# END sparkdock ssh-keychain"

    mkdir -p "${HOME}/.ssh"
    chmod 700 "${HOME}/.ssh"
    if [[ ! -f "${SSH_CONFIG}" ]]; then
        touch "${SSH_CONFIG}"
        chmod 600 "${SSH_CONFIG}"
    fi

    rm -f "${HOME}/.config/spark/.ssh-keychain-declined"
    if grep -qF "${MARKER_BEGIN}" "${SSH_CONFIG}"; then
        echo "ℹ️  The Keychain settings are already in ${SSH_CONFIG}"
        exit 0
    fi

    if [[ -s "${SSH_CONFIG}" ]]; then
        sparkdock_backup_file "${SSH_CONFIG}" > /dev/null
    fi

    # Appended last: ssh uses the first value it finds, so the user's own
    # settings earlier in the file still win.
    {
        echo ""
        echo "${MARKER_BEGIN}"
        echo "# Take key passphrases from the macOS Keychain and keep the keys in the"
        echo "# session agent, which Docker Desktop forwards to containers."
        echo "# Remove with: sjust shell-ssh-keychain-disable"
        echo "Host *"
        echo "  IgnoreUnknown UseKeychain"
        echo "  AddKeysToAgent yes"
        echo "  UseKeychain yes"
        echo "${MARKER_END}"
    } >> "${SSH_CONFIG}"

    echo "✅ Keychain settings added to ${SSH_CONFIG}"
    echo "💡 The next ssh or git command asks for the passphrase once and saves it in the Keychain."

# Ask once whether to load SSH keys from the Keychain; run by `sparkdock`.
[private]
shell-ssh-keychain-offer:
    #!/usr/bin/env bash
    set -euo pipefail
    DECLINED_FILE="${HOME}/.config/spark/.ssh-keychain-declined"

    # macOS only, interactive only, and never again once answered.
    if [[ "$(uname -s)" != "Darwin" || ! -t 0 || -f "${DECLINED_FILE}" ]]; then
        exit 0
    fi
    if [[ -f "${HOME}/.ssh/config" ]] && grep -qF "# BEGIN sparkdock ssh-keychain" "${HOME}/.ssh/config"; then
        exit 0
    fi

    echo ""
    echo "🔑 SSH keys can load from the macOS Keychain: the first ssh or git command"
    echo "   after login adds your key to the agent, which Docker Desktop containers"
    echo "   also use, with no passphrase prompt. This adds AddKeysToAgent and"
    echo "   UseKeychain to the end of ~/.ssh/config, after a backup."
    read -p "Enable it? (y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        just --justfile "{{justfile()}}" shell-ssh-keychain-enable
    elif [[ $REPLY =~ ^[Nn]$ ]]; then
        mkdir -p "${HOME}/.config/spark"
        touch "${DECLINED_FILE}"
        echo "💡 Not asked again. To enable it later, run: sjust shell-ssh-keychain-enable"
    fi

# Remove the Keychain settings added by shell-ssh-keychain-enable.
[group('shell')]
shell-ssh-keychain-disable:
    #!/usr/bin/env bash
    set -euo pipefail
    export SPARKDOCK_ROOT="{{_sparkdock_root}}"
    source "{{source_directory()}}/../../libs/libshell.sh"

    SSH_CONFIG="${HOME}/.ssh/config"
    MARKER_BEGIN="# BEGIN sparkdock ssh-keychain"
    MARKER_END="# END sparkdock ssh-keychain"

    if [[ ! -f "${SSH_CONFIG}" ]] || ! grep -qF "${MARKER_BEGIN}" "${SSH_CONFIG}"; then
        echo "ℹ️  The Keychain settings are not in ${SSH_CONFIG}"
        exit 0
    fi

    sparkdock_backup_file "${SSH_CONFIG}" > /dev/null
    sed -i.tmp -e "/^${MARKER_BEGIN}\$/,/^${MARKER_END}\$/d" "${SSH_CONFIG}"
    # Drop the blank lines left at the end of the file.
    sed -i.tmp -e :a -e '/^\n*$/{$d;N;ba' -e '}' "${SSH_CONFIG}"
    rm -f "${SSH_CONFIG}.tmp"

    echo "✅ Keychain settings removed from ${SSH_CONFIG}"
    echo "💡 Passphrases already saved stay in the Keychain."

# Show Sparkdock shell enable overview.
[group('shell')]
shell-info:
    #!/usr/bin/env bash
    set -euo pipefail
    export SPARKDOCK_ROOT="{{_sparkdock_root}}"
    source "{{source_directory()}}/../../libs/libshell.sh"
    sparkdock_print_shell_overview "${HOME}/.zshrc" "no"

# Setup oh-my-zsh and zsh plugins.
[group('shell')]
shell-omz-setup:
    #!/usr/bin/env bash
    set -euo pipefail

    SPARKDOCK_ROOT="{{_sparkdock_root}}"
    source "${SPARKDOCK_ROOT}/bin/common/logging.sh"
    log_section "Setting up oh-my-zsh and zsh plugins"
    echo ""

    # Install oh-my-zsh if not already installed
    if [[ ! -d "$HOME/.oh-my-zsh" ]]; then
        echo "📦 Installing oh-my-zsh..."

        # Download installer with integrity verification
        OMZ_INSTALL_SCRIPT="/tmp/omz-install-$$.sh"
        echo "📥 Downloading oh-my-zsh installer..."
        curl -fsSL https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master/tools/install.sh -o "${OMZ_INSTALL_SCRIPT}"

        # Show checksum for verification (shasum or sha256sum, whichever exists)
        echo "🔐 Installer SHA256 checksum:"
        if command -v shasum >/dev/null 2>&1; then
            shasum -a 256 "${OMZ_INSTALL_SCRIPT}"
        else
            sha256sum "${OMZ_INSTALL_SCRIPT}"
        fi
        echo ""
        echo "💡 You can verify this checksum at: https://github.com/ohmyzsh/ohmyzsh"
        echo ""

        # Execute the installer with KEEP_ZSHRC to preserve user's .zshrc
        KEEP_ZSHRC=yes sh "${OMZ_INSTALL_SCRIPT}" --unattended
        rm -f "${OMZ_INSTALL_SCRIPT}"

        echo "✅ oh-my-zsh installed"
    else
        # Update oh-my-zsh if already installed.
        echo "📦 Updating oh-my-zsh..."
        git -C "$HOME/.oh-my-zsh" pull --quiet
    fi

    # Create plugins directory
    PLUGINS_DIR="${HOME}/.config/spark/zsh-plugins"
    mkdir -p "${PLUGINS_DIR}"

    # Install zsh-completions
    if [[ -d "${PLUGINS_DIR}/zsh-completions" ]]; then
        echo "📦 Updating zsh-completions..."
        git -C "${PLUGINS_DIR}/zsh-completions" pull --quiet
    else
        echo "📦 Installing zsh-completions..."
        git clone --quiet https://github.com/zsh-users/zsh-completions "${PLUGINS_DIR}/zsh-completions"
    fi

    # Install zsh-autosuggestions
    if [[ -d "${PLUGINS_DIR}/zsh-autosuggestions" ]]; then
        echo "📦 Updating zsh-autosuggestions..."
        git -C "${PLUGINS_DIR}/zsh-autosuggestions" pull --quiet
    else
        echo "📦 Installing zsh-autosuggestions..."
        git clone --quiet https://github.com/zsh-users/zsh-autosuggestions "${PLUGINS_DIR}/zsh-autosuggestions"
    fi

    # Install zsh-syntax-highlighting
    if [[ -d "${PLUGINS_DIR}/zsh-syntax-highlighting" ]]; then
        echo "📦 Updating zsh-syntax-highlighting..."
        git -C "${PLUGINS_DIR}/zsh-syntax-highlighting" pull --quiet
    else
        echo "📦 Installing zsh-syntax-highlighting..."
        git clone --quiet https://github.com/zsh-users/zsh-syntax-highlighting "${PLUGINS_DIR}/zsh-syntax-highlighting"
    fi

    echo ""
    echo "📂 Creating symlinks to oh-my-zsh custom plugins..."

    # Create oh-my-zsh custom plugins directory
    mkdir -p "$HOME/.oh-my-zsh/custom/plugins"

    # Symlink plugins to oh-my-zsh
    ln -sf "${PLUGINS_DIR}/zsh-completions" "$HOME/.oh-my-zsh/custom/plugins/zsh-completions"
    ln -sf "${PLUGINS_DIR}/zsh-autosuggestions" "$HOME/.oh-my-zsh/custom/plugins/zsh-autosuggestions"
    ln -sf "${PLUGINS_DIR}/zsh-syntax-highlighting" "$HOME/.oh-my-zsh/custom/plugins/zsh-syntax-highlighting"

    echo "✅ Symlinks created"
    echo ""
    echo "✅ Setup complete!"
    echo ""
    echo "The following plugins are now available:"
    echo "  - zsh-completions"
    echo "  - zsh-autosuggestions"
    echo "  - zsh-syntax-highlighting"
    echo "  - ssh-agent (built-in to oh-my-zsh)"
    echo ""
    echo "Plugins are automatically enabled when you source sparkdock.zshrc"
    echo "Configuration is in: ${SPARKDOCK_ROOT}/config/shell/omz-init.zsh"
    echo ""
    echo "💡 To update on-my-zsh and plugins in the future, simply re-run 'sjust shell-omz-setup'"

# Setup Starship prompt configuration.
[group('shell')]
shell-starship-setup:
    @just _shell-config-setup \
        "starship" \
        "${HOME}/.config/starship.toml" \
        "{{_sparkdock_root}}/config/shell/config/starship/starship.toml" \
        "config at ~/.config/starship.toml" \
        "See https://starship.rs/config/ for configuration options"

# Setup eza theme configuration.
[group('shell')]
shell-eza-setup:
    @just _shell-config-setup \
        "eza" \
        "${HOME}/.config/eza/theme.yml" \
        "{{_sparkdock_root}}/config/shell/config/eza/theme.yml" \
        "theme at ~/.config/eza/theme.yml" \
        "Based on Catppuccin color scheme"

# Generic configuration setup helper.
_shell-config-setup tool_name config_path sparkdock_path config_description setup_info:
    #!/usr/bin/env bash
    export SPARKDOCK_ROOT="{{_sparkdock_root}}"
    source "{{source_directory()}}/../../libs/libshell.sh"

    USER_CONFIG="{{config_path}}"
    SPARKDOCK_CONFIG="{{sparkdock_path}}"

    check_sparkdock_symlink "${USER_CONFIG}" "${SPARKDOCK_CONFIG}"
    status=$?

    if [[ ${status} -ne 2 ]]; then
        print_config_status "{{tool_name}}" "${status}" "${USER_CONFIG}" "${SPARKDOCK_CONFIG}" "{{config_description}}"
        echo ""
        exit 0
    fi

    echo "📦 Setting up default {{tool_name}} config..."
    mkdir -p "$(dirname "${USER_CONFIG}")"
    ln -sf "${SPARKDOCK_CONFIG}" "${USER_CONFIG}"
    echo "✅ Default {{tool_name}} config symlinked to ${USER_CONFIG}"
    print_setup_complete "${USER_CONFIG}" "${SPARKDOCK_CONFIG}" "{{setup_info}}"

# Load Sparkdock's Ghostty defaults, with your settings in ~/.config/ghostty/user on top.
[group('shell')]
shell-ghostty-setup mode="":
    #!/usr/bin/env bash
    export SPARKDOCK_ROOT="{{_sparkdock_root}}"
    source "{{source_directory()}}/../../libs/libshell.sh"
    sparkdock_setup_ghostty_config "{{mode}}"
