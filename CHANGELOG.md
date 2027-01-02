# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Provisioning configures Ghostty on macOS when it has no config, with your own settings in `~/.config/ghostty/user`
- Provisioning ends with a recap of the changes and ignored failures, when no task failed
- `SPARKDOCK_ANSIBLE_LOG` sets the file that keeps the full Ansible output
- `SPARKDOCK_VERBOSE=1` prints the full Ansible output during provisioning
- AI harness skills and agent profiles sync automatically every 4 hours on macOS when there are updates, keeping local changes. Set `"auto_sync": false` in `~/.config/sparkdock/harness.json` to turn it off
- `sf-harness-status` shows the last harness sync, its result and the skills it skipped
- Added `dust`, which shows which directories take the most disk space
- The Sparkdock shell completes `birdcp` with Tab when Homebrew or pacman did not install its completion
- Added `birdcp`, which copies files between your own NetBird devices. Run `birdcp login` and `birdcp service install` once to set it up
- Added `sparkdock-aliases`, which lists the shell aliases and functions Sparkdock defines, and `~/.config/spark/shell/disabled-aliases`, which turns off the ones named in it
- The Sparkdock menu bar icon shows Claude Code usage for the 5-hour session and the 7-day limit in its tooltip, and next to the icon from 80%, such as `5h 84%`
- Added `sjust sf-harness-agent-workspaces noindex`, which keeps the agent workspaces out of the Spotlight index on macOS
- Added `sjust sec-ssh-keys-audit` (also `ajust` on Linux), in the new `security` group,, which lists the SSH keys in `~/.ssh`, in `~/.ssh/config` and in the SSH agent with their algorithm, length and passphrase state, warns about RSA keys below 3072 bits, DSA keys and private keys without a passphrase, and suggests ECDSA P-384 in place of RSA
- `sjust sf-harness-agent-workspaces` (also `ajust` on Linux) reports on agent workspaces in `~/sparkfabrik/agents-ws` and deletes only idle ones whose git work is pushed, after confirmation, and moves them from `~/.local/spark/agent-workspaces`
- `sjust shell-ssh-keychain-enable` and `shell-ssh-keychain-disable` add and remove `AddKeysToAgent` and `UseKeychain` in `~/.ssh/config` on macOS, so keys load from the Keychain into the session agent; `sparkdock` asks about it once and `sjust shell-info` shows its state
- The Sparkdock shell config loads the `aws` and `spark-http-proxy` completions when they are installed, and the fs-cli functions with `SPARKDOCK_ENABLE_FSCLI=1`
- The Sparkdock shell config sets `EDITOR` when unset and `GPG_TTY` to the terminal, and uses `gcr-ssh-agent` on Linux when no SSH agent is set
- `private_mode on|off` stops a shell from saving history, in zsh and in Atuin
- `sjust shell-info` warns when the terminal uses the oh-my-zsh plugin's own SSH agent instead of the session agent that GUI apps use
- Starship prompt shows the hostname in SSH sessions
- Docker Desktop's `default-address-pools` set to `172.16.0.0/12` (tag `docker-address-pools`), when none is set, with the restart and the networks still on `192.168` addresses printed
- Added the NetBird desktop app (`netbirdio/tap/netbird-ui`) and its CLI, upgraded on every run; a NetBird `.pkg` install is removed first and the peer keeps its login
- Added `sjust sf-harness-category list <category>` (also `ajust` on Linux), which shows the skills of one category, with their descriptions and state, before you enable it
- Codex shells now use an agent-only kubeconfig at `~/.local/state/agents/kube/config`, so agents no longer change `~/.kube/config`
- Added `sf-harness-guards [install|uninstall|info]`, which manages the Claude Code and Codex writing guards and the Codex agent kubeconfig in one command
- Update the Codex daemon when it falls behind the CLI.
- Added `sjust herdr-agent-resume-doctor [fix]` and `sjust herdr-agent-resume-editor` (also `ajust` on Linux) to purge closed agent resume sessions and to stop or restart resuming single sessions; `herdr-agent-resume-info` now lists excluded sessions
- Added reference checks to the Claude and Codex writing guards: a publishing call is denied until the session has read the `sf-writing-style` `platforms.md` reference, and a PR or MR description also needs `pr-mr-descriptions.md`
- Added opt-in resume of Claude Code and Codex sessions in Herdr app terminals after a reboot, with `sjust herdr-agent-resume-enable`, `-disable` and `-info` (also `ajust` on Linux)
- Added `"telemetry": false` to the Herdr app settings during provisioning, enforced on every run
- Added a one-time herdr-core (`hc`) install during provisioning when the Herdr app is installed and `hc` is missing, from the latest release with its sha256 and Herdr signature checked, without running the upstream install script
- Added the SparkFabrik layout for the Herdr desktop app, with light and dark themes and the design system's LED status marks, installed by provisioning and by `sjust herdr-layout-install` (also `ajust` on Linux) and selected once on each machine, after which people can switch back in Herdr's Settings
- Added `sjust drupal-org-cli` (also `ajust` on Linux) to install, update and remove the Drupal.org CLI (`drupalorg`) and its agent skill, with an opt-in Claude Code MCP server; releases are checksum verified and skipped until 7 days old, and PHP 8.1 or later is required
- Added `sjust macos-battery-health` to show battery cycle count, condition, maximum capacity, adapter and charging state, with a verdict against Apple's rating of 80% capacity at the model's rated cycle count, raw controller capacities and lifetime temperatures
- Added the herdr Claude Code and Codex integrations to the herdr skill setup on macOS and Linux, installed when missing and the tool is present; `SPARKDOCK_HERDR_DEFAULT_INTEGRATIONS=0` turns this off
- Added the Herdr desktop app (`herdr-app` cask) next to the `herdr` TUI, installed only when missing and updated by the app itself afterwards
- Added a `brew` subsystem to `sparkdock-check-updates` that reports outdated Homebrew formulae and casks, with `--force` to run `brew update` first
- Added `~/.cache/claude-rate-limits.json` (`$XDG_CACHE_HOME` when set), written by the managed Claude Code statusline with the current session and weekly usage for local readers such as SparkPulse
- Added engram to the update-notification system: `sparkdock-check-updates engram` delegates to `engram update --check`, the menu bar app shows an Engram status row with an Upgrade action running `engram update --apply` and an "Update engram" Tools entry, all only where the CLI is installed, and `sjust sf-engram-info` and `sjust sf-engram-auth` report the install state and log in to the hub
- Added `sjust sf-harness-tools-upgrade` (also `ajust` on Linux) to upgrade Claude Code and Codex through their install channel: Homebrew casks, the native Claude updater or the Arch `openai-codex` package, leaving Omarchy mise wrappers to `omarchy update`
- Added git dirty state, ahead/behind counts, linked worktree, fast mode, custom agent, vim mode, output style and a cold prompt-cache marker to the managed Claude Code statusline, plus a `sjust claude-statusline-preview full` variant that renders every segment
- Added CLT-only menu bar CI checks for installed and newest-offered Command Line Tools, including installed bundle resource checks

- Added a Command Line Tools preflight to provisioning: an inconsistent toolchain now skips the menu bar app and the TUI with a diagnosis instead of failing the run, and `sjust device-info` reports the same state
- Added a Command Line Tools preflight to provisioning: an inconsistent toolchain now skips the menu bar app build with a diagnosis instead of failing the run, and `sjust device-info` reports the same state

- Added a Homebrew vulnerabilities status row and a `brew vulns` action to the menu bar app and the TUI, hidden on machines whose Homebrew has no `vulns` command

- Added `sjust brew-vulns [severity]` and the `sparkdock-check-updates vulns` subcommand, which report Homebrew formulae with known vulnerabilities from `brew vulns` (Homebrew 7 or later)
- Added opt-in installation of the official Homebrew desktop app (BrewUI) with `sjust homebrew-app-install` or `HOMEBREW_APP=1 sparkdock`: the `homebrew-app` cask, skipped on macOS older than 26 (Tahoe)

- Added opt-in ChatGPT desktop (Codex desktop) installation with `sjust chatgpt-desktop-install` or `CHATGPT_DESKTOP=1 sparkdock`: the `chatgpt` cask on macOS, delegated to `sf-toolbox` on Linux; plain provisioning runs never install it

- Added a Codex writing guard and shared management commands, with Slack connector coverage and publishing reminders for both Claude and Codex.

- Added Codex CLI to provisioning as the `codex` cask, with the `cx`, `cxe` and `cxr` shell aliases

- Added the `sproxy` shell alias for `spark-http-proxy`, available on macOS and Linux wherever the proxy CLI is installed

- Added the `sth` shell alias for `spark-http-proxy`, next to `sproxy`

- Added skill relocation handling: a skill that moves from `system` into a category is reported as a migration naming the destination category and the command that restores it, instead of as an orphan removed from upstream

- Added a `help` action to `sjust sf-harness-skill` and `sf-harness-category`, reachable as `help`, `-h` or `--help`, which previously failed with a missing-name error

