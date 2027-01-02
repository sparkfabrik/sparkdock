# Sparkdock Shell Configuration

This directory contains Sparkdock's modern shell enhancements for zsh with oh-my-zsh and starship integration.

## Quick Start

```bash
sjust shell-omz-setup           # Install oh-my-zsh and plugins
sjust shell-omz-update-plugins  # Update oh-my-zsh plugins
sjust shell-enable              # Enable shell enhancements
sjust shell-info                # Inspect detected configuration and the zshrc snippet Sparkdock adds
```

## Seamless Integration Philosophy

Sparkdock shell configuration is designed to **respect your existing setup**:

- ✅ **Non-intrusive**: Won't override your existing oh-my-zsh configuration
- ✅ **Configurable**: Control starship, fzf, and atuin via environment variables
- ✅ **Plugin-safe**: Won't override your oh-my-zsh plugins array if already configured
- ✅ **Detection-first**: Checks what's already loaded before initializing
- ✅ **Profile-aware**: Only symlinks terminal profiles when no existing file is present

### How It Works

When you source `sparkdock.zshrc`, it intelligently detects your existing configuration:

1. **oh-my-zsh**: Only loads if your `.zshrc` has not loaded it or set `$ZSH` (a `$ZSH` inherited from a parent shell does not count)
2. **starship**: Enabled by default. Disable by setting `SPARKDOCK_ENABLE_STARSHIP=0` or remove the variable
3. **fzf**: Enabled by default. Disable by setting `SPARKDOCK_ENABLE_FZF=0` or remove the variable
4. **atuin**: Disabled by default. Enable by setting `SPARKDOCK_ENABLE_ATUIN=1`. Wherever Atuin is installed, its hourly release check against `api.atuin.sh` is off (`ATUIN_UPDATE_CHECK=false`); export `ATUIN_UPDATE_CHECK=true` before sourcing sparkdock to keep it.
5. **Plugins**: Only sets default plugins if `$plugins` array is empty

### Controlling Optional Features

The default configuration (`sjust shell-enable`) enables starship and fzf by default, while atuin is disabled. You can customize this in your `.zshrc` **before** sourcing sparkdock:

```bash
# Starship prompt (modern, fast, cross-shell prompt) - ENABLED BY DEFAULT
SPARKDOCK_ENABLE_STARSHIP=1  # Set to 0 to disable

# fzf fuzzy finder (file search, history, etc.) - ENABLED BY DEFAULT
SPARKDOCK_ENABLE_FZF=1        # Set to 0 to disable

# Atuin history sync (encrypted cloud sync, advanced search) - DISABLED BY DEFAULT
SPARKDOCK_ENABLE_ATUIN=1      # Set to 1 to enable

source /opt/sparkdock/config/shell/sparkdock.zshrc
```

> `sjust shell-enable` adds the settings above with their default values. Each one keeps a value that is already set, so change a toggle with a line in `~/.zshrc` above the Sparkdock block, such as `SPARKDOCK_ENABLE_FZF=0`. `~/.config/spark/shell/custom.zsh` loads too late for these toggles.
>
> - Blocks written by an older `sjust shell-enable` set these toggles unconditionally: change them inside the block.
> - A toggle is read when the shell starts. After changing one, run `exec zsh` or open a new terminal.
> - Set toggles without `export`. An exported value passes to child shells, so `exec zsh` keeps it after you delete the line.

**Default States Explained:**

- **Starship**: Enabled by default - provides a modern, fast prompt that works well for most users
- **fzf**: Enabled by default - essential for fuzzy file finding and history search
- **Atuin**: Disabled by default - requires account setup, encryption keys, and cloud sync configuration

## Files

- **`sparkdock.zshrc`** - Main entry point (source this from your .zshrc)
- **`omz-init.zsh`** - Oh-my-zsh configuration (only loaded if needed)
- **`aliases.zsh`** - Modern command aliases
- **`init.zsh`** - Tool initializations (zoxide, starship, fzf, atuin)

## Features

**Core Tools (always enabled):** eza, fd, ripgrep, bat, zoxide, chafa
**Enabled by Default:** starship, fzf
**Disabled by Default:** atuin
**Oh-My-Zsh Plugins:** zsh-autosuggestions, zsh-syntax-highlighting, zsh-completions, ssh-agent

**Shell defaults.** Each one applies only when the tool or file exists, and never replaces a value you set:

- **Completions** for `gcloud`, `aws` and `spark-http-proxy`. The `spark-http-proxy` one is cached in `~/.cache/sparkdock` and rebuilt when the command changes.
- **fs-cli functions** (`fs-cli`, `fsc`, `f`) and completion from `~/.fscli/setup.sh`, once it is fs-cli 0.8.60 or later (run `fs-cli-update`): older versions reset zsh completions and could run `docker` at startup. `SPARKDOCK_ENABLE_FSCLI=0` turns this off, and `=1` loads any version. Skipped if you already define one of those names.
- **`EDITOR`**: the first of `nvim`, `vim`, `nano` and `vi`, when unset.
- **`GPG_TTY`** set to the current terminal, so `gpg` can ask for a passphrase, for example for signed commits. This one always replaces an inherited value, which would point at another terminal.
- **`gcr-ssh-agent` on Linux**: used as `SSH_AUTH_SOCK` when none is set and its socket exists.
- **`private_mode on|off`**: the shell stops saving history, in zsh and in Atuin, until you turn it off. The commands typed meanwhile never reach the history file.
- **fzf key bindings** on macOS and Linux. On Linux they are skipped when atuin or fzf already owns Ctrl-R.

