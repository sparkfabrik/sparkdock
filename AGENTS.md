# AGENTS.md

This file provides guidance to AI coding agents when working with code in this repository.

## Platform Support

**Apple Silicon Only**: Sparkdock supports **only Apple Silicon Macs**. Intel-based Macs are **not supported**.

## Overview

Sparkdock is an automated macOS development environment provisioner built with Ansible. It provides containerized workflows and modern tooling with an integrated HTTP proxy system for local development.

## Common Commands

### Running Ansible Provisioning

```bash
# Run full system provisioning
sparkdock

# Run specific Ansible tags
make run-ansible-playbook TAGS="docker,http-proxy"
just run-ansible-playbook "http-proxy"

# Print the standard verbose Ansible output
SPARKDOCK_VERBOSE=1 just run-ansible-playbook "http-proxy"
```

### SparkJust Task Runner (sjust)

```bash
# Show available commands and list all tasks
sjust
sjust --list

# Install just the sjust tool (for manual migrations)
make install-sjust
```

**Important: Just Recipe Parameters**

Just recipes use **positional arguments**, not `parameter=value` syntax:

```bash
# ✅ Correct: positional arguments
sjust shell-enable force

# ❌ Wrong: parameter=value syntax doesn't work
sjust shell-enable force=true
```

**Exporting Parameters as Environment Variables:**

Prefix parameters with `$` to export them as environment variables in shebang recipes:

```just
my-recipe $param="default":
    #!/usr/bin/env bash
    # $param is now available as environment variable
    echo "Value: ${param}"
```

Without the `$` prefix, parameters require `{{param}}` interpolation in recipe lines.

**Deprecated Command Aliases:**

When renaming commands, use `[private] alias` to route old names to new ones without body duplication. Private aliases are hidden from `--list` but still callable:

```just
# Deprecated aliases (hidden from --list, silently route to new names)
[private]
alias old-name := new-name
```

This avoids tech debt from duplicated recipe bodies. Old names work silently — users discover new names naturally from `sjust --list`. Never duplicate full recipe bodies for backward compatibility; always use this pattern instead.

### HTTP Proxy Management

```bash
spark-http-proxy start           # Start proxy services
spark-http-proxy stop            # Stop proxy services
spark-http-proxy status          # Check service status
```

### Development Workflow

```bash
# Run specific Ansible tasks by tags
sjust install-tags "docker,keyboard"
```

## Architecture

### Directory Structure

- `/opt/sparkdock/` - Main installation directory
- `ansible/` - Ansible playbooks and configuration
- `sjust/` - SparkJust task runner with recipes
- `config/` - System configuration files and package lists
- `bin/` - Executable scripts
- `http-proxy/` - HTTP proxy system (cloned separately)

### Core Components

**Ansible Provisioning System:**

- Main playbook: `ansible/macos.yml` → `ansible/macos/macos/base.yml`
- Package definitions: `config/packages/all-packages.yml`
- Supports tagging for selective installation
- Terminal output: start playbooks with `run_ansible_playbook` (`bin/common/utils.sh`), not `ansible-playbook`. It selects `ansible/callback_plugins/sparkdock_terminal.py`, which prints one line per finished task, `debug` messages, `log_warn` output and failures, and writes the commands, output and errors of every task to `~/.cache/sparkdock/ansible.log`. That log keeps only an allowlist of result fields, because facts hold the exported environment and `slurp` returns whole files: set `no_log: true` on a task whose output is secret. CI and `SPARKDOCK_VERBOSE=1` get `-v` instead. Guard diagnostic `debug` tasks with `when: ansible_verbosity >= 1`

**Privilege escalation (`become`/sudo).** The play in `ansible/macos/macos/base.yml` runs **unprivileged** (`become: no`); root work is elevated per-task, so the run never forces a sudo password for the whole playbook. The become password is collected by the play's own `vars_prompt` (prompts once, interactive runs only); `just run-ansible-playbook` adds `--become` in CI so nothing is prompted there (gated by `CI`/`GITHUB_ACTIONS` via `is_ci_environment`). **Do not switch this to `--ask-become-pass`**: that flag feeds Ansible's become machinery but never defines the `ansible_become_pass` template variable, so every `{{ ansible_become_pass }}` reference below would break. `vars_prompt` defines the variable and feeds become. There is no `ANSIBLE_BECOME_PASS` env var anymore — the password is held in memory, never exported. Non-interactive callers that must not prompt pass `-e ansible_become_pass=` explicitly. Because Homebrew refuses to run as root, the brew/cask/npm tasks stay `become: false`; cask tasks (which can't use Ansible's become at all) pass the same natively-collected password to the module via `sudo_password: "{{ ansible_become_pass | default(omit) }}"`. **To run a task as root, add `become: yes` to that task** (the play does not elevate, so root tasks must opt in explicitly). Guard root tasks that must not run in CI with `when: not is_non_interactive`.