- Added `sjust sf-harness-skill list|enable|disable <skill>` to turn a single AI harness skill off per user; a disabled skill stays installed in `~/.agents/skills/` and only loses its per-tool symlinks, recorded as `disabled_skills` in `~/.config/sparkdock/harness.json`
- Added authenticated `sjust` and Linux `ajust` Upterm workflows for hosting a shell, inspecting the active session, and explicitly enabling local TCP forwarding without automatic SFTP approval
- Added `sjust claude-output-style-{set,reset,info}` and provisioning that defaults Claude Code's output style to `Concise` (Ansible tag `claude-output-style`). The key is written only when no style is set, so it never overrides a developer's own choice. Requires Claude Code v2.1.237 or later
- Added a redesigned Sparkdock Manager menu with custom section headers, compact status badges, consistent action icons and naming, conditional update actions, and a Claude Code section with separate five-hour and weekly utilization rows, normalized reset times, stale and authentication states, in-place refresh, and automatic `claude-usage` provider installation without its separate desktop reader
- Added automatic installation of the `herdr` agent skill during provisioning: `sjust/scripts/herdr/setup.sh` generates `~/.agents/skills/herdr/SKILL.md` from the installed binary (`herdr --skill`) and symlinks it into each AI coding tool's skills directory, so the skill tracks the installed herdr version. Runs via the `herdr` Ansible tag (also under `ai-harness` / `ai-harness-sync`) on macOS and Linux, and manually with `sjust sf-herdr-skill-install` / `sf-herdr-skill-uninstall`
- Added remote URL self-healing to `sparkdock-agents-sync`: the cached upstream clone's `origin` is repointed to the configured repository URL before every fetch, so upstream repository renames are absorbed without re-cloning; the upstream URL is overridable via `SPARKDOCK_AGENTS_UPSTREAM_REPO` for tests and local development
- Added Codex CLI to the AI coding harness skills registry: `sf-harness-sync` creates `~/.codex/skills` and symlinks managed skills into it, and `sf-harness-status` reports a `CODEX` column
- Added globally managed optional AI harness skill categories with styled, visually separated `sf-harness-category [list]|enable|disable` output, concise failure messages, persistent user selection, conflict-safe removal, category health plus unmanaged skill paths and tool availability in `sf-harness-status`, and shared `sjust`/Linux `ajust` support; system skills remain mandatory and existing manifests migrate without reinstalling optional categories
- Added timetracker to the update-notification system: `sparkdock-check-updates timetracker` delegates to the CLI's own `timetracker update --check` (exit 3 when the CLI is not installed), the menu bar app gained a Timetracker status row plus an `Upgrade Timetracker` action that runs `timetracker update --apply` and tints the icon when an update is pending, the Tools menu gained "Open timetracker" and "Update timetracker" entries, and `sjust sf-timetracker-info` reports the local install state; the Timetracker menu entries and status row appear only on machines where the CLI is installed, via a new optional `requires_binary` field on menu items re-evaluated on every refresh, so installing the CLI surfaces them without restarting the app
- Added `herdr` (terminal multiplexer for coding agents, https://herdr.dev) to `homebrew_packages`
- Added `sjust sf-openspec-cleanup-project` recipe to remove OpenSpec-managed components (skills, commands and prompts) from the current project's `.claude`, `.opencode` and `.github` folders, keeping the `openspec/` folder untouched; pass `dry-run` to only list what would be removed
- Added an sjust recipe browser to `sparkdock tui` (press `s`): a filterable catalog of the public, argument-free recipes from `just --dump`, grouped and documented, with enter running the selection through the shared runner as `sjust <name>`
- Added a `?` help overlay to the `sparkdock tui` dashboard with the full key reference for the dashboard, live runs, and finished runs
- Added outdated package names to the `sparkdock tui` Brew status row (first three, folding the rest into `+N more`), and failing status checks now surface the command's first stderr line instead of a bare "check failed"
- Added a "checked Xm ago" age hint to the `sparkdock tui` dashboard footer so the freshness of the status round is visible

- Added a self-update step to the `sparkdock tui` `Update everything` action: it now force-syncs the `/opt/sparkdock` install to upstream `master` (stashing any local changes) before provisioning, matching bare `sparkdock`, so the Sparkdock status clears; the dashboard re-checks status whenever you return from any action, and advises a relaunch when the update rebuilds the hub's own binary
- Added cached (reclaimable) memory to the `sparkdock tui` system-info panel, shown beside free memory (e.g. `8 GB free · 16 GB cached / 48 GB`), the way Activity Monitor distinguishes free from "Cached Files"
- Added a `beta` badge to the `sparkdock tui` splash and header, plus a logo flourish: clicking the splash logo plays an original synthesized chime and flares the wordmark and spark glyph with a brightness ramp synced to the sound
- Added `sparkdock tui`, an opt-in terminal hub (Go/bubbletea) mirroring the menu bar app: a status dashboard with a system-info panel, and a streaming view (pinned statusline, masked never-cached sudo entry, cancel, retry, copyable log) for provisioning, `brew upgrade`, AI-harness sync, and HTTP-proxy actions, each labelled with its equivalent shell command. Built via the `tui` Ansible tag; bare `sparkdock` is unchanged
- Added a `cask_install_once_packages` list in `config/packages/all-packages.yml` for Homebrew casks that should be installed only when absent and never force-reinstalled; each entry supports an optional `app` name so a copy installed outside Homebrew (e.g. downloaded from the web) is detected via its `.app` bundle and not reinstalled
- Added an OpenSpec section to `sjust sf-harness-status` showing the `openspec` CLI version, the global `~/openspec` project state, and per-tool (claude/copilot/opencode) counts of installed `openspec-*` skills and `opsx` prompts; read-only, no-op when the CLI is absent
- Added `sjust sf-openspec-install-global [tools]` recipe and Ansible task that install or update OpenSpec skills and prompt commands globally via a home `~/openspec` project; idempotent, defaults to the `claude` tool, runs during provisioning when the `openspec` CLI is available
- Added a Claude Code `gh` skill gate: a sparkdock-managed `PreToolUse` hook (`sjust/scripts/claude-gh-gate.py`) that blocks the first `gh` command of a session until the `gh` skill is loaded via the Skill tool, then allows the rest of the session (per-session sentinel keyed by `session_id`). Scoped to `gh` only (the `glab` skill is in near-constant use and reliably loaded, so gating it would add friction with no payoff). Default-on (registered during provisioning, like the RTK/caveman hooks, on macOS and Linux); coexists with the RTK Bash hook since it only decides allow/deny. Manage it with `sjust claude-gh-gate-{enable,disable,info}`, and bypass at runtime with `SPARKDOCK_GH_GATE=0` for headless automation. Idempotent, atomic settings write with a timestamped backup, and it preserves all other hooks and settings.
- Added `sjust/scripts/lib/claude_settings.py`, a shared helper for atomic, backed-up reads/writes of `~/.claude/settings.json` and marker-based hook register/unregister, so future gates and settings managers reuse the same plumbing.
- Added `sjust claude-fix-settings` and `sjust claude-fix-settings-info` recipes that repair sparkdock-managed Claude Code hooks in `~/.claude/settings.json` — normalize the caveman hook node path to a stable Homebrew symlink and (opt-in) remove the claude-usage session hooks; idempotent, atomic write with timestamped backup, no-op on a missing/corrupt settings file. The node-path normalization also runs automatically at the end of the caveman setup so it self-heals every provisioning pass on macOS and Linux; claude-usage hook removal is opt-in and only happens via the recipe, so hooks a user added deliberately are left alone
- Added `sjust claude-usage-install [version]` and `sjust claude-usage-uninstall` recipes that wrap the official cross-platform claude-usage installer (https://github.com/sparkfabrik/claude-usage) — auto-detects macOS/Linux, arch, and desktop reader; idempotent; optional version pin. Prefers the release-published `install.sh` asset and verifies it against the release `checksums.txt` (aborting on mismatch), and falls back to the raw script for older releases that predate the asset.
- Added reasoning effort level (`⚡ high`) to the managed Claude Code statusline — reads `effortLevel` from the stdin payload when present, falling back to `~/.claude/settings.json`; magenta when `max`
- Added language server binaries for Claude Code's official code-intelligence plugins so org-level `enabledPlugins` can wire them in without per-machine setup: `intelephense`, `typescript`, `typescript-language-server`, `pyright` to `npm_packages` (covers `php-lsp`, `typescript-lsp`, `pyright-lsp` plugins) and `gopls` to `homebrew_packages` (covers `gopls-lsp` plugin). LSP processes only spawn when matching file extensions are present in the workspace, so devs not working in a given language pay no runtime cost.
- Added `cask_latest_packages` list in `config/packages/all-packages.yml` for Homebrew cask packages that should be upgraded to latest on every provisioning run; switched `claude-code` to `claude-code@latest` cask (tracks latest releases instead of stable) and moved it along with `copilot-cli` into this list so they stay current automatically
- Added `/usr/local/bin/sparkfabrik-claude-code-otel-headers` — Claude Code OTLP `otelHeadersHelper` script. Reads the bearer from Secret Manager via the user's gcloud session.
- Added drop-in snippet support: `~/.config/spark/shell.d/*.zsh` files are now sourced automatically (lexicographic order) after `~/.config/spark/shell.zsh`, enabling MDM tools and package installers to deploy isolated shell snippets without sharing an edit surface with the user's personal `shell.zsh`
- Added caveman output compression integration for Claude Code, OpenCode, and GitHub Copilot (`sjust sf-caveman-install`) — reduces AI response tokens ~50% using structured terse-output rules (default mode: full); includes `sf-caveman-uninstall` recipe, Ansible `caveman` tag, and per-agent guard clauses for easy addition/removal of agents
- Added `coreutils` (GNU core utilities) to default Homebrew packages
- Added "AI Development - Where We Are" playbook link to menu bar app Company section
- Added Claude Code (`claude-code` brew cask) to default provisioned packages
- Added `setup_claude()` to RTK setup for Claude Code global hook integration via `rtk init -g --auto-patch`
- Added `config/rtk/exclude-commands.toml` and RTK setup logic that bootstraps RTK's own `config.toml` when needed, then rewrites only `exclude_commands` with Sparkdock's destructive shortlist (including `k`, `tf`, and `d` alias assumptions) so dangerous commands bypass RTK rewrite
- Added `~/.local/bin/rtk-run`, a small helper that runs `rtk rewrite` first and otherwise falls back to the original raw command, so Copilot instructions can use one command for safe high-output local workflows
- Added a GitHub Actions workflow that verifies Sparkdock RTK setup installs the expected files, merges `exclude_commands` into RTK's config, and can run basic `rtk` commands end to end
- Added `sjust macos-defaults` recipe and an `ansible/macos/macos/base.yml` task that apply a small curated profile of universally-useful macOS system defaults (`.DS_Store` suppression on networks/USB, secure keyboard entry in Terminal, expanded save / print panels, Time Machine prompt suppression). Idempotent (no-op when already aligned), per-key snapshot and undo, dry-run preview, and per-key user overrides at `~/.local/spark/macos-defaults/overrides.yml`. Companion recipes: `macos-defaults-info` (curated profile + live ✓/✗/+ status), `macos-defaults-undo`, `macos-defaults-init-overrides`
- Added `bash` (Homebrew formula, 5.x) to `config/packages/all-packages.yml` so Sparkdock scripts can rely on bash 4+ idioms (`declare -A`, `mapfile`, `${arr[-1]}`, etc.); macOS's stock `/bin/bash` is 3.2.57 and several existing scripts (`bin/common/skills-symlink-shim.sh`, `bin/sparkdock-agents-sync`) already required this implicitly via Homebrew's `PATH` ordering — this commit makes the dependency explicit
- Added `~/.local/bin` to default zsh PATH for user-local binaries (XDG convention), auto-creating the directory if missing
- Added automatic disabling of gcloud usage reporting during Google Cloud SDK configuration (both in Ansible provisioning and `sjust system-gcloud-reconfigure`)
- Added orphan cleanup to `sparkdock-agents-sync`: detects and removes managed skills/agent profiles no longer in upstream, with `--force` to remove locally modified orphans
- Added orphan detection to `sparkdock-agents-status`: flags resources removed from upstream as `orphan` type with cleanup hint
- Added DESCRIPTION column to `sjust sf-agents-status` tables, reading short descriptions from upstream `catalog.json` with tab-delimited rendering to support commas in descriptions
- Added shellcheck Docker validation instructions to `AGENTS.md` for shell script quality checks before committing
- Added Claude Code skill symlinks: creates per-skill symlinks in `~/.claude/skills/` pointing to `~/.agents/skills/` so Claude Code can discover sparkdock-managed skills (mirrors existing Copilot CLI support, uses shared tool registry for easy extensibility)
- Added `sjust sf-copilot-premium-usage` recipe to show premium Copilot request usage in a formatted dashboard
- Added `--json` option to `sjust sf-copilot-premium-usage` for raw API output
- Added shared Copilot auth module (`sjust/scripts/lib/copilot-auth.mjs`) to deduplicate token handling across scripts
- Added `sjust sf-copilot-model-list` recipe to list available Copilot models with billing multiplier and premium status grouping
- Added `--list` flag to `copilot-models.mjs` for plain model ID output useful for scripting
- Added OpenSpec shell aliases: `os` (openspec), `osi` (init with opencode+github-copilot tools), `osl` (list), `oss` (status), `osn` (new change), `osa` (archive)
- Added `sjust githuman-open` recipe to open the browser for a running GitHuman instance or start a new one
- Added `sjust githuman-id` recipe to print the container ID of a running GitHuman instance
- Added `sjust sf-openspec-configure` recipe to deploy OpenSpec custom profile with all 11 workflows and telemetry disabled, with interactive overwrite confirmation (pass `force` for programmatic/Ansible use)
- Added Copilot CLI skill symlinks: creates per-skill symlinks in `~/.copilot/skills/` pointing to `~/.agents/skills/` so Copilot CLI can discover sparkdock-managed skills (workaround for [github/copilot-cli#1744](https://github.com/github/copilot-cli/issues/1744))
- Added secure OpenCode permissions config with 174 glob-based deny/ask rules (116 ask + 58 deny) covering system commands, git, Docker, Kubernetes, Helm, Terraform, npm/yarn, cloud CLIs (gcloud, gsutil, aws, az), BigQuery, and macOS system utilities
- Added optional import of `~/.local/spark/sparkdock/sjust/000-system.just` to allow Sparkdock externally managed tasks (such as MDM) to be included in SparkJust
- Added `sjust sf-agents-refresh` and `sjust sf-agents-status` recipes (backward-compatible `sf-skills-*` aliases kept)
- Added automatic agent skills sync system that syncs curated SparkFabrik system skills from upstream repo to `~/.agents/skills/` with SHA256 manifest tracking, conflict detection, and `--force` flag for overwriting local modifications
- Added `sparkdock-check-updates` unified update checker script with exit codes (0=updates-available, 1=up-to-date, 2=error, 3=not-configured) supporting sparkdock, http-proxy, and skills subsystems
- Added `sparkdock-skills-sync` script for syncing skills from upstream with gum spinner and summary box UI
- Added `sparkdock-skills-status` script to display managed skills status
- Added skills subsystem to Sparkdock Manager menu bar app with colored dot status and upgrade button
- Added `sjust sf-skills-refresh` and `sjust sf-skills-status` recipes
- Added Ansible provisioning task for agent skills sync (tagged with `skills`)
- Added shared logging library (`bin/common/logging.sh`) with optional gum integration providing `log_info`, `log_success`, `log_warn`, `log_error`, `log_section` with styled output and ANSI fallback
- Added shared utility library (`bin/common/utils.sh`) with `run_with_spinner`, `print_summary_box`, `compute_sha256`, and backward-compatible `print_*` aliases
- Added gcloud shell aliases: `gcloud-as` (impersonate service account), `gcloud-me` (stop impersonating), `gcloud-whoami` (show current impersonation)
- Added global OpenCode configuration to disable OpenCode Zen free models provider for privacy compliance
- Added OpenSpec (@fission-ai/openspec) npm package to default package list for spec-driven development with AI coding assistants
- Added OpenCode shell alias: `c` as a simple alias to `opencode` command
- Added opencode AI coding tool to default package list (now officially supported by Copilot)
- Added python@3.13 and python@3.14 to base packages to fix broken Python installations for tools like google-cloud-sdk
- Added automated Slack notifications for significant feature releases merged to master branch (using Claude AI to analyze changelog and generate user-friendly announcements for #tech channel)
- Added Visual Studio Code Insiders to default package list for early access to new VSCode features
- Added Copilot CLI shell aliases for multiple AI models with one-shot mode (co/cos/coh/coc/cog/coo), interactive mode (ico/icos/icoh/icoc/icog/icoo), and session management (cocon/cores)
- Added Chrome web app integration for menubar URL links - URL menu items now open as standalone Chrome windows without browser UI using the `--app` flag
- Added automatic disabling of gcloud survey prompts during Google Cloud SDK configuration (both in Ansible provisioning and `sjust system-gcloud-reconfigure`)
- Added an experimental Sparkdock AI helper (with `sjust sparkdock-ai` and `sjust sparkdock-configure-llm`) that routes questions via a classifier, verifies Copilot plugins/auth, renders a Gum UI with logo/help, and logs activity as "living documentation"
- Added Sparkdock shell configuration system with modern CLI tools (eza, bat, ripgrep, fd, zoxide, fzf, starship, thefuck, chafa)
- Added new sjust commands for shell management: `shell-enable`, `shell-disable`, `shell-info`, `shell-omz-setup`, `shell-omz-update-plugins`
- Added smart aliases with conditional loading (ff, zd/cd with zoxide, ls with sorting, docker, git, kubernetes)
- Added seamless integration with existing oh-my-zsh/starship installations and user customization via `~/.config/spark/shell.zsh`
- Added font-caskaydia-mono-nerd-font (Cascadia Code Nerd Font)
- Added Ghostty config-file directive setup for easier customization (user config loads Sparkdock base via config-file directive)
- Added Context7 MCP server configuration for Just documentation lookup
- Added custom instructions file for Just recipes (`.github/instructions/just.instructions.md`)
- Added Claude Code GitHub workflow for AI-assisted code reviews and issue handling
- Added `ensure-python3` command mode to `sparkdock.macos` for checking and fixing Python3 symlink issues (callable via `sparkdock ensure-python3`)
- Added UDP port forwarding support in Lima (see https://github.com/lima-vm/lima/issues/4040)
- Added Lima version display to `lima-quick-setup` task output
- Added `docker-desktop-diagnose` task to run Docker Desktop diagnostics with optional upload functionality
- Added Universal Definition of Done link to menubar company links
- Added `docker-desktop-install-version-4412` task to download Docker Desktop 4.41.2 to work around network issues

### Changed

- Provisioning prints one line per task with its messages, warnings and failures, shows the running task with its elapsed time, and saves the full detail in `~/.cache/sparkdock/ansible.log`
- **Breaking:** Remote Login on macOS accepts SSH keys only once `~/.ssh/authorized_keys` has a key, and refuses root login on every Mac (tag `ssh-hardening`); add the key of each device that still logs in with a password, or override it in `/etc/ssh/sshd_config.d/000-local.conf`
- Personal shell settings move to `~/.config/spark/shell/custom.zsh` and drop-in snippets to `~/.config/spark/shell/custom.d/*.zsh`; `~/.config/spark/shell.zsh` and `~/.config/spark/shell.d/*.zsh` still load
- `sjust shell-enable` (also `ajust` on Linux) ends by explaining how to list, turn off and add aliases
- `sjust shell-enable` writes `SPARKDOCK_ENABLE_*` settings that keep a value already set above its block in `~/.zshrc` or in the environment, and no longer exports them
- `opencode` is installed from Homebrew core, and the `anomalyco/tap` tap is removed; its zsh completions come from `opencode --completions zsh`
- On macOS, provisioning moves `~/sparkfabrik/agents-ws` to `~/sparkfabrik/agents-ws.noindex` and leaves a symlink at the old path, so Spotlight skips agent workspaces
- `sf-harness-agent-workspaces` warns about workspaces left in `~/.local/spark/agent-workspaces` and shows the full `sjust` or `ajust` command to migrate them
- The writing guard asks for the PR/MR description rewrite once per session instead of once per user message
- The Sparkdock shell config loads the fs-cli functions and completion by default when `~/.fscli/setup.sh` is fs-cli 0.8.60 or later; `SPARKDOCK_ENABLE_FSCLI=0` turns this off
- The oh-my-zsh `ssh-agent` plugin reuses the session agent that GUI apps such as Docker Desktop use, instead of starting its own, except in SSH sessions and when `lifetime` is set
- The writing guard's PR/MR rewrite asks for plain bullets, with a bold label only when a bullet names a thing and then describes it
- The shared shell config turns off Atuin's hourly release check against `api.atuin.sh` wherever Atuin is installed; `ATUIN_UPDATE_CHECK=true` keeps it.
- Changed the macOS version check of `install.macos`, `sparkdock` and the Ansible playbook to accept macOS 27.x as well as macOS Tahoe (26.x)
- The Claude and Codex writing guards no longer require the `gh` or `glab` skill for read-only commands, only for calls that write text
- The writing guards' rewrite checklist asks for the change in the lead, labeled context bullets and a separate validation line
- The Claude and Codex writing guards ask for the rewrite pass only when a PR or MR is created, not when its description is edited later
- The Claude and Codex writing guards ask for one rewrite pass of a PR/MR description before it is published
- The Claude writing guard asks for its references to be read in full, without offset or limit
- Changed the Sparkdock OpenSpec profile to include the `update` workflow, so OpenSpec 2.1 keeps the `openspec-update-change` skill
- Changed the OpenSpec section of `sf-harness-status` for OpenSpec 2.1: it no longer counts commands and shows Codex and OpenCode reading the skills from `~/.agents/skills`
- Changed the herdr agent skill into a router that detects the Herdr TUI or herdr-core (`hc`) and loads the matching manual, generated from `herdr --skill`, `hc --skill` and `herdr-app --skill` for each installed runtime, with a warning to rerun `sf-herdr-skill-install` when the Herdr app is installed without herdr-core; the skill is removed when no Herdr runtime is installed
- Changed the `drupal-org-cli` hint for a missing PHP on Linux to point to `sf-toolbox`, which installs PHP with the extensions drupalorg needs
- Changed the removal of a deprecated Homebrew tap to reinstall its formulae and casks from Homebrew core, warning about any that are not available there
- Changed the `c` shell alias to run Claude Code; OpenCode moves to `oc`
- Show days and rounded hours in the Claude Code status bar's weekly reset countdown.
- Changed the managed Claude Code statusline to read the caveman mode from the plugin flag file instead of running the plugin's badge script
- Changed the managed Claude Code statusline to show a countdown to each rate-limit reset (five-hour, weekly and the gateway spend limit) and to draw context usage as a bar
- Writing guards now remind agents to read task-specific references required by loaded skills before publishing.
- Changed the Claude and Codex writing guards to deliver the once-per-turn `sf-writing-style` reminder as additional context instead of denying the first publishing command, leaving the permission decision to the normal approval flow; the reminder now states that the text was not evaluated
- Install one selected Command Line Tools package during fresh setup and repair, verify its health, and skip Xcode license acceptance

- Reuse verified menu bar builds when source fingerprints match, with an explicit force-rebuild option

- Replaced the menu bar Swiftly toolchain pin with a minimum Swift version check, using Apple's compiler and SDK

- Changed the menu bar login item entry to open System Settings Login Items instead of toggling SMAppService, leaving launch at login to the LaunchAgent

- Installed Sparkdock Manager as a signed application bundle with bundle resources, bundle-identifier instance checks, and a compatible CLI symlink

- Extended the Claude skill gate to GitLab and writing guidance, with a writing-only bypass and graceful handling of missing skills and failed loads.

- Disabled skills and categories now render in the amber attention colour in `sf-harness-skill list`, `sf-harness-category list` and `sf-harness-status`, instead of plain or dim text

- Migrated Upterm from the retired Homebrew formula to the upstream `owenthereal/upterm/upterm` cask, with formula-only cleanup before cask installation; the legacy `tmate()` shim now points to the authenticated sharing recipe instead of starting an unrestricted session
- Changed the managed Ghostty config: `mouse-scroll-multiplier` back to the default of 1, `async-backend = epoll` (Linux; macOS keeps kqueue), SSH TERM compatibility via `shell-integration-features = ssh-env`, the resize overlay hidden, and Shift+Enter / Alt+Shift+Enter sent as CSI-u sequences instead of a literal newline
- Provisioning now installs the latest `claude-usage` release on every run instead of pinning `v0.6.0`: the version pin and the `creates:` guard are gone, so an already-installed copy is upgraded (currently to `v0.7.0`, which reads limits from the OAuth endpoint and enriches `--status`). The upstream installer short-circuits when the recorded version already matches, so repeated runs stay cheap and the task only reports `changed` when binaries are actually installed
- Folded Sparkdock Manager upgrade actions into the System status rows and scoped refresh controls to their respective sections
- Moved the Sparkdock Manager Claude usage refresh control beside its section title and made it more visible
- Changed the AI coding harness upstream repository URL from `sparkfabrik/sf-awesome-copilot` to `sparkfabrik/sf-agents-harness` following the upstream rename
- Changed `sjust system-install-mkcert` to only install the mkcert local CA; the `mkcert` and `nss` formulae are already in `homebrew_packages`, so the recipe no longer runs a redundant `brew install`
- Moved `google-cloud-sdk` from `cask_packages` to `cask_latest_packages`, so an existing Google Cloud SDK is upgraded on every provisioning pass instead of staying pinned at the version installed on first provision
- Changed `sparkdock tui` status checks to run in parallel and stream into the dashboard row by row, each under a 60-second timeout so a hung command can never pin a row on the loading ellipsis; returning to the dashboard keeps the previous rows visible while the new round refreshes in the background
- Changed `sparkdock-tui update` and `--no-tui` to exec the `sparkdock` bash entrypoint (self-update plus provisioning) instead of printing a stub; a bare non-TTY invocation now refuses with guidance rather than provisioning implicitly
- Changed `sparkdock tui` run cancellation to signal the child's whole process group (nested processes included) and escalate to SIGKILL after a five-second grace period if SIGINT is ignored
- Changed the `sparkdock tui` log page clipboard copy to fall back to an OSC 52 escape when `pbcopy` cannot reach the clipboard (e.g. an SSH session)
- Set `HOMEBREW_NO_UPGRADE_AUTO_UPDATES_CASKS=1` so `brew` no longer upgrades casks with `auto_updates true` (Chrome, Slack, Docker Desktop, …), restoring the behaviour a recent brew change removed (https://github.com/Homebrew/brew/pull/21882). Applied in three places so every code path is covered: the managed shell init (interactive use), the Ansible play environment (provisioning), and the sparkdock TUI's brew upgrade run. Opt back in per run with `brew upgrade --greedy`
- Replaced the `ANSIBLE_BECOME_PASS` environment variable with Ansible's native `--ask-become-pass`, so the become password is held in memory instead of exported to the process environment (#541)
- Moved Docker Desktop, Google Chrome, VSCode (stable and Insiders), Slack, and Zoom from `cask_packages` to the new install-once handling, so they are installed once and never force-reinstalled on later provisioning runs; this replaces the three per-app skip blocks (Docker/Chrome/VSCode Insiders) with a single data-driven block and stops Chrome from being force-reinstalled (degrading the browser) while it is open
- The OpenSpec CLI upgrade task now runs `brew update` first (`update_homebrew: true`) so `state: latest` resolves against current formula definitions instead of a possibly stale local index
- `sjust sf-harness-upgrade` now also upgrades the OpenSpec CLI to the latest Homebrew release and refreshes the global OpenSpec skills and prompts: the OpenSpec Ansible block now carries the `ai-harness`/`ai-harness-sync` tags, so the upgrade reuses the existing `sf-openspec-configure` and `sf-openspec-install-global` recipes
- The Claude `gh` gate is now a no-op when `gh` is not installed (not on `PATH`): rather than blocking to load the skill before a command that would only fail with "command not found", it lets the command run. No effect on machines that have `gh`.
- The Claude `gh` gate now matches `gh` only when it is the command being run (start of the command, or after a `;`/`|`/`&`/newline separator, optionally preceded by env-var assignments), instead of anywhere in the command string. This prevents false-positive blocks when `gh` merely appears inside an argument, such as a commit message that mentions "gh".
- Menu bar app binary now installs to user-owned `/opt/homebrew/bin/sparkdock-manager` instead of root-owned `/usr/local/bin`, so `sjust sparkdock-menubar-install` no longer needs sudo or a become password (build and LaunchAgent were already user-level)
- Claude Code statusline context warning is now dynamic against the active model's context window: shows `ctx NN%/1M` (or `/200k`), colored cyan/amber/red by usage, using Claude Code's `context_window.used_percentage` and `context_window.context_window_size`. Falls back to the fixed `⚠ 200k+` flag on older builds that don't emit `context_window`
- Renamed sjust group `ai-coding-agents` → `ai-coding-harness` and commands `sf-agents-status` → `sf-harness-status`, `sf-agents-sync` → `sf-harness-sync`, `sf-agents-upgrade` → `sf-harness-upgrade`; old names kept as deprecated aliases with notice. Recipe file renamed `01-ai-coding-agents.just` → `01-ai-coding-harness.just`. Ansible tag updated to `ai-coding-harness` (keeping `skills` for backward compat)
- Copilot custom instructions now write only to `~/.copilot/copilot-instructions.md` (official Copilot CLI local instructions path per GitHub docs); dropped undocumented `~/.github/copilot-instructions.md`. Applies to both RTK and caveman setup scripts. Existing orphaned blocks in `~/.github/copilot-instructions.md` are cleaned up automatically on next run
- Simplified Copilot RTK helper instructions to focus on `rtk-run`, concise command examples, quoted shell operators, and raw-command fallback
- Reworked RTK setup to support Claude Code (global hook), OpenCode (plugin), and Copilot (helper + instructions with `rtk-run` for high-output local commands, but raw commands for destructive, infrastructure, and remote-state actions) while preserving RTK's base config and always rewriting Sparkdock-managed `exclude_commands`
- Restored automatic RTK setup in macOS provisioning now that Sparkdock only rewrites `exclude_commands` and verifies the integration in CI
- `sjust macos-defaults` apply output now names the specific settings that take effect at next use (no app restart needed) instead of the generic "some changes may require logout/restart" footer
- `bin/common/logging.sh` log helpers (`log_info` / `log_success` / `log_warn` / `log_error` / `log_section`) now write to stderr in the no-gum fallback path, matching gum's own default; previously the printf fallbacks went to stdout and could contaminate `var="$(my_func)"` capture patterns
- Moved opencode base configuration from `~/.config/opencode/opencode.json` to `/Library/Application Support/opencode/opencode.json` (system-wide path, user-writable) to support user-local overrides via `~/.config/opencode/opencode.json`
- Added automatic cleanup of duplicate `~/.config/opencode/opencode.json` when identical to the shipped source, with a warning when the file contains non-custom content
- Moved shell recipes (`shell-enable`, `shell-disable`, `shell-info`, `shell-omz-setup`, `shell-starship-setup`, `shell-eza-setup`, `shell-ghostty-setup`) to shared recipes directory for cross-platform reuse via ajust on Linux
- Extracted bashcompinit-based completions (gcloud) from `sparkdock.zshrc` into dedicated `config/shell/bashcompinit-completions.zsh` file for cleaner separation of concerns and easier addition of future bashcompinit tools (aws, terraform)
- Replaced tmate with upterm for terminal session sharing (tmate is deprecated in Homebrew), with a transition shell shim that guides users to the new tool
- Menubar app now auto-refreshes subsystem status after upgrade actions complete so the icon updates immediately
- Changed Copilot API auth to support multiple sources (gh CLI, OpenCode) with automatic fallback on 401/403, removing the hard dependency on OpenCode for `sf-copilot-premium-usage`, `sf-copilot-model-limits`, and `sf-copilot-model-list` recipes
- Improved `copilot-models.mjs` plain-text table output with proper column alignment when `gum` is not available, use `premium` API field for model grouping, and use unique temp file names for `gum` table rendering
- Updated Copilot shell aliases (`co`/`ico` family) to latest available models: gpt-5-mini, claude-sonnet-4.6, claude-opus-4.6, gpt-5.3-codex, gemini-3.1-pro-preview
- Moved `copilot-models.mjs` from `config/macos/scripts/` to `sjust/scripts/` to colocate with recipes
- `sf-agents-refresh` now accepts both `force` and `--force` to trigger a forced update
- `githuman-start` now opens the browser automatically when a GitHuman instance is already running for the directory
- Show upstream-available but not-yet-installed skills and agent profiles in `sf-agents-status` output, with `available / not installed` status and footer hint to run `sf-agents-refresh`
- Migrated OpenSpec installation from npm (`@fission-ai/openspec`) to Homebrew (`brew install openspec`) for simpler dependency management and version alignment, with automatic cleanup of the legacy npm package
- Changed Slack notifications to run as a daily 10:30 Europe/Rome digest that summarizes the previous day's meaningful `CHANGELOG.md` additions on `master`, with manual replay/preview support and GitHub Actions run summaries
- Refactored `sparkdock-agents-status` to use `gum table` for polished terminal output with colored status values, replacing printf-based column formatting
- Unified agent skills and agent profiles into a single sync system (`sparkdock-agents-sync`, `sparkdock-agents-status`) supporting per-tool agent profiles alongside skills, with v2 manifest and upstream conflict detection
- Adopted ruff as Python formatter/linter, run via Docker before committing
- Refactored section headers across sjust recipes (libshell.sh, 00-default.just, 01-lima.just, 03-shell.just) to use `log_section` with double-border gum style
- Disabled gh (GitHub CLI) telemetry by default via `GH_TELEMETRY=false` in shell configuration
- Disabled glab telemetry by default via `GLAB_SEND_TELEMETRY=false` in shell configuration
- Regenerate opencode and openspec zsh completion files via Ansible on every install/upgrade to keep them up to date
- Changed npm global package installation state from `present` to `latest` to ensure packages are always updated to their latest version
- Changed `c` alias from `clear` to OpenCode main command. Use `clear` command directly or ctrl+l for clearing screen instead
- Consolidated Slack notification script git diff functions into single parameterized function with configurable commit count
- Migrated GitHub Copilot CLI from npm package (`@github/copilot`) to Homebrew cask (`copilot-cli`) for improved installation and update management
- Aligned `sparkdock` command with `sjust http-proxy-install-update` by adding service restart to Ansible http-proxy tasks (spark-http-proxy handles container cleanup via Docker Compose)
- Updated system requirements documentation to clarify Apple Silicon-only support (removed Intel Mac references)
- Default terminal for menu bar app changed from Terminal.app to Ghostty
- Lima quick setup now uses dynamic CPU and memory defaults like Docker Desktop: all available processors and 50% of host memory
- Renamed `sparkdock-update-repository` command to `sparkdock-fetch-updates` with improved description and updated output messages

### Removed

- **Breaking:** Removed the `writing-guard-*`, `claude-gh-gate-*` and `codex-writing-guard-*` recipes; use `sf-harness-guards [install|uninstall|info]`
- Removed macOS 15 (Sequoia) support: installation and provisioning now require macOS 26 (Tahoe), and CI runs on macOS 26 only
- Removed the retired Swiftly formula, its macOS state, and the Swift.org 6.3.3 toolchain installed for menu bar builds

- Removed the dinghy-proxy to http-proxy transition, 14 months after it landed: the `run-http-proxy` and `run-dinghy-proxy` compatibility symlinks are no longer created, and the block that deleted old dinghy binaries and copied `~/.dinghy/certs` is gone (`spark-http-proxy` creates its own config and certs directories on every run). Symlinks already present on a machine keep working; they are simply no longer managed
- Removed `config/bin/test-dnsdock`, a 2022 smoke test for the pre-Traefik dnsdock DNS layer that nothing referenced and provisioning never installed
- Removed the `docker-prune` recipe, which duplicated the Docker half of `system-cleanup`
- Removed the unused `uid` and `shell` variables from `sjust/recipes/00-default.just`; both were backtick assignments evaluated on every `sjust` invocation, and `shell` read `/etc/passwd`, which holds no regular user on macOS
- Removed the AGENTS.md "OpenSpec Change" pointer to `openspec/changes/unified-agents-sync/`, a path that `.gitignore` excludes, so it never resolved for anyone cloning the repository
- Removed the GitHub Copilot quota and model-limit tooling now that Copilot has moved to a different billing model: the `sf-copilot-model-limits`, `sf-copilot-model-list` and `sf-copilot-premium-usage` recipes, the `copilot-models.mjs`, `copilot-usage.mjs`, `lib/copilot-auth.mjs` and now-orphaned `lib/gum.mjs` scripts, and the hand-maintained `provider.github-copilot` model limit overrides in `config/macos/opencode.json`, which OpenCode now resolves from models.dev
- Removed the stale Docker Desktop recipes, leaving `docker-desktop-diagnose` as the only one in the group: `docker-desktop-enable-host-networking` and `docker-desktop-disable-host-networking` wrote the `EnableHostNetworking` key that Docker Desktop no longer reads, `docker-desktop-install-version-4412` pinned a May 2025 build, `docker-desktop-restart` only wrapped `docker desktop restart`, and the kernel-networking-for-UDP pair is superseded by the toggle in Docker Desktop's own network settings; the now-unused `_docker_desktop_*` private helpers and the `docker_settings_file` variable are gone with them
- Removed the Lima VM integration: the `01-lima.just` recipe file and all `lima-*`, `switch-to-lima-docker-context` and `switch-to-docker-desktop-context` recipes are gone, and the `lima` Homebrew formula is now uninstalled during provisioning
- Removed the experimental Sparkdock AI assistant: `bin/sparkdock-ai`, the `src/sparkdock-ai` Python engine, the `sjust sparkdock-ai` and `sjust sparkdock-configure-llm` recipes, and the `llm` Homebrew formula (now uninstalled during provisioning)
- Removed `sjust sf-skills-refresh` backward-compatible alias (use `sf-agents-refresh` instead)
- Removed `sjust sf-skills-status` backward-compatible alias (use `sf-agents-status` instead)

### Fixed

- `sjust shell-ghostty-setup` (also `ajust` on Linux) no longer deletes a symlinked Ghostty config or overwrites `~/.config/ghostty/user`
- `ajust sf-harness-upgrade` no longer fails on Arch Linux, which has no Homebrew
- The Agent skills update check reports updates again after `sf-harness-status` or an interrupted sync
- `sf-harness-sync` installs changes to every file of a skill, not only `SKILL.md`, and removes files deleted upstream
- `sf-harness-sync` and `sf-harness-status` detect local changes to every file of a skill
- `sf-harness-upgrade` no longer asks for a sudo password
- `ajust sf-harness-upgrade` completes the OpenSpec setup on Linux instead of looking for `/opt/sparkdock`
- Shells that start without `LANG`, such as Herdr or tmux panes started over SSH, get a UTF-8 locale (`C.UTF-8` on Linux, `en_US.UTF-8` on macOS) instead of running in the C locale
- The starship prompt shows the operating system icon again instead of a blank space at the start of the line
- `sjust shell-enable` recognizes an existing Sparkdock block that uses another path, such as `/opt/sparkdock`, and no longer offers to add a second one
- `sjust shell-disable` reports a hand-written Sparkdock block and how to remove it, instead of saying Sparkdock is not enabled, and removes a block written by `shell-enable` at any path
- `sf-harness-agent-workspaces` accepts a root reached through a symlink and treats paths through symlinks to the root as the root
- The Sparkdock shell keeps an SSH agent forwarded with `ssh -A` instead of starting an empty one
- Shells started from another shell (`zsh`, `exec zsh`, tmux or Herdr panes) load Sparkdock's oh-my-zsh setup again; it no longer exports `ZSH`
- fzf key bindings and completion load on Linux too, through `fzf --zsh` or the package's files, unless atuin or fzf already owns Ctrl-R
- The shell README's `lifetime` example moved from `~/.config/spark/shell.zsh`, which loads after oh-my-zsh and had no effect, to `~/.zshrc` before the Sparkdock block
- Fixed provisioning failing when a formula Sparkdock removes, such as `lima`, is required by another installed package such as `colima`: the formula is now kept with a warning naming the packages that need it
- Fixed harness commands losing their warnings and errors after a spinner on a terminal, and printing `/dev/tty` errors when run without one
- The Codex writing guard no longer tells Codex to read a file in parts when one command covers it
- Provisioning removes the legacy `sparkfabrik-plugins` Claude Code marketplace, its `@sparkfabrik-plugins` plugins and their cache, which failed with `Repository not found` without access to the private repository; the plugins come from the claude.ai organization sync, and `drupal-migrate` is reinstalled from the `sf-agents-harness` marketplace
- Fixed OpenSpec 1.x commands, prompts and skill copies staying in the home folder after the upgrade to OpenSpec 2.1: `sf-openspec-install-global` removes, for the tools it configures, only the files whose name and frontmatter match what OpenSpec 1.x generated
- Fixed the managed Claude Code statusline showing `CAVEMAN:CAVEMAN` with caveman 4.x, which writes the active skill id instead of the mode name: `caveman` now renders as `CAVEMAN`, `ultracave` as `CAVEMAN:ULTRA` and `megacave` as `CAVEMAN:WENYAN`
- Fixed `herdr-agent-resume` recipes printing a `just` "recipe failed" line after the command already reported the problem
- Fixed `sf-openspec-install-global` failing with OpenSpec 2.1: it installs the global skills with `openspec init --scope global` from `~/.local/share/sparkdock/openspec-global`, so nothing is scaffolded in the home folder, and a failed skills refresh only warns
- Fixed the writing guard missing publishing calls in commands with a heredoc: a GraphQL mutation that creates or updates a PR or MR, inline or through variables, a file or standard input, now needs the description reference, a quoted `gh api` header no longer hides the endpoint, and a `gh` or `glab` call on any line is checked whatever quotes or heredocs come before it
- Fixed the Claude writing guard denying every PR, MR and comment publish when its hooks were registered by an older sparkdock or outside the user settings: it skips a reference it cannot confirm after one request
- Fixed `sf-harness-sync` leaving an enabled writing guard with an outdated hook registration: it now re-registers it
- Fixed Claude settings writes replacing a symlinked `settings.json` with a regular file
- Fixed the Codex writing guard rejecting reads of skills and references longer than Codex's output limit, which made Codex read the same file again: it now accepts a file read in parts and asks only for the missing lines
- Fixed the writing guard skipping `gh` and `glab` commands that pass their text through a heredoc, such as `--description "$(cat <<EOF ...)"`, including calls behind `env` or `rtk proxy` and fields late in a long command, without treating a `gh` call inside quotes or a quoted heredoc as a command
- Fixed the writing guard treating every `gh api` and `glab api` call with a field as prose, such as starting a pipeline; only body, description, note, title, message, comment, content, GraphQL and `--input` calls count, and only a write to the PR or MR itself, not its comments or notes, needs the description reference
- Fixed Codex listing every SparkFabrik skill twice: sparkdock no longer links skills into `~/.codex/skills`, removes the links it made there, and the Codex writing guard finds skills in `~/.agents/skills`, where Codex reads them
- Fixed Herdr app telemetry provisioning to warn about non-object settings and fail when it cannot write the enforced value
- Kept Herdr app settings permissions, avoided repeat herdr-core installs from the app bundle, reported failed installs, and removed links to an absent skill router
- Fixed `drupal-org-cli` suggesting a PHP install when PHP is present: a PHP that does not start now reports its error with a `pacman -Syu` hint on Arch, and missing extensions point to `sf-toolbox`
- Fixed `drupal-org-cli` printing a Python traceback when GitHub refuses the release lookup; it now reads releases through the logged-in `gh` when available and prints a clear error otherwise
- Fixed `sjust macos-battery-health` reporting no battery when the system power data cannot be read; it now prints an error and exits 1, and takes the adapter and charging state from the battery controller when the system report has no charger data
- Fixed the HTTP proxy showing as up to date after an upgrade that failed during provisioning: `sparkdock-check-updates http-proxy` now exits 4, shown as "Retry", until an upgrade completes
- Fixed a `sparkdock` run that skipped tags counting as a completed update
- Fixed Sparkdock Manager and the terminal hub not showing an update that did not complete: the Sparkdock row now shows "Retry" in the menu bar and "update did not complete" in `sparkdock tui`
- Fixed Sparkdock showing as up to date after an upgrade that failed during provisioning, for example with a wrong password: `sparkdock-check-updates sparkdock` now exits 4 until a run completes
- Fixed Sparkdock Manager status rows showing "Up to date" when a check fails: every row now reads `sparkdock-check-updates`, and a failed check shows the row as "Unavailable", including the Homebrew vulnerabilities row
- Fixed `sparkdock-check-updates` reporting a failed check as up to date: a failed fetch for `sparkdock`, `http-proxy` or `agents`, or a failed `vulns` scan, now exits 2, which the terminal hub shows as unknown
- Fixed Sparkdock Manager no longer reporting new Homebrew versions: checks refresh stale Homebrew data again, manual refresh runs `brew update`, and a failed check shows the Homebrew row as unavailable instead of up to date
- Fixed Ctrl+Enter toggling fullscreen in Ghostty instead of reaching Claude Code: the base Ghostty config now sends it as a CSI-u key sequence
- Fixed provisioning failing when the `charmbracelet/tap` Homebrew tap cannot be added; `gum` now installs from homebrew-core and the tap is removed
- Fixed Sparkdock Manager draining the battery by rerunning every update check every few seconds on machines with VPN or Docker networks; checks now run on launch, wake, real network changes, manual refresh and once a day, and the Homebrew vulnerability scan is cached for a day
- Fixed the caveman setup failing with "Caveman installer not found" on caveman 3.2.0; it now finds the installer from the caveman package metadata, falling back to the known layouts
- Fixed `sjust sf-harness-sync` suggesting `sparkdock-agents-sync --force`, a script that is not on `PATH`, when it skips locally modified or orphaned resources; the hint now names `sjust sf-harness-sync force` (`ajust` on Linux)
- Fixed the RTK OpenCode plugin failing to load on OpenCode 2.x with "Plugin must export a default definition": `sjust sf-rtk-setup` now installs an OpenCode 2.x version of the plugin over the one `rtk init` generates ([rtk#3898](https://github.com/rtk-ai/rtk/issues/3898))
- Fixed installed herdr integrations going stale: the herdr skill setup now refreshes every integration that `herdr integration status` reports as outdated, which restores the OpenCode plugin on OpenCode 2.x
- Fixed macOS 15 compiler compatibility, non-interactive menu bar rebuild reuse, CLT rollback, and missing-input fingerprint failures

- Fixed the Sparkdock menu bar app aborting at launch with `unable to find bundle named SparkdockManager_SparkdockManager` after the Swift 6.4 command line tools update: `menu.json` and the logo are now embedded in the binary, `sparkdock-manager --status` checks them, the install and start commands verify the LaunchAgent is actually running, and the single-instance check no longer mistakes a shell mentioning the binary for a running copy
- Fixed provisioning warning on every run when Homebrew reports a newer Command Line Tools release: that alone is now one informational line pointing at Software Update or `sjust sparkdock-menubar-reinstall`, and no sparkdock message suggests `xcode-select --install` any more

- Fixed the menu bar app build failing on machines with Command Line Tools only: it retries with Swift's native build system, a failed build reports the compiler error instead of a Command Line Tools hint, and `sjust sparkdock-menubar-reinstall` installs exactly one Command Line Tools package, the newest offered, instead of letting Software Update layer several
- Fixed transient cask download failures aborting provisioning by retrying cask installs and upgrades

- Fixed provisioning on Homebrew 7, which refused to add untrusted third-party taps: taps are now trusted before they are added

- Preserve malformed writing-guard settings, use defaults for empty configuration variables, and keep Claude and Codex provisioning tags separate.
- Preserve skill confirmations during brief lock contention and request writing guidance for close comments.

- Claude hook installation now honors `CLAUDE_CONFIG_DIR` and preserves unrelated handlers in shared hook groups.

- Fixed gum 2.x terminal query replies leaking onto the spinner line and into the next shell prompt during `sf-harness-sync` and other `run_with_spinner` commands

- Fixed a locally modified skill that moved to another category being told to run `--force`, which would have deleted the local edits rather than restoring the skill

- Fixed the Sparkdock Manager menu showing an outdated Claude Code usage reading (for example a lingering `Credentials expired`) long after the OAuth token was refreshed: usage now re-checks when the menu opens, throttled to the `claude-usage` cache window, in addition to the existing wake and network-change triggers
- Fixed install-once casks being skipped forever after an interrupted `brew upgrade`. Homebrew moves the app into a Caskroom `.upgrading` staging directory before replacing it, so an upgrade that dies partway leaves an empty `.app` directory behind. The detection step accepted that with a `-d` test, and `brew list --cask` still reported the cask as installed, so provisioning reported success while the app stayed missing. A bundle found at `/Applications` or `~/Applications` now counts as installed only when it carries a `Contents/Info.plist`, and the install step passes `force` so a hollow bundle is replaced instead of aborting the run with "It seems there is already an App at ...". `brew list --cask` remains the fallback for a cask whose bundle is not at either standard path (a custom `HOMEBREW_CASK_OPTS=--appdir=...`, a bundle filed into a subfolder, or an entry declared without an `app` name), so those are not force-reinstalled on every run
- Fixed provisioning aborting at the cask upgrade step with `Error: No casks found for google-cloud-sdk`: Homebrew renamed the Google Cloud SDK cask to `gcloud-cli`, so the package list no longer resolved and the Ansible conditions gating the gcloud component setup silently stopped matching. The package list, those conditions, the `system-gcloud-reconfigure` recipe and the `brew info` hint printed by the interactive installer now use `gcloud-cli`; the `share/google-cloud-sdk` paths are unchanged because the renamed cask still installs its artifacts there
- Fixed provisioning failing at the `claude-usage` install step with `curl: (56) The requested URL returned error: 403`: resolving the latest release was delegated to the upstream installer, which asks `api.github.com`, and that endpoint is rate limited per IP, so CI runners on shared addresses were refused and the whole run aborted. The wrapper now resolves the tag from the `github.com` release redirect and pins it, so no API call is made; if the redirect cannot be read it falls back to the previous behaviour
- Fixed Sparkdock Manager process checks leaving timed-out commands running, stale Claude usage refreshes overwriting newer results, incorrect single-update grammar, and menubar provisioning under-reporting Claude provider installations
- Fixed the caveman setup script aborting provisioning with `Cannot find module .../install.js` whenever upstream relocates its native installer, which it has now done in both directions (`bin/` to `cli/`, then back to `bin/`). The setup and uninstall paths resolve the entrypoint at runtime, probing `bin/install.js` then `cli/install.js`, so either upstream layout works, and report a clear error when neither exists instead of failing with a Node stack trace
- Fixed overlapping Claude Code usage rows in Sparkdock Manager and adjusted menu heading sizes for clearer hierarchy
- Fixed Option+Backspace deleting a single character instead of the previous word in the Ghostty base config, by binding `alt+backspace` to `ESC DEL` rather than setting `macos-option-as-alt`, which would stop Option composing `@`, `#`, `[`, `]`, `{` and `}` on the Italian Mac layout
- Fixed the AGENTS.md privilege-escalation section, which described the become password as being collected via `--ask-become-pass`. The play uses `vars_prompt` instead, precisely because `--ask-become-pass` never defines the `ansible_become_pass` template variable the cask tasks depend on. The TUI section carried the same error, contradicting the test that asserts the flag is absent
- Fixed the OpenCode deploy message reporting 175 permission rules when the config holds 172
- Fixed a spurious ignored `ERROR` on fresh installs from the `_sjust` completion ownership task running before the file exists: it is now guarded by a stat check instead of `ignore_errors`
- Fixed provisioning aborting with `Permission denied` on user-level tasks (zsh site-functions, macos-defaults overrides) when `~/.local` is root-owned (e.g. after a Migration Assistant transfer): full interactive runs now detect the wrong ownership and chown the tree back to the user before any task writes under it
- Fixed pkg-based cask installs (`docker-desktop`, `zoom`, ...) failing on every fresh interactive provisioning with `sudo: a terminal is required to read the password`: `--ask-become-pass` never defines the `ansible_become_pass` template variable, so the `homebrew_cask` `sudo_password` wiring and the fail-fast password validation silently never received the password. The playbook now collects it via a play-level `vars_prompt` (same `BECOME password:` prompt, also feeds privileged tasks), all entry points were aligned (justfile, sjust recipes, `sparkdock tui`, headless/tag-only runs suppress the prompt with `-e ansible_become_pass=`), `is_ci_environment()` treats a real terminal as interactive so stray CI-style variables can no longer silence the prompt, and the entrypoint prints which mode it picked
- Fixed provisioning failing late with `sudo: a terminal is required to read the password` on pkg-based casks (e.g. `docker-desktop`, `zoom`) when the `BECOME password:` prompt was answered with an empty or wrong password: the become password is now validated against `sudo` right at the start of the playbook (`no_log`, never echoed) and the run aborts immediately with a clear re-run message instead of half-provisioning the machine
- Fixed `sparkdock-agents-sync` printing a spurious `WARN No 'agents/system/' directory found in upstream repo.` on every run: upstream now advertises no system agents (`catalog.json` `"agents": {}`, the-architect removed), so an absent or empty `agents/system/` is a valid state and no longer warns
- Fixed `sjust sf-openspec-install-global` ignoring the tool list once `~/openspec` exists: the script now always runs `openspec init` with the requested tools (additive and idempotent) before refreshing with `openspec update`, so new tools such as `opencode` or `github-copilot` can be added on already-provisioned machines
- Fixed `sparkdock tui` late output from a cancelled run bleeding into the next run's view (or marking the new run finished): every runner message now carries a run generation stamp and stale messages are dropped
- Fixed `sparkdock tui` child programs rendering at a stale width after a terminal resize: the child's PTY is now resized (with SIGWINCH) alongside the view
- Gated the zoxide `cd` alias behind the `CLAUDECODE`/`AI_AGENT` markers so AI coding agents get a literal `cd` (a missing relative path errors instead of frecency-jumping the agent's persistent working directory); interactive shells keep zoxide-backed `cd`, and `zd`/`z`/`zi` stay available everywhere
- Fixed the menubar provisioning aborting on the "Verify menu bar app works" task with `rc -9` (SIGKILL) on managed Macs: a freshly installed binary fires a first-exec authorization that an Endpoint Security agent (e.g. Mosyle) can deny under load; the install now clears the provenance xattr and re-applies the ad-hoc signature to warm the assessment, and the verify step retries until the agent's verdict caches
- Fixed the managed Claude Code statusline dropping the weekly (`7d`) usage when Claude Code reports a fractional `seven_day.used_percentage` (e.g. `14.0000002`): the rate-limit percentages are now reduced to their integer part before the numeric check, the same way the context percentage already is. The `5h` value was unaffected only because it happened to be a whole number.
- Fixed provisioning failing on machines that installed a package before its Homebrew tap was renamed (e.g. `skhd` pinned to `koekeishiya/formulae`): added a generic step that reinstalls any tap-qualified package whose install receipt no longer matches its declared tap, rebinding it; driven by the existing package list, no-op for fresh installs and already-correct packages
- Fixed third-party Homebrew tap installs failing on Homebrew 6.x (`HOMEBREW_REQUIRE_TAP_TRUST`) by trusting each configured tap during provisioning; guarded to no-op on Homebrew < 6
- Fixed `skhd` install failing after its upstream GitHub owner renamed `koekeishiya` → `asmvik`: repointed the tap and package to `asmvik/formulae` and added `koekeishiya/formulae` to `removed_taps`
- Fixed caveman setup silently skipping Claude Code on Linux: the official Claude installer puts `claude` in `~/.local/bin`, which is absent from the PATH during non-interactive provisioning (the sf-toolbox ansible run executes as root), so `setup_claude`'s `command -v claude` guard failed and the plugin + hooks were never wired. The caveman setup now prepends `~/.local/bin` to PATH before detecting Claude
- Fixed the caveman installer baking a version-pinned node path (e.g. `/opt/homebrew/Cellar/node/26.0.0/bin/node`) into the `~/.claude/settings.json` SessionStart/UserPromptSubmit hook commands, which broke the hooks on every node upgrade: the caveman setup now rewrites it to a version-independent value on every provisioning pass — the Homebrew symlink (`/opt/homebrew/bin/node` on macOS, `/home/linuxbrew/.linuxbrew/bin/node` for linuxbrew), a non-versioned distro path such as `/usr/bin/node` when already stable, or the bare `node` command (PATH-resolved) for version-pinned setups with no stable symlink such as nvm
- Fixed an empty `ANSIBLE_BECOME_PASS` env var silently clobbering `--ask-become-pass`: the play-level `ansible_become_pass` is now only set when the env var is non-empty (`| default(omit, true)`), so interactive become prompts (e.g. `sjust sparkdock-install-tags`) are honored instead of failing with `sudo: a password is required`
- Fixed intermittent `apply2files - Permission denied` failures during `brew install` (e.g. `gopls`) caused by root-owned `.pyc`/files under `{{ homebrew_prefix }}/lib/python*` and `Cellar/python*` — a new `become`-elevated task chowns mis-owned Python files back to the invoking user before the Homebrew package step (idempotent, no-op when ownership is already correct, skipped in non-interactive/CI runs)
- Fixed RTK rewriting `yadm` commands to `rtk git` (breaking dotfile management) by adding `^yadm` to `exclude_commands` in `config/rtk/exclude-commands.toml` — upstream bug tracked at [rtk-ai/rtk#TBD](https://github.com/rtk-ai/rtk)
- Fixed `sf-harness-upgrade` failing on non-macOS hosts (e.g. ajust on Arch Linux) with `module interpreter '/opt/homebrew/bin/python3' was not found` — `ansible/inventory.ini` now uses `ansible_python_interpreter=auto_silent` so Ansible discovers a working Python on any host, and `sf-harness-upgrade` passes `-e dev_env_dir={{sparkdock_path}}` so the playbook tracks the real sparkdock location instead of the hardcoded `/opt/sparkdock`. Same Ansible flow on macOS and Linux.
- Fixed caveman OpenCode plugin hooks never firing — upstream uses non-existent `session.created` and `tui.prompt.append` hooks; patched to use `chat.message` + `experimental.chat.system.transform` ([caveman#418](https://github.com/JuliusBrussee/caveman/issues/418))
- Added a "done" banner to the GitHub Copilot section of `sf-caveman-install` mirroring the native installer output for Claude Code and OpenCode, so the Copilot install step has matching visual weight instead of finishing on a single log line
- Improved `sf-caveman-install` log message when Copilot instructions file is a symlink — now reports whether the symlink target already contains caveman rules instead of a misleading "skipping (managed externally)" message
- Fixed caveman setup breaking OpenCode startup by removing incompatible `cavecrew-*.md` agent files that use a YAML `tools` array instead of the `permission` object OpenCode expects ([caveman#386](https://github.com/JuliusBrussee/caveman/issues/386))
- Removed `*dd *` permission pattern from OpenCode config — the wildcard prefix caused false positives on any command containing `dd ` (e.g., `git add`) by matching the substring, effectively blocking all `git add` operations
- Fixed all 113 OpenCode deny/ask permission patterns missing leading `*` wildcard, preventing command prefix bypass (e.g., `rtk git push --force`, `env rm -rf /`, `time kubectl delete`) from evading safety rules
- Fixed `shell-enable` re-prompting users who already have Sparkdock shell enhancements installed, caused by quoting mismatch in the detection string after the cross-platform refactor
- Fixed CI failure caused by `neofetch` being removed from Homebrew — dropped it from the `removed_homebrew_packages` list since the formula no longer exists
- Fixed sjust zsh tab-completion (`_clap_dynamic_completer_sjust` not found) caused by just 1.40+ switching to dynamic clap completions — replaced sed-based renaming with a custom completion file that correctly bridges sjust to just's dynamic completer
- Fixed Slack notification announcing already-released features by using zero-context git diff (`-U0`) to eliminate context lines that confused Claude AI
- Fixed zsh completions from `~/.local/share/zsh/site-functions` not being discovered when the user's `.zshrc` calls `compinit` before sourcing sparkdock
- Fixed menubar terminal commands (sjust, sparkdock, brew upgrade) closing immediately after completion by dropping into an interactive shell session
- Fixed 3 Swift compiler warnings caused by unreachable catch blocks in menubar app process-launching functions
- Fixed `gcloud-whoami` not printing the current user when not impersonating a service account
- Fixed Slack notification system to correctly identify new tool/package additions as significant features
- Fixed `NODE_EXTRA_CA_CERTS` path in copilot function to point to the correct keychain certificate bundle location (`${HOME}/.local/spark/copilot/keychain.pem`)
- Fixed GitHub Copilot CLI idempotency issue where copilot binary was incorrectly removed on subsequent runs when cask was already installed
- Fixed GitHub Copilot CLI npm to brew cask transition by reordering cleanup tasks to run before cask installation, preventing binary conflict at `/opt/homebrew/bin/copilot`
- Fixed eza alias to display group ownership by default using `-g` flag in all ls commands
- Fixed Ghostty configuration overrides being ignored by implementing two-file setup (main config + user overrides file)
- Fixed Python interpreter not found error by implementing `ensure_python3()` function that checks for missing python3 symlink and automatically relinks Python packages before running Ansible playbook
- Fixed sjust zsh completion file ownership issue where `_sjust` file could be owned by root, causing Ansible task failures
- Fixed `docker-desktop-install-version-4412` task to automatically remove incompatible docker-mcp plugin that blocks Docker Desktop 4.41.2 from starting
- Fixed `lima-destroy` command to handle VMs that are already stopped, preventing fatal error when VM is not running
- Added `set -e` to `install.macos` to fail fast on errors

### Security

- The `sparkdock tui` become password now travels the submit path as a byte slice and is zeroed right after the write to the child's PTY, instead of lingering as immutable string copies; the design is otherwise unchanged (never cached, never in argv/env/files, asked each time)
