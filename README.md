# Sparkdock

[![Test Ansible Playbook](https://github.com/sparkfabrik/sparkdock/actions/workflows/test-ansible-playbook.yml/badge.svg)](https://github.com/sparkfabrik/sparkdock/actions/workflows/test-ansible-playbook.yml)
[![Ask DeepWiki](https://deepwiki.com/badge.svg)](https://deepwiki.com/sparkfabrik/sparkdock)

Sparkdock is an automated macOS development environment provisioner built with Ansible. It provides a consistent, reproducible setup for development workstations with containerized workflows and modern tooling.

## Features

### Applications & Tools

**GUI Applications:**

- Docker Desktop, Google Chrome, Visual Studio Code, Visual Studio Code Insiders
- iTerm2, Ghostty terminal, Slack, Zoom
- Maccy clipboard manager, MonitorControl
- ChatGPT desktop (Codex desktop), opt-in only: see [ChatGPT desktop](#chatgpt-desktop-opt-in)
- Homebrew desktop app (BrewUI), opt-in only: see [Homebrew desktop app](#homebrew-desktop-app-opt-in)

**Development Tools:**

- **Languages**: Node.js 20, PHP 8.2, Go, Python 3
- **Version Control**: Git with credential manager, GitHub CLI, GitLab CLI
- **Cloud/Container**: AWS CLI, Kubernetes CLI (kubectl), k9s, Docker credential helper
- **Container Development**: Kind, Kubectx, Skaffold, Stern
- **AI Coding**: OpenSpec (spec-driven development for AI assistants)

**System Utilities:**

- **Modern Shell Tools**: eza (ls), fd (find), ripgrep (grep), bat (cat), zoxide (cd)
- **Shell Enhancement**: Atuin (shell history), fzf (fuzzy finder), thefuck (command correction)
- **Terminal Tools**: tmux, upterm, watch, jq, jless
- **System Info**: fastfetch, mactop
- **Fonts**: Nerd Fonts (Droid Sans Mono, Inconsolata, Fira Code)

### HTTP Proxy System

Integrated [SparkFabrik HTTP Proxy](https://github.com/sparkfabrik/http-proxy) providing:

- Automatic DNS resolution for `.loc` domains
- Local SSL certificates via mkcert
- Containerized reverse proxy with Traefik
- Monitoring dashboards (Grafana + Prometheus)

### Task Automation

**SparkJust (sjust)** - Custom task runner with commands for:

- Docker management (start/stop containers, cleanup)
- HTTP proxy control
- System updates and maintenance
- Package management
- Idempotent macOS system defaults (`sjust macos-defaults`) with snapshot/undo

## Installation

### Quick Install

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/sparkfabrik/sparkdock/master/bin/install.macos)
```

Fresh setup installs one Command Line Tools package selected from Software Update and verifies its health before installing Homebrew. It does not run the graphical CLT installer or accept an Xcode license. CI keeps its existing CLT installation.

### System Requirements

**Operating System:**

- macOS Tahoe (26.x)
- macOS 27.x
- Apple Silicon only

**Hardware Requirements:**

- At least 8GB RAM recommended (16GB for heavy development workloads)
- Minimum 10GB free disk space (20GB+ recommended for full development environment)
- Stable internet connection for package downloads

**User Requirements:**

- Administrator privileges (required for system-level configurations)
- Command line familiarity (basic terminal usage)

**Network Requirements:**

- Access to GitHub, Homebrew, and Docker Hub repositories

### What Gets Installed

The installation process:

1. **System Prerequisites**: Xcode Command Line Tools, Homebrew
2. **Base Tools**: Git, curl, Python 3, Ansible
3. **Sparkdock Repository**: Cloned to `/opt/sparkdock`
4. **Applications & Tools**: All packages from the configuration
5. **HTTP Proxy System**: Configured and ready to use
6. **Task Runner**: sjust command available system-wide
7. **macOS System Defaults**: Curated developer-oriented preferences (idempotent, snapshot/undo)
8. **Update Service**: Automatic update checking via launchd

## Usage

### Main Command

Run the provisioner to configure your system:

```bash
sparkdock
```

### Upgrade Sparkdock

To update an existing Sparkdock installation, either re-run the full provisioner or use the dedicated SparkJust task:

```bash
sparkdock
# or
cd /opt/sparkdock
sjust sparkdock-upgrade
```

`sjust sparkdock-upgrade` refreshes the repository, ensures SparkJust is installed, and applies the latest configuration updates (including the HTTP proxy system).

### SparkJust Task Runner

View and run available development tasks:

```bash
sjust                    # Show available commands
sjust --list             # List all tasks
sjust docker-ps          # Show running containers
sjust system-upgrade     # Update system packages
sjust brew-vulns         # Check installed formulae for known vulnerabilities (optional severity: low, medium, high, critical)
sjust system-gcloud-reconfigure  # Configure Google Cloud SDK and install gke-gcloud-auth-plugin
```

### ChatGPT desktop (opt-in)

The ChatGPT desktop app (which includes Codex) is never installed by a plain `sparkdock` run on macOS or a plain `sf-toolbox` run on Linux. Opt in with either command:

```bash
sjust chatgpt-desktop-install   # install the desktop app
CHATGPT_DESKTOP=1 sparkdock      # opt in during a full provisioning run
```

On macOS this installs the Homebrew `chatgpt` cask (`ChatGPT.app`), which then updates itself. A `ChatGPT.app` installed by hand is left in place. On Linux the same `ajust chatgpt-desktop-install` command runs `sf-toolbox` with the `CHATGPT_DESKTOP=1` opt-in; sf-toolbox owns the Arch, Omarchy and Debian/Ubuntu installation paths and never installs the app without that switch. The Codex CLI is a separate tool and stays installed on every machine.

### Homebrew desktop app (opt-in)

BrewUI, Homebrew's official graphical interface, is never installed by a plain `sparkdock` run. Opt in with either command:

```bash
sjust homebrew-app-install       # install the desktop app
HOMEBREW_APP=1 sparkdock         # opt in during a full provisioning run
```

This installs the Homebrew `homebrew-app` cask, which then updates itself. The app installs as `/Applications/Homebrew.app`.

### macOS System Defaults

A small, opinion-light set of system defaults (filesystem hygiene, secure keyboard entry, expanded save/print panels, etc.) is applied by `sjust macos-defaults`. The recipe is idempotent and per-key undoable. Run **`sjust macos-defaults-info`** to see what's in the curated set and how to add personal preferences via an overrides file.

### SSH Access to Your Mac

Once `~/.ssh/authorized_keys` has a key, Sparkdock turns off password login for SSH, so **Remote Login accepts SSH keys only**. Without a key, it leaves password login as it is and prints how to add one. Root login is turned off in both cases.

Sparkdock never turns Remote Login on: do that in System Settings > General > Sharing when you need it, for example for the Herdr mobile app.

To let a device in, add its public key to your Mac. Add every device you connect from before you run `sparkdock`, because the first key turns password login off for all of them:

```bash
mkdir -p ~/.ssh && chmod 700 ~/.ssh
echo "<public key>" >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys
```

Check the settings in use:

```bash
sudo sshd -G | grep -Ei '^(passwordauthentication|kbdinteractiveauthentication|permitrootlogin)'
```

To allow password login again on your Mac, override the setting in a file that sorts before the `050-sparkdock` files. `sparkdock` then prints a warning on each run:

```bash
echo "PasswordAuthentication yes" | sudo tee /etc/ssh/sshd_config.d/000-local.conf
```

With FileVault and Remote Login on, macOS still accepts your password over SSH after a restart, until the disk is unlocked. This setting does not change that: see `man apple_ssh_and_filevault`.

### Google Cloud SDK Configuration

Sparkdock automatically installs and configures Google Cloud SDK during provisioning, including the `gke-gcloud-auth-plugin` component required for GKE authentication.

To manually reconfigure Google Cloud SDK:

```bash
sjust system-gcloud-reconfigure
```

This command will:

- Install Google Cloud SDK via Homebrew (if not present)
- Install the `gke-gcloud-auth-plugin` component
- Disable survey prompts and usage reporting
- Configure shell completion in your `.zshrc`
- Verify the installation

After configuration, you can verify the plugin is working:

```bash
gke-gcloud-auth-plugin --version
```

### Shell Enhancements

Sparkdock provides a modern shell experience with oh-my-zsh, starship prompt, and a curated set of modern Unix tools with convenient aliases.

**Setup:**

```bash
sjust shell-omz-setup           # Install oh-my-zsh and zsh plugins
sjust shell-omz-update-plugins  # Update oh-my-zsh plugins
sjust shell-enable              # Add Sparkdock config to your ~/.zshrc
```

**Discover Available Tools & Aliases:**

Sparkdock includes modern replacements for traditional Unix tools (like `eza`, `fd`, `ripgrep`, `bat`, `fzf`, `zoxide`) along with helpful aliases and shell enhancements. To see what's available:

```bash
sjust shell-info         # View detected shell configuration and the exact zshrc snippet
```

**Commands:**

```bash
sjust shell-info         # Summarize current shell settings and Sparkdock defaults
sjust shell-disable      # Remove from ~/.zshrc
```

**Defaults applied by `sjust shell-enable`:**

- `SPARKDOCK_ENABLE_STARSHIP=1` (Starship prompt ON)
- `SPARKDOCK_ENABLE_FZF=1` (fzf fuzzy finder ON)
- `SPARKDOCK_ENABLE_ATUIN=0` (Atuin history sync OFF)

To change a default, add a line to `~/.zshrc` above the Sparkdock block, such as `SPARKDOCK_ENABLE_FZF=0`: the block keeps a value that is already set.

- Blocks written by an older `sjust shell-enable` set these toggles unconditionally: change them inside the block.
- A toggle is read when the shell starts. After changing one, run `exec zsh` or open a new terminal.
- Set toggles without `export`. An exported value passes to child shells, so `exec zsh` keeps it after you delete the line.

**List and turn off aliases:**

Run `sparkdock-aliases` to list the aliases and functions Sparkdock defines. To turn some off, write their names in `~/.config/spark/shell/disabled-aliases`, one per line, and run `exec zsh`:

```text
ls
cat
```

**Customization:**

Create `~/.config/spark/shell/custom.zsh` for personal customizations — Sparkdock sources it after its own defaults so it’s the safe place for aliases, exports, and tweaks.

The previous locations, `~/.config/spark/shell.zsh` and `~/.config/spark/shell.d/*.zsh`, still load, each before its replacement.

**Ghostty settings:**

Put your Ghostty settings in `~/.config/ghostty/user`, which overrides Sparkdock's defaults. An existing `~/.config/ghostty/config` of yours is left alone: see [Ghostty settings](config/shell/README.md#ghostty-settings) to load the defaults under it.

### HTTP Proxy

Manage the local development proxy:

```bash
spark-http-proxy start   # Start proxy services
spark-http-proxy stop    # Stop proxy services
spark-http-proxy status  # Check service status
```

`sproxy` and `sth` are shorter aliases for the same command, so `sproxy status` and `sth status` work too.

### Menu Bar App

Sparkdock includes a native macOS menu bar application that provides quick access to system status and common tasks:

![Sparkdock Menu Bar](static/menubar.png)

**Features:**

- Real-time system status with colored indicators
- Quick access to development tools and dashboards
- Battery-efficient event-driven updates
- Automatically starts at login via LaunchAgent

**Control the menu bar app:**

```bash
sjust menubar            # Launch the menu bar app manually
```

The app is installed as an ad-hoc-signed bundle at `~/Applications/Sparkdock Manager.app`, with `/opt/homebrew/bin/sparkdock-manager` as a CLI symlink. A user LaunchAgent (`com.sparkfabrik.sparkdock.menubar.plist`) starts the bundle executable at login. It shows update availability and provides one-click access to system updates and development tools.

### Claude Code Statusline

An opt-in statusline for Claude Code shows the session at a glance: the directory and git branch, the model and its reasoning effort, context usage, and how much of each rate-limit window is spent with a countdown to its reset.

![Claude Code statusline showing directory, git branch, model, output style, context usage and rate-limit countdowns](static/claude-statusline.png)

Segments appear only when the session has them, so the bar also shows a dirty working tree, a linked worktree, fast mode, a custom agent, vim mode, the caveman mode or a cold prompt cache when those apply.

```bash
sjust claude-statusline-enable        # Write the statusLine key into ~/.claude/settings.json
sjust claude-statusline-preview       # Render the bar without enabling it
sjust claude-statusline-preview full  # Render every segment it can draw
sjust claude-statusline-disable       # Remove it again
```

Enabling it backs up `~/.claude/settings.json` first and leaves every other key untouched. Provisioning never turns it on.

While enabled, it also writes the current session and weekly usage to `~/.cache/claude-rate-limits.json` (`$XDG_CACHE_HOME` when set), so local tools such as SparkPulse can show fresh limits without polling Anthropic. Each entry has `used_percentage` and a `resets_at` epoch, plus the `updated_at` time of the last render.

## Configuration

### Directory Structure

```text
/opt/sparkdock/
├── ansible/             # Ansible playbooks and inventory
├── bin/                 # Main executables and utilities
├── sjust/               # SparkJust task runner
├── config/              # Configuration files and packages
└── http-proxy/          # HTTP proxy system (cloned)
```

### Customization

- **Custom Tasks**: Add to `~/.config/sjust/100-custom.just`
- **AI Coding Harness**: Enable optional skill categories and turn individual skills off in `~/.config/sparkdock/harness.json` (`sjust sf-harness-category`, `sjust sf-harness-skill`). Skills sync automatically every 4 hours; add `"auto_sync": false` to turn that off
- **Package Lists**: Modify `/opt/sparkdock/config/packages/all-packages.yml`
- **System Settings**: Edit Ansible playbooks in `/opt/sparkdock/ansible/`

## Troubleshooting

For detailed troubleshooting information, see our [troubleshooting guide](TROUBLESHOOTING.md) or visit the [company playbook](http://playbook.sparkfabrik.com/guides/local-development-environment-configuration).

If you are still blocked after trying the steps above:

- Reach out on Slack in `#sparkdock-support` with a short summary plus any relevant logs (for example `~/.config/spark/sparkdock/ai.log`).
- Or open an issue on the Sparkdock repository so the team can track the fix.

### Common Issues

- **Permission Errors**: Ensure administrator privileges
- **Docker Desktop Problems**: Use `sjust docker-desktop-diagnose` to collect diagnostics; network options live in Docker Desktop under Settings, Resources, Network
- **Update Failures**: System automatically rolls back failed updates
- **Lock File Issues**: Remove `/tmp/sparkdock.lock` if installation appears stuck
- **DNS Resolution**: Use `sjust system-clear-dns-cache` to clear DNS cache
- **HTTP Proxy Issues**: Use `sjust http-proxy-install-update` to restart proxy services

## Development

### Contributing

Contributions welcome! Areas of interest:

- Support for additional operating systems
- New development tools and configurations
- Bug fixes and improvements

### Project Standards

- **Shell Scripts**: Use `set -euo pipefail` and pass shellcheck
- **Ansible**: Idempotent tasks with proper error handling
- **Just Tasks**: Well-documented and focused

## License

Licensed under the GNU General Public License v3.0 - see [LICENSE](LICENSE) for details.

## Maintainers

Maintained by [SparkFabrik](https://www.sparkfabrik.com)'s development team.

Send PRs, open issues, and embrace containerized development!
