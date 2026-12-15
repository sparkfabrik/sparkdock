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
: "${SPARKDOCK_ENABLE_EZA:=1}"       # Enabled by default (ls, lsa, lt, lta use eza)
: "${SPARKDOCK_ENABLE_BAT:=1}"       # Enabled by default (cat uses bat)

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

# Linux desktops with gcr (GNOME and others) run an ssh-agent at this socket.
# Use it when no agent is set, before the ssh-agent plugin starts its own.
if [[ "$OSTYPE" == linux* && -z "${SSH_AUTH_SOCK:-}" ]] \
  && [[ -S "${XDG_RUNTIME_DIR:-/run/user/$UID}/gcr/ssh" ]]; then
  export SSH_AUTH_SOCK="${XDG_RUNTIME_DIR:-/run/user/$UID}/gcr/ssh"
fi

# gpg asks for passphrases (signed commits) on this terminal.
if [[ -n "${TTY:-}" ]]; then
  export GPG_TTY="$TTY"
fi

# Default editor, only when none is set.
if [[ -z "${EDITOR:-}" ]]; then
  for _sparkdock_editor in nvim vim nano vi; do
    if command_exists "$_sparkdock_editor"; then
      export EDITOR="$_sparkdock_editor"
      break
    fi
  done
  unset _sparkdock_editor
fi

# fs-cli shell functions and completion, unless the user already loads them or
# uses their names. On by default once ~/.fscli/setup.sh is fs-cli 0.8.60 or
# later (after `fs-cli-update`): older setups reset zsh completions and could
# run docker at startup. SPARKDOCK_ENABLE_FSCLI=0 turns it off, =1 loads any.
if [[ "${SPARKDOCK_ENABLE_FSCLI:-}" != "0" && -f "$HOME/.fscli/setup.sh" ]] \
  && (( ! ${+functions[fs-cli]} && ! ${+functions[fsc]} && ! ${+functions[f]} \
    && ! ${+aliases[fs-cli]} && ! ${+aliases[fsc]} && ! ${+aliases[f]} )); then
  _sparkdock_fscli_setup="$(<"$HOME/.fscli/setup.sh")"
  if [[ "${SPARKDOCK_ENABLE_FSCLI:-}" == "1" \
    || "$_sparkdock_fscli_setup" == *autocomplete/functions/zsh/_fs-cli* ]]; then
    eval "$_sparkdock_fscli_setup"
  fi
  unset _sparkdock_fscli_setup
fi

# Load oh-my-zsh configuration FIRST (it calls compinit)
# Only load if:
# 1. oh-my-zsh is installed
# 2. oh-my-zsh has NOT been loaded already by user's .zshrc
# This allows users to keep their existing oh-my-zsh configuration
# A ZSH exported by a parent shell, as older Sparkdock versions did, does not
# count: oh-my-zsh is per shell, so nested shells (zsh, exec zsh, tmux or Herdr
# panes) load it again.
if [[ -d "$HOME/.oh-my-zsh" && -f "${SPARKDOCK_SHELL_DIR}/omz-init.zsh" ]] \
  && (( ! ${+functions[omz]} )) \
  && [[ -z "${ZSH:-}" || ( "${(t)ZSH}" == *export* && "$ZSH" == "$HOME/.oh-my-zsh" ) ]]; then
  source "${SPARKDOCK_SHELL_DIR}/omz-init.zsh"
fi

# Initialize fzf (enabled by default, opt-out with SPARKDOCK_ENABLE_FZF=0).
if [[ "$SPARKDOCK_ENABLE_FZF" == "1" ]] && command_exists fzf \
  && [[ "$OSTYPE" == darwin* || ( -z "${widgets[atuin-search]:-}" && -z "${widgets[fzf-history-widget]:-}" ) ]]; then

  # Key bindings and completion: `fzf --zsh` (fzf 0.48 and later, any OS),
  # else the files of Homebrew or of the Linux package.
  if _sparkdock_fzf_zsh="$(fzf --zsh 2> /dev/null)" && [[ -n "$_sparkdock_fzf_zsh" ]]; then
    eval "$_sparkdock_fzf_zsh"
  else
    for _sparkdock_fzf_dir in "${HOMEBREW_PREFIX}/opt/fzf/shell" /usr/share/fzf /usr/share/doc/fzf/examples; do
      if [[ -f "${_sparkdock_fzf_dir}/key-bindings.zsh" ]]; then
        source "${_sparkdock_fzf_dir}/key-bindings.zsh"
        [[ -f "${_sparkdock_fzf_dir}/completion.zsh" ]] && source "${_sparkdock_fzf_dir}/completion.zsh"
        break
      fi
    done
    unset _sparkdock_fzf_dir
  fi
  unset _sparkdock_fzf_zsh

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