**SSH agent:** the `ssh-agent` plugin reuses the session agent (launchd on macOS, a desktop keyring on Linux) that GUI apps such as Docker Desktop use, so they see the keys added in the terminal. In SSH sessions it keeps an agent forwarded with `ssh -A` (`agent-forwarding`) and otherwise starts its own, as it does when `lifetime` is set. This needs oh-my-zsh from 2026-09-10 or later (`sjust shell-omz-setup` updates it).

- **Plugin options** go in `~/.zshrc` before the Sparkdock block, because `~/.config/spark/shell/custom.zsh` loads after oh-my-zsh. For example, `zstyle :omz:plugins:ssh-agent lifetime 4h` makes keys expire, and `honor-existing no` keeps a separate agent. With both `lifetime` and `honor-existing yes`, keys do not expire: the plugin applies `lifetime` only to an agent it starts itself.
- **Keychain on macOS.** `sjust shell-ssh-keychain-enable` adds `AddKeysToAgent yes` and `UseKeychain yes` at the end of `~/.ssh/config`, so the first `ssh` or `git` command after login loads the key into the session agent with the passphrase saved in the Keychain. Settings earlier in the file still win, and `sjust shell-ssh-keychain-disable` removes them. `sparkdock` asks about it once, and `sjust shell-info` shows whether it is on. Avoid `ssh-add-args --apple-load-keychain` for the plugin: it loads only keys whose passphrase is in the Keychain and skips the others.
- **Key audit.** `sjust sec-ssh-keys-audit` lists the keys in `~/.ssh`, the `IdentityFile` entries of `~/.ssh/config` and the agent, once per fingerprint, with their algorithm, length and passphrase state. DSA keys and RSA keys below 2048 bits are critical; RSA keys below 3072 bits, private keys without a passphrase, keys it cannot read and `.pub` files that do not match their private key are warnings. For RSA keys it suggests ECDSA P-384 (`ssh-keygen -t ecdsa -b 384`); Ed25519 and ECDSA keys are fine as they are. It never asks for a passphrase. It never fails: it always exits 0, and a missing `ssh-keygen` or an agent that does not answer is printed as a warning. `--json` prints the report as JSON.
- **Your own oh-my-zsh.** If your `~/.zshrc` sets `ZSH` and loads oh-my-zsh itself, Sparkdock leaves the plugin alone: add `zstyle :omz:plugins:ssh-agent honor-existing yes` before `source $ZSH/oh-my-zsh.sh`. `sjust shell-info` warns when the terminal and the apps use different agents.

**Inspect your setup:** `sjust shell-info` (shows detected state and the exact block added to `~/.zshrc`)

**Key Bindings:**

- `Ctrl+R` - Fuzzy history search (fzf or atuin)
- `Alt+C` - Change directory with fuzzy finder
- `Ctrl+T` - Insert file path from fuzzy finder
- `ff` - Fuzzy file finder with preview

**Image Utilities:**

- `img2terminal <image>` - Display images in terminal (uses chafa with auto-detection for iTerm2/Ghostty/Kitty)

## Customization

Create `~/.config/spark/shell/custom.zsh` for personal customizations (Sparkdock sources this file after its own defaults, so it’s safe to override aliases and exports here):

