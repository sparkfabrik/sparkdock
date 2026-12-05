#!/usr/bin/env zsh
# Sparkdock Shell Initialization
# This file initializes modern shell tools and their integrations

# Helper function to check if a command exists
command_exists() {
  command -v "$1" &> /dev/null
}

# Homebrew prefix on macOS
HOMEBREW_PREFIX="/opt/homebrew"

# Leave self-updating casks (auto_updates true) to update themselves. A recent
# brew change (https://github.com/Homebrew/brew/pull/21882) made `brew upgrade`
# upgrade auto_updates casks even without --greedy, which fights apps that
# manage their own updates (Chrome, Slack, Docker Desktop, …). This restores the
# prior behaviour for all brew usage. Opt back in per-run with
# `brew upgrade --greedy`.
export HOMEBREW_NO_UPGRADE_AUTO_UPDATES_CASKS=1

# Default values for optional features (can be overridden before sourcing sparkdock.zshrc)
: "${SPARKDOCK_ENABLE_STARSHIP:=1}"  # Enabled by default
: "${SPARKDOCK_ENABLE_FZF:=1}"       # Enabled by default
: "${SPARKDOCK_ENABLE_ATUIN:=0}"     # Disabled by default

# Ensure ~/.local/bin exists and is on PATH (user-local binaries, XDG convention).
[[ -d ~/.local/bin ]] || mkdir -p ~/.local/bin
if (( ! ${path[(Ie)${HOME}/.local/bin]} )); then
  path=("${HOME}/.local/bin" ${path})
  export PATH
fi

# Google Cloud SDK PATH integration (Linux: tarball install to /opt).
if [[ -d /opt/google-cloud-sdk/bin ]] && (( ! ${path[(Ie)/opt/google-cloud-sdk/bin]} )); then
  path=("/opt/google-cloud-sdk/bin" ${path})
  export PATH
fi

# Add local zsh functions directory to fpath (skip if already present).
if [[ -d ~/.local/share/zsh/site-functions ]] && (( ! ${fpath[(Ie)${HOME}/.local/share/zsh/site-functions]} )); then
  fpath+=~/.local/share/zsh/site-functions
fi

# Load oh-my-zsh configuration FIRST (it calls compinit)
# Only load if:
# 1. oh-my-zsh is installed
# 2. oh-my-zsh has NOT been loaded already by user's .zshrc
# This allows users to keep their existing oh-my-zsh configuration
if [[ -d "$HOME/.oh-my-zsh" ]] && [[ -z "$ZSH" ]] && [[ -f "${SPARKDOCK_SHELL_DIR}/omz-init.zsh" ]]; then
  source "${SPARKDOCK_SHELL_DIR}/omz-init.zsh"
fi

# Initialize fzf (enabled by default, opt-out with SPARKDOCK_ENABLE_FZF=0).
if [[ "$SPARKDOCK_ENABLE_FZF" == "1" ]] && command_exists fzf; then

  # Source fzf key bindings
  if [[ -f "${HOMEBREW_PREFIX}/opt/fzf/shell/key-bindings.zsh" ]]; then
    source "${HOMEBREW_PREFIX}/opt/fzf/shell/key-bindings.zsh"
  fi

  # Source fzf completion
  if [[ -f "${HOMEBREW_PREFIX}/opt/fzf/shell/completion.zsh" ]]; then
    source "${HOMEBREW_PREFIX}/opt/fzf/shell/completion.zsh"
  fi

  # Configure fzf to use fd for file and directory search
  if command_exists fd; then
    export FZF_DEFAULT_COMMAND='fd --type f --hidden --follow --exclude .git'
    export FZF_CTRL_T_COMMAND="$FZF_DEFAULT_COMMAND"
    export FZF_ALT_C_COMMAND='fd --type d --hidden --follow --exclude .git'
  fi

  # Configure fzf preview with bat
  if command_exists bat; then
    export FZF_CTRL_T_OPTS="--preview 'bat --color=always --style=numbers --line-range=:500 {}'"
  fi
fi

# Initialize zoxide (smarter cd command)
if command_exists zoxide; then
  eval "$(zoxide init zsh)"
fi

# Starship prompt (enabled by default, opt-out with SPARKDOCK_ENABLE_STARSHIP=0)
if [[ "$SPARKDOCK_ENABLE_STARSHIP" == "1" ]] && command_exists starship; then
  eval "$(starship init zsh)"
fi

# Atuin: no hourly release check against api.atuin.sh, so Atuin talks only to
# its sync server. Export ATUIN_UPDATE_CHECK=true before sourcing to keep it.
if command_exists atuin; then
  export ATUIN_UPDATE_CHECK="${ATUIN_UPDATE_CHECK:-false}"
fi

# Atuin history sync (disabled by default, opt-in with SPARKDOCK_ENABLE_ATUIN=1)
if [[ "$SPARKDOCK_ENABLE_ATUIN" == "1" ]] && command_exists atuin; then
  eval "$(atuin init zsh --disable-up-arrow)"
fi