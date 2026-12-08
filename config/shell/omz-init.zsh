#!/usr/bin/env zsh
# Sparkdock Oh-My-Zsh Configuration
# This file configures oh-my-zsh with Sparkdock defaults
# Only sourced if oh-my-zsh is not already initialized by user's .zshrc

# Configure oh-my-zsh paths
export ZSH="$HOME/.oh-my-zsh"
export ZSH_CUSTOM="$ZSH/custom"

# Disable LS colors to avoid conflict with eza
export DISABLE_LS_COLORS="true"

# Configure zsh-autosuggestions
export ZSH_AUTOSUGGEST_BUFFER_MAX_SIZE="20"
export ZSH_AUTOSUGGEST_USE_ASYNC=1

# Configure completion styles
zstyle ':completion:*:*:make:*' tag-order 'targets'

# Reuse the session ssh-agent (launchd on macOS, a desktop keyring on Linux),
# which GUI apps such as Docker Desktop also use, instead of starting a second
# agent. A value set in ~/.zshrc before sourcing Sparkdock is kept.
if ! zstyle -m :omz:plugins:ssh-agent honor-existing '*'; then
  zstyle :omz:plugins:ssh-agent honor-existing yes
fi

# The plugin applies `lifetime` only to an agent it starts itself, so pass it to
# ssh-add too: keys it adds to a reused agent then expire as well.
_sparkdock_lifetime=""
_sparkdock_ssh_add_args=()
zstyle -s :omz:plugins:ssh-agent lifetime _sparkdock_lifetime
zstyle -a :omz:plugins:ssh-agent ssh-add-args _sparkdock_ssh_add_args
if [[ -n "$_sparkdock_lifetime" ]] && (( ! ${_sparkdock_ssh_add_args[(Ie)-t]} )); then
  zstyle :omz:plugins:ssh-agent ssh-add-args "${_sparkdock_ssh_add_args[@]}" -t "$_sparkdock_lifetime"
fi
unset _sparkdock_lifetime _sparkdock_ssh_add_args

# Only set plugins if they haven't been configured by the user already
# This respects user's existing plugin configuration
if [[ -z "$plugins" ]]; then
  plugins=(zsh-syntax-highlighting zsh-autosuggestions ssh-agent)
fi

# Source oh-my-zsh
if [[ -f "$ZSH/oh-my-zsh.sh" ]]; then
  source "$ZSH/oh-my-zsh.sh"
fi