The `SPARKDOCK_ENABLE_*` toggles do not work in this file, because it loads after the features they control. Set them in `~/.zshrc` instead, as shown in [Controlling Optional Features](#controlling-optional-features).

```bash
# Custom aliases
alias myproject='cd ~/projects/myproject'

# Custom functions
function mkcd() { mkdir -p "$1" && cd "$1"; }
```

Sparkdock sources this file after its own defaults, so keep personal aliases, exports, and overrides here.

The previous locations, `~/.config/spark/shell.zsh` and `~/.config/spark/shell.d/*.zsh`, still load, each before its replacement.

### List and turn off aliases

Run `sparkdock-aliases` to list the aliases and functions Sparkdock defines:

- `on`: the Sparkdock definition is in use.
- `off`: you turned it off.
- `yours`: you redefined or removed it after Sparkdock loaded.

To turn some off, write their names in `~/.config/spark/shell/disabled-aliases`, one per line, and run `exec zsh`. Blank lines and `#` comments are ignored:

```text
ls
cat   # keep the plain cat
```

An alias or function you had under the same name before Sparkdock loaded comes back. Each name is independent: with `ls` off, `lsa` runs the plain `ls` and `lt` still uses eza.

### Drop-in snippets — `~/.config/spark/shell/custom.d/*.zsh`

After sourcing `~/.config/spark/shell/custom.zsh`, Sparkdock also sources every `*.zsh` file in `~/.config/spark/shell/custom.d/` (lexicographic order). Use this directory for snippets owned by **MDM, package installers, or other tools**, not for personal aliases — those still belong in `custom.zsh`.

The convention follows the standard Unix `.d/` pattern (`/etc/profile.d/`, `/etc/cron.d/`, `/usr/lib/tmpfiles.d/`): each owner manages its own file, no shared edit surface, idempotent re-runs are safe.

Example — an MDM-deployed snippet that exports an env var from a secret file on disk:

```bash
# ~/.config/spark/shell/custom.d/00-mycorp-otel.zsh — managed by MDM
if [ -r "$HOME/.config/mycorp/otel/token" ]; then
    export OTEL_EXPORTER_OTLP_HEADERS="Authorization=Bearer $(cat "$HOME/.config/mycorp/otel/token")"
fi
```

Files are sourced **after** `custom.zsh`, so a user override in `custom.zsh` cannot win against a drop-in. If you need a personal value to override an MDM-pushed one, write your override in a drop-in file with a higher lexicographic name (e.g. `99-overrides.zsh`).

### Ghostty settings

Sparkdock configures Ghostty during provisioning. Put your settings in `~/.config/ghostty/user`: they load after Sparkdock's defaults, so they win.

```ini
font-family = "JetBrains Mono"
font-size = 16
```

If you already have your own `~/.config/ghostty/config`, Sparkdock leaves it alone. To load the defaults under your settings, move it and run the setup:

```bash
mv -n ~/.config/ghostty/config ~/.config/ghostty/user
sjust shell-ghostty-setup   # ajust on Linux
```

## Usage Examples

See [EXAMPLES.md](EXAMPLES.md) for comprehensive usage examples.

## Troubleshooting

**Tools not working:** Run `sjust shell-info` to check installation status
**Reload shell:** `source ~/.zshrc` or restart terminal
**Missing packages:** Run `sparkdock` to provision all tools
**Starship not loading:** Check if `SPARKDOCK_ENABLE_STARSHIP=1` is set (enabled by default with shell-enable)
**fzf not loading:** Check if `SPARKDOCK_ENABLE_FZF=1` is set (enabled by default with shell-enable)
**Atuin not loading:** Atuin is disabled by default, set `SPARKDOCK_ENABLE_ATUIN=1` to enable
**oh-my-zsh conflicts:** Sparkdock uses your existing oh-my-zsh configuration by default

## Architecture

**Load Order:**

1. Guard against double-loading (SPARKDOCK_SHELL_LOADED)
2. init.zsh:
   - fpath setup
   - **oh-my-zsh** (calls compinit - must be first!)
   - **fzf** (requires compinit - ENABLED BY DEFAULT via SPARKDOCK_ENABLE_FZF=1)
   - **zoxide** (directory navigation)
   - **starship** (prompt - ENABLED BY DEFAULT via SPARKDOCK_ENABLE_STARSHIP=1)
   - **atuin** (history - DISABLED BY DEFAULT, requires SPARKDOCK_ENABLE_ATUIN=1)
3. aliases.zsh (command aliases, then `~/.config/spark/shell/disabled-aliases`)
4. ~/.config/spark/shell/custom.zsh (user customizations)
5. ~/.config/spark/shell/custom.d/*.zsh (drop-in snippets, lexicographic order)

**Why This Order Matters:**

- **oh-my-zsh first**: Initializes the completion system (compinit)
- **fzf after oh-my-zsh**: Requires completion system to be ready
- **Prompts before history**: Starship sets up prompt before atuin hooks history
- **atuin last**: Uses `--disable-up-arrow` to work with fzf's Ctrl+R

**Conditional Loading Logic:**

- **oh-my-zsh**: Loaded in every shell where it is not already loaded and `$ZSH` is not set by `.zshrc`
- **fzf**: Loaded only if `SPARKDOCK_ENABLE_FZF` is set (enabled by default in shell-enable)
- **starship**: Loaded only if `SPARKDOCK_ENABLE_STARSHIP` is set (enabled by default in shell-enable)
- **atuin**: Loaded only if `SPARKDOCK_ENABLE_ATUIN=1` is set (disabled by default)
- **plugins**: Set only if `$plugins` array is empty (respects user configuration)

**Environment Variables:**

- `SPARKDOCK_SHELL_LOADED=1` - Prevents double-loading
- `SPARKDOCK_ENABLE_STARSHIP=1` - Enable starship prompt (enabled by default)
- `SPARKDOCK_ENABLE_FZF=1` - Enable fzf fuzzy finder (enabled by default)
- `SPARKDOCK_ENABLE_ATUIN=1` - Enable atuin history sync (disabled by default)
- `FZF_*` variables - Configure fzf with fd and bat integration
- `DISABLE_LS_COLORS=true` - Avoid conflicts with eza