**SparkJust Task Runner:**

- Wrapper around Just task runner: `sjust/sjust.sh`
- Recipe files in `sjust/recipes/` with modular task definitions
- User customizations via `~/.config/sjust/100-custom.just`
- Keep recipe files clean and focused on task orchestration
- Extract complex logic into reusable functions in `sjust/libs/libshell.sh`
- Use `source "{{source_directory()}}/../libs/libshell.sh"` to load shared utilities

**HTTP Proxy Integration:**

- Clones SparkFabrik HTTP proxy to `/opt/sparkdock/http-proxy`
- Configures DNS resolver for `.loc` domains
- Manages SSL certificates with mkcert

### Package Management

- Homebrew packages and casks defined in YAML
- Automatic tap management and cleanup
- Version-specific packages (Node 20, PHP 8.2)
- Removed packages tracking for clean uninstalls

## Shell Script Standards

**Bash version.** Sparkdock targets **bash 5.x** (Homebrew's `bash` formula, listed in `config/packages/all-packages.yml`). macOS ships `/bin/bash` 3.2, but `#!/usr/bin/env bash` resolves to the Homebrew interpreter on sparkdock-provisioned machines. You can use `declare -A`, `mapfile` / `readarray`, `${arr[-1]}`, `[[ -v var ]]`, and other bash 4+ idioms freely — no need for 3.2-compat workarounds.

All shell scripts must:

- Use `#!/usr/bin/env bash` shebang
- Include `set -euo pipefail` for error handling
- Use `${variable}` syntax with braces (never bare `$variable`)
- Use `local` for function variables to avoid namespace pollution
- Pass shellcheck validation (see below)
- Prefer early-return / guard-clause style over `else` branches when checking pre-conditions:

```bash
# Good: guard clause, no else
if ! command -v cirrus >/dev/null 2>&1; then
    brew install cirruslabs/cli/cirrus
fi

# Avoid: unnecessary else branch
if ! command -v cirrus >/dev/null 2>&1; then
    brew install cirruslabs/cli/cirrus
else
    echo "Cirrus CLI is already installed"
fi
```

**Shellcheck Validation**

Before committing changes to shell scripts, run shellcheck using the official Docker image:

```bash
docker run --rm -v "$(pwd):/src" koalaman/shellcheck:stable /src/bin/sparkdock-agents-status
```

## Python Standards

- Format all Python files with **ruff** before committing
- Run via Docker: `docker run --rm -v "$(pwd)/src:/src" ghcr.io/astral-sh/ruff:latest format /src`
- Lint check: `docker run --rm -v "$(pwd)/src:/src" ghcr.io/astral-sh/ruff:latest check /src`

## Go Standards

The terminal hub lives in `src/tui/` (a self-contained Go module, see the
**Sparkdock TUI** section). All Go work happens inside that directory.

**Always run these before committing any `.go` change**, in order. CI runs the
same gates (`.github/workflows/test-tui.yml`), so a skipped step here becomes a
red check on the PR:

```bash
cd src/tui
gofmt -l .               # MUST print nothing. If it lists files, run: gofmt -w .
go vet ./...             # static analysis; MUST be clean
go build ./...           # MUST compile
go test ./... -count=1 -race   # -count=1 defeats the test cache; -race matches CI
```

- **Formatting is non-negotiable.** `gofmt -l .` listing a file fails CI. Never
  hand-format; run `gofmt -w .`. Do not reformat files you did not change.
- **`-count=1`** on tests bypasses Go's result cache, so a green run reflects the
  current code rather than a cached pass.
- **Editor diagnostics about "inefficient `WriteString`" or "use `max`"** from
  staticcheck/gopls are advisory style hints, not CI gates (CI runs `go vet`, not
  staticcheck). Do not chase them unless you are already editing that code.
- **Design pattern.** Keep packages pure-core with side effects injected: parsing
  and orchestration take an injected command runner (see `internal/status`,
  `internal/sysinfo`, `internal/runner`) so they are unit-tested without invoking
  real binaries. New packages follow the same shape.
- **Cross-platform builds.** The binary ships only on macOS, but the code carries
  no build constraints and cross-compiles to linux, which is why CI runs on
  `ubuntu-latest`. Do not add `//go:build darwin` unless a file genuinely needs a
  macOS-only API; runtime tool calls (`system_profiler`, `afplay`) are plain
  strings and compile everywhere.

## Markdown Formatting

After creating or editing any Markdown file (`.md`), **always** run the
formatter before committing. Never format Markdown by hand -- delegate to
the tool.

## Code Quality Standards

**CRITICAL: Trailing Whitespace**

- **NEVER** commit trailing whitespace (spaces/tabs at end of lines)
- Git will warn about trailing whitespace during commits
- Always clean up trailing whitespace before staging changes
- Use your editor's "show whitespace" feature to identify issues
- This applies to ALL files: Swift, shell scripts, YAML, Markdown, etc.

**JavaScript Style**

- Always use braces for `if`, `for`, `while`, and similar control statements, even for single-line bodies

**CHANGELOG.md Conventions**

**MANDATORY**: Every commit that changes user-visible behavior, adds features, fixes bugs, removes functionality, or refactors existing behavior **MUST** include a corresponding `CHANGELOG.md` entry under `## [Unreleased]`. This is not optional — treat a missing changelog entry as a build failure. The only exceptions are pure documentation or test-only changes with zero user-facing impact.

This project uses a daily Slack digest that parses `CHANGELOG.md` to detect and announce new entries. Malformed sections (duplicate headers, wrong categories) **break the digest silently**. Follow these rules strictly:

- Follow [Keep a Changelog](https://keepachangelog.com/) format
- **One header per section**: Each `### Added`, `### Changed`, `### Fixed`, `### Removed`, `### Deprecated`, `### Security` must appear **exactly once** under `## [Unreleased]`. Never create a duplicate section header — always prepend entries to the existing section
- **Standard section order**: Added, Changed, Deprecated, Removed, Fixed, Security. Do not intersperse or reorder sections
- **Correct categorization**: Entries must match their section. New features/tools/commands go under `### Added`, not `### Changed`. Use `### Changed` only for modifications to existing behavior. Use `### Fixed` for bug fixes. If an entry starts with "Added", it belongs under `### Added`
- **New entries go at the top** of their section — newest first, preserving temporal order
- **Never reorder existing entries** — only prepend above them
- **One line per entry**: Keep entries concise, no excessive detail. Do not use `####` sub-headings or multi-level nesting inside `## [Unreleased]`
- **No trailing whitespace** on any line

## Testing

- Ansible playbooks should be idempotent
- Run Python unit tests with `just test-python` (stdlib `unittest`; also runs in CI via `.github/workflows/test-python.yml`)
- Test HTTP proxy with `test-http-proxy` command
- Verify package installations with assertion tasks
- Check system state with `sjust device-info`

## Sparkdock Manager (Menu Bar App)

A Swift-based menu bar application provides battery-efficient visual update notifications using modern async/await patterns:

### Key Features

- **Event-Driven Updates**: Checks run on launch, system wake, network changes, manual refresh, and a daily `NSBackgroundActivityScheduler` fallback. The only timer keeps the Claude usage on the menu bar icon current: it rechecks `claude-usage --status` at most once a minute, through `ClaudeUsageRefreshPolicy`. Add no other polling timer.
- **Network Change Filter**: `NWPathMonitor` re-emits identical paths every few seconds on machines with VPN, Tailscale, or Docker interfaces. `NetworkChangePolicy` only triggers a check when connectivity returns or the physical interface type changes. Keep every new trigger behind a similar filter.
- **Single Full Check**: Triggers are dropped while a full check is running. The Refresh button stays disabled until it ends.
- **Cached Vulnerability Scan**: `sparkdock-check-updates vulns` answers from a 24-hour cache in `~/.cache/sparkdock/brew-vulns`. Manual refresh and post-upgrade rechecks pass `--force`.
- **One Source per Row**: Every System status row runs `sparkdock-check-updates <subsystem>`, never `sparkdock.macos` or `brew` directly. `CheckStatus.from(exitCode:)` maps the exit code (0 needs attention, 1 up to date, 3 not configured, 4 last update did not complete, shown as "Retry" with the upgrade action, anything else or a timeout unavailable), and `renderStatusRow` draws every row from that state. An unavailable row never tints the icon.
- **Fresh Homebrew Data**: `sparkdock-check-updates brew` runs `brew outdated` with Homebrew auto-update on. Do not set `HOMEBREW_NO_AUTO_UPDATE` for it: nothing else refreshes Homebrew's formula and cask data, so the Homebrew row would stop reporting new versions. Manual refresh passes `--force`, which runs `brew update` first.
- **Modern Swift Concurrency**: Uses structured concurrency with proper cancellation and timeout handling
- **Resource Debugging**: Enhanced logging for missing logo/resource troubleshooting

### Building and Testing

```bash
cd src/menubar-app
make build                    # Build the app
make test                     # Test build
make install                  # Install manually (requires sudo)
make uninstall               # Remove installation
```

The menu bar app builds with the selected Apple Swift compiler and SDK. `.swift-minimum-version` sets the minimum compiler version, currently `6.1`; it does not pin an exact release or install another toolchain. Run `make check-swift-version` from `src/menubar-app` to check the compiler. `make build` and the Ansible build task check it before compiling and report an actionable error for older or unavailable compilers. The build retries with `--build-system native` if the default backend fails.

Provisioning reuses a healthy installed menu bar bundle when its source fingerprint matches. The SHA-256 covers `Package.swift`, `Package.resolved` when present, `Sources/**` (including resources), `Info.plist`, `bundle.sh`, `Makefile`, `.swift-minimum-version`, the version-check script, and the fingerprint script. The verified stamp is the adjacent `Sparkdock Manager.app.source-fingerprint` sidecar, written after LaunchAgent running verification (or a successful CLI `--status` check in non-interactive runs); it stays outside the signed bundle. CI uses the CLI check because it has no Aqua verification.

Use `SPARKDOCK_FORCE_MENUBAR_BUILD=1 sparkdock` to force rebuilding; `sjust sparkdock-menubar-reinstall` sets this flag automatically. Run `src/menubar-app/test-source-fingerprint.sh` after changing fingerprint inputs. CLT-only CI tests the installed tools and the newest package Software Update offers separately, using installed `--status` checks rather than GUI assertions. No offered CLT package fails the newest-tools job explicitly.

### Integration

- Built automatically during Ansible provisioning with `menubar` tag
- Replaces old launchd-based update notifications
- Auto-starts at login via launch agent (local development only)
- CI environments skip LaunchAgent installation for better automation

## Sparkdock TUI (Terminal Hub)

A Go/bubbletea terminal hub under `src/tui/`, the terminal twin of the menu bar
app. It is an **opt-in front end**: launched with `sparkdock tui`, never by bare
`sparkdock` (which keeps its self-update plus full-provisioning behavior). See
the **Go Standards** section for the mandatory `gofmt`/`vet`/`build`/`test` gate.

### What it does

- A flat grouped dashboard mirrors the menu bar: a status group (Sparkdock, Brew
  packages, Vulnerabilities, HTTP proxy, AI harness) fed by
  `sparkdock-check-updates` and `brew outdated`, plus a background-gathered
  system-info panel (model, serial, chip, memory, disk, macOS).
- Each action shows its **equivalent shell command** as the detail, so the CLI is
  discoverable: `Update everything` (`sparkdock`), `Upgrade Brew packages` (`brew
upgrade`), `Show Homebrew vulnerabilities` (`brew vulns`), `Sync AI harness`
  (`sjust sf-harness-sync`), the `HTTP proxy` group (`spark-http-proxy …`), and
  `d` for device info (`ayse-get-sm`).
- A shared Runner streams output above a pinned statusline via two renderers
  behind one interface: **structured** (decodes the `ansible/callback_plugins/sparkdock.py`
  stdout callback's `@@PHASE`/`@@TASK`/`@@STAT`/`@@DONE` markers) and **terminal**
  (a VT emulator for programs that redraw in place, like `brew`).
- Privileged runs answer the play's `vars_prompt` (`BECOME password:`) rather than
  passing `--ask-become-pass`; the password is entered on a masked page and
  written to the process PTY. **It is never cached, never put in the
  environment, argv, or a file, and is asked for each time.** Do not add caching.
  `internal/runner/runner_test.go` asserts both the absent flag and the absent
  `ANSIBLE_BECOME_PASS` env var, so those guarantees are enforced by tests.

### Building and testing

```bash
cd src/tui
go build -o .build/sparkdock-tui ./cmd/sparkdock-tui   # build the binary
go test ./... -count=1                                  # run the suite
```

- The full binary is built during provisioning via the `tui` Ansible tag
  (`become: false`, no sudo). `sparkdock tui` builds it on first use and rebuilds
  whenever `src/tui` is newer than the installed binary.
- To run the binary against a dev checkout (not the installed `/opt/sparkdock`),
  set `SPARKDOCK_ROOT` to the repo root; otherwise the callback plugin and status
  binaries resolve against `/opt/sparkdock` and fail. The `sparkdock` entrypoint
  exports `SPARKDOCK_ROOT` for you.
- Disable the logo-click chime in tests or headless use with
  `SPARKDOCK_TUI_NO_AUDIO=1`. The TUI needs a TTY; with no TTY it takes a headless
  path (currently a stub).

### Not yet wired

- The dashboard's self-update action is hidden (not a dead button); the
  `Update everything` action and bare `sparkdock` cover self-update. The
  headless delegate (`sparkdock-tui update` / `--no-tui`) execs the `sparkdock`
  bash entrypoint; a bare non-TTY invocation refuses with guidance.

## macOS System Defaults

`sjust macos-defaults` applies a curated set of macOS preferences (data: `config/macos/defaults.yml`, code: `sjust/scripts/macos-defaults/`, idempotent, per-key snapshot/undo). **Keep the curated YAML to universally-useful defaults only** — personal preferences (dock, finder layout, smart-quotes, trackpad, …) go in user overrides at `~/.local/spark/macos-defaults/overrides.yml`, not the curated set. Run `sjust macos-defaults-info` to inspect.

## Claude Code Statusline

`config/bin/sparkfabrik-claude-statusline` renders the bar Claude Code shows under the prompt. It is **opt-in**: there is no Ansible task, and it is wired up only by `sjust claude-statusline-enable`, which writes the `statusLine` key into `~/.claude/settings.json`.

- **Manager**: `sjust/scripts/claude-statusline.py` (`enable`, `disable`, `info`, `preview [full]`). It delegates every read, backup and write of `settings.json` to `sjust/scripts/lib/claude_settings.py`, like every other sparkdock settings mutator, so backups keep the source's mode and writes are atomic.
- **Recipes**: `claude-statusline-enable`, `-disable`, `-info`, `-preview [full]` (`sjust/recipes/shared/07-claude-statusline.just`).
- **Preview payloads**: `sjust/scripts/statusline-payloads/typical.json` (what a normal session looks like) and `full.json` (every segment the renderer can draw). Reset deadlines are written as a relative `"+seconds"` offset and resolved against the current time, so previews always show live countdowns. **Add a new segment's field to `full.json`** — it is the only place that exercises the whole bar.
- **Tests**: `sjust/scripts/lib/test_claude_statusline.py`, run by `just test-python` and in CI. The renderer tests run the real script, so they cover output, not just the manager.

The renderer runs on **every render tick**, which is what its structure is for: one `jq` pass over the payload (which also strips control bytes, so no value is washed twice), one `git status --porcelain -b` for branch, dirty state and divergence, that segment cached for 5s per session and directory under `${TMPDIR}`, and no fork for anything bash can do itself. Keep it that way — a per-field `jq` call or a `$(basename …)` costs several milliseconds per keystroke.

Segments are conditional: each appears only when the payload carries its field, so a build that does not send one simply renders a shorter bar. The single exception is the reasoning effort level, which falls back to `effortLevel` in `settings.json`. The script must always `exit 0`: Claude Code discards the whole statusline on a non-zero exit code.

The caveman segment reads `~/.claude/.caveman-active`, which the caveman plugin writes as disk state rather than payload data. The `full.json` preview cannot show this segment.

## AI Coding Agents System

Sparkdock syncs AI coding resources from the upstream `sf-agents-harness` repository. This covers two resource types managed by a unified sync system:

- **Skills**: Tool-specific instruction files (e.g., `glab`) installed to `~/.agents/skills/<name>/SKILL.md`
- **Agent profiles**: Per-tool agent configurations (e.g., "The Architect") installed to tool-specific directories (`~/.copilot/agents/`, `~/.config/opencode/agents/`)

### Key Scripts

- `bin/sparkdock-agents-sync` — Unified sync script with tool registry, skill sync, agent sync, v2 manifest
- `bin/sparkdock-agents-status` — Status display for both skills and agent profiles
- `bin/sparkdock-check-updates` — Accepts both `skills` and `agents` subcommands

### Tool Registry

Two independent registries drive the harness, each an associative array mapping a coding tool to its install directory. Adding support for a new tool requires only 2 lines (one in each array).

- **Agent profiles** (`AGENT_TOOL_INSTALL_DIR` / `AGENT_TOOL_FILENAME` in `bin/sparkdock-agents-sync`): `claude`, `copilot`, `opencode`. Profiles are written as real files, with a per-tool filename pattern (`%s.agent.md` for Copilot, `%s.md` for the others).
- **Skill symlinks** (`TOOL_SKILLS_DIR` / `TOOL_LABEL` in `bin/common/skills-symlink-shim.sh`): `claude`, `copilot`, `codex`, `opencode`. Skills are installed once to `~/.agents/skills/<name>/` and symlinked per tool. `opencode` and `codex` are listed in `TOOLS_NATIVE_DISCOVERY` and read `~/.agents/skills/` directly, so they get no symlinks; a sync removes any link into `~/.agents/skills/` left in their skills directory.

Every tool in the registry is wired up on every machine, with no per-machine gate: each tool's skills directory is created on demand and gets a column in `sf-harness-status`. Provisioning installs the tools themselves, sparkdock on macOS and sf-toolbox on Linux.

Codex CLI is in the skills registry only. It reads `~/.agents/skills` natively; `~/.codex/skills` is its deprecated location, where sparkdock only removes the links it created earlier. It stays out of the agent-profile registry because Codex custom agents are TOML files in `~/.codex/agents/` with a `name` / `description` / `developer_instructions` schema, which the upstream harness does not ship yet. Codex's own bundled skills in `~/.codex/skills/.system/` are never touched, because the shim's globs skip dotfiles.

### Manifest

Located at `~/.cache/sparkdock/sf-skills-manifest.json`. V2 format with `skills` and `agents` top-level keys. Skill entries also hold `files`, the hash of every installed file, which `bin/common/skill_files.py` uses to find updates and local changes. V1 manifests upgrade organically (no migration code). Agent entries use composite keys like `the-architect/copilot`.

### User Configuration

`~/.config/sparkdock/harness.json` (version `1`) holds the two per-user opt-in/opt-out lists, written atomically by `bin/common/skill-categories.sh`: `enabled_skill_categories` (which optional categories to install) and `disabled_skills` (which individual skills to keep installed but unlinked). Both readers fail closed — a malformed value aborts the sync rather than silently defaulting to "nothing configured", so a broken file can never re-link a skill the user turned off. The file is created on demand; there is no Ansible task for it.

The optional `auto_sync` (default `true`) turns the automatic sync off when `false`; there is no command for it.

### Automatic Sync

`bin/sparkdock-agents-sync --auto` runs every 4 hours, from the `com.sparkfabrik.sparkdock.harness-sync` LaunchAgent on macOS (tag `harness-auto-sync`) and from the `sf-harness-sync` user timer that sf-toolbox installs on Linux. It installs only when the upstream commit differs from the last completed sync, never forces, and logs to `~/.cache/sparkdock/harness-sync.log`. It covers what `sf-harness-sync` covers: RTK, caveman and sparkdock itself still update by hand.

`bin/common/harness_sync.py` owns the lock shared by manual and automatic runs and the record in `~/.cache/sparkdock/harness-sync.json`. Compare that record, never the cache's `HEAD`, to tell whether updates are installed: `sf-harness-status` moves the cache without installing anything. Every merge to the harness `main` reaches all machines within hours, so `main` requires an approval.

### Skill Relocation

A skill can move between `skills/system/` and `skills/<category>/` upstream. `cleanup_orphan_skills` in `bin/sparkdock-agents-sync` tells a relocation apart from a removal using `build_upstream_skill_index`, which maps every upstream skill to its owning category whether or not that category is enabled. Moving into an **enabled** category transfers ownership and keeps the install. Moving into a **disabled** one uninstalls the skill, reports it as a migration naming the destination and the `sf-harness-category enable` command, and prints a summary box so it is not lost in a provisioning run. A locally modified skill is kept instead, and `--force` is never suggested for it. Status renders these as `migrated` / `moved to <category>` in the amber tier, not as `orphan`. The reverse direction is handled by `cleanup_optional_skills`.

**Ordering rule for upstream reorganisations:** sparkdock must ship relocation support before the harness moves a skill, because every machine picks the move up on its next sync.

### Catalog Metadata

The upstream repo provides `config/catalog.json` with short human-friendly descriptions for each system skill and agent. The status script reads this file from the local cache (`~/.cache/sparkdock/agent-skills/config/catalog.json`) to display a DESCRIPTION column in the table. No sync changes are needed — the file is part of the cloned cache.

### sjust Recipes (`sjust/recipes/shared/01-ai-coding-harness.just`)

- `sf-harness-status` — Show full AI coding harness status (tools + skills + profiles)
- `sf-harness-sync [force]` — Fast sync: skills + agent profiles from upstream
- `sf-harness-upgrade [force]` — Full upgrade via Ansible (RTK + caveman + gh gate + skills)
- `sf-harness-skill list|enable|disable <skill>|help` — per-user opt-out for a single skill. A disabled skill stays installed in `~/.agents/skills/` and only loses its per-tool symlinks, so re-enabling is instant and offline. OpenCode reads `~/.agents/skills/` natively and still loads disabled skills
- `sf-herdr-skill-{install,uninstall}` — install or remove the `herdr` agent skill. `SKILL.md` is a static router (`sjust/scripts/herdr/skill-router.md`) that detects the Herdr TUI or herdr-core (`hc`) and loads the matching manual from `references/`. Each manual is generated from an installed binary (`herdr --skill`, `hc --skill`, `herdr-app --skill`), so it tracks the installed version instead of the upstream harness repo; a runtime that is not installed gets no manual. The skill is symlinked per tool. When the Herdr TUI is installed, it also refreshes outdated herdr integrations and installs the `claude` and `codex` ones when missing and the tool is present (`SPARKDOCK_HERDR_DEFAULT_INTEGRATIONS=0` turns that off)
- `herdr-layout-{install,uninstall}` — add or remove the SparkFabrik layout of the Herdr desktop app (`herdr-app`): a layout, a light and a dark theme, and the `sparkfabrik-*` mods it draws with, copied into the app's home (`$HERDR_APP_HOME`, else `$XDG_CONFIG_HOME/herdr-app`, else `~/.config/herdr-app`, on every OS). It also selects the layout once per app home, existing installs included (over the app's control socket when a window is open, else in its `shared.json`), and records that in `.sparkdock-layout-selected`, so later runs keep the person's choice; `SPARKDOCK_HERDR_LAYOUT_SELECT=0` turns the selection off for the recipe (provisioning does not read the shell environment). It needs the herdr-app release in `HERDR_APP_MIN_VERSION` (0.1.13) or a later one: an older app is skipped, and an app whose version cannot be read gets the files without the selection. Provisioning runs `setup.sh provision`, which respects an earlier uninstall; `herdr-layout-install` runs `install`, which undoes it. When the app is installed but was never opened, it creates the app's home first; it skips cleanly when the app is not installed. The mods are forks of Herdr's own: see `sjust/scripts/herdr-app/README.md` before changing them or after a herdr-app upgrade
- `sf-harness-guards [install|uninstall|info]`: manage the Claude Code and Codex writing guards and the Codex agent kubeconfig; see [the guard guide](docs/claude-writing-guard.md) for bypasses and missing-skill behavior. To add a guard, add a module to `sjust/scripts/harness_guards/` that declares `GUARD = Guard(...)` around a script taking `enable`, `disable` and `info`; `base.py` discovers modules in file-name order
- `claude-output-style-{set,reset,info}` — manage the default Claude Code output style. Provisioning sets `Concise` only when no style is configured, so it never overrides a developer's own choice
- `claude-statusline-{enable,disable,info,preview}` — manage the managed Claude Code statusline; see [Claude Code Statusline](#claude-code-statusline)

### Ansible Tags

- `ai-coding-harness` — umbrella tag for AI coding harness tasks
- `ai-harness` — alternate umbrella (includes sync + provision)
- `ai-harness-sync` — no-sudo tasks (RTK + caveman + gh gate + skills sync)
- `claude-gh-gate`: register only the Claude Code platform and writing skill gate hooks
- `agent-kubeconfig`: point Codex shells at the agent-only kubeconfig
- `claude-output-style` — set the default Claude Code output style
- `claude-plugin-cleanup` — remove the legacy `sparkfabrik-plugins` Claude Code marketplace and its plugins; the plugins come from the claude.ai organization sync
- `herdr` — install only the herdr agent skill, herdr-core (`hc`) from the latest release when the Herdr app is installed without it (sha256 and Herdr signature checked, no upstream install script), and `"telemetry": false` in the Herdr app settings, enforced on every run
- `herdr-layout` — install only the SparkFabrik layout of the Herdr desktop app
- `docker-address-pools` — set Docker Desktop's `default-address-pools` to `172.16.0.0/12` in `~/.docker/daemon.json` when none is set; keeps other settings, skips a file that is not a JSON object, never restarts Docker Desktop
- `ssh-hardening`: install the files of `config/macos/sshd/` in `/etc/ssh/sshd_config.d/`. `050-sparkdock.conf` turns off SSH root login on every Mac; `050-sparkdock-keys-only.conf` turns off password login only once `~/.ssh/authorized_keys` has a key, so nobody is locked out. Never turns Remote Login on or off, never turns password login back on, and warns when another file overrides the settings. Keep the `050-` prefix: sshd keeps the first value it reads, so `000-local.conf` stays available for personal overrides
- `agent-workspaces`: keep the agent workspaces in `~/sparkfabrik/agents-ws.noindex`, out of the Spotlight index
- `codex` — move an npm-installed Codex out of the way of the `codex` cask
- `ai-harness-provision` — sudo tasks (directory creation + chmod)
- `skills` — backward-compat alias

## Agent Workspaces

Agents keep the clones and worktrees of each task in `~/sparkfabrik/agents-ws/<project>-<task>/`, as the SparkFabrik managed settings tell them; `SPARKDOCK_AGENT_WORKSPACES` points the commands at another directory. `sjust/scripts/lib/agent_workspaces.py` backs the shared recipe `sf-harness-agent-workspaces <command>` in `sjust/recipes/shared/21-agent-workspaces.just`, so it runs under `sjust` and `ajust`; without a command it prints help.

- `status [--only safe|busy|protected|unsafe]` and `size` report every workspace with a verdict and its reason.
- `cleanup [--dry-run] [--include-caches] [--include-logs]` deletes a workspace only when no process, container, agent transcript from the last day, config reference or `.agent-workspace-keep` marker uses it, nothing in it changed for 3 days, and every git repository inside is clean, stashless and pushed. It needs a terminal to confirm, re-checks each path before removal and logs to `~/.local/state/agent-workspaces/`.
- `keep <name>` writes the marker.
- Every other command reports entries left in the previous location and suggests `migrate` or deleting it.
- `noindex` (macOS) moves the root to `<root>.noindex` and leaves a symlink at the old path, because Spotlight skips a directory whose name ends in `.noindex`. It refuses while a process has a file open inside the root or a running container uses it, and does nothing when `SPARKDOCK_AGENT_WORKSPACES` is set. Provisioning runs it with the `agent-workspaces` tag; it does not read the shell environment, so it always moves the default root. Never move the `.noindex` directory afterwards: git worktree links and agent session data record its real path.
- `migrate [--dry-run]` moves workspaces from the previous location, `~/.local/spark/agent-workspaces/`, into the current one, skipping any that a process or container uses or whose name already exists there. It updates worktree links between moved repositories, runs `git worktree repair` and removes the old directory once it is empty.

"Pushed" means reachable from the local remote-tracking refs: a branch deleted on the server after the last fetch still counts as pushed. Gitignored files, such as `.env` or a local database, are deleted with their workspace. Tags are not checked, because release tags fetched from upstream often sit on no branch, so a tag that exists only locally is lost with its workspace.

Symlinks in the home directory that lead to the root, and a root given as a symlink, count as the root: transcripts, references and Docker mounts that name those paths mark the workspace as in use.

Keep cleanup conservative: a new signal may only keep more workspaces, never delete more.

## Git Workflow

- **Default branch**: `master` (not `main`)
- Automatic stashing of local changes during updates
- Lock file at `/tmp/sparkdock.lock` prevents concurrent updates
- Rollback to the stored commit only when downloading the update fails
- `.last_update` and `.last_provisioned` (both git-ignored) record the last successful full run: the time, shown as "Last update" by `sparkdock` and the TUI, and the commit. Only a full run of `sparkdock` (no skipped tags), as its last step, and `install.macos`, after provisioning, write them. `sparkdock-check-updates sparkdock` exits 4 when the checkout matches origin but not `.last_provisioned`, because a run that fails during provisioning keeps the new code.
- `.last_provisioned_http_proxy` (git-ignored, in the sparkdock checkout so the proxy repository stays clean) records the HTTP proxy commit, written by the last task of the `http-proxy` Ansible tag, so every run that provisions the proxy writes it, including `sjust http-proxy-install-update`, which resets the proxy before provisioning it. `sparkdock-check-updates http-proxy` exits 4 on the same terms.

## Troubleshooting

- Lock file issues: Remove `/tmp/sparkdock.lock`
- DNS issues: Run `sjust clear-dns-cache`
- Update failures trigger automatic rollback
- Menu bar app issues: Check `~/Library/LaunchAgents/com.sparkfabrik.sparkdock.menubar.plist`
- See `TROUBLESHOOTING.md` for detailed guidance
