#!/usr/bin/env zsh
# Sparkdock Oh-My-Zsh Configuration
# This file configures oh-my-zsh with Sparkdock defaults
# Only sourced if oh-my-zsh is not already initialized by user's .zshrc

# Configure oh-my-zsh paths
# Not exported: child shells load oh-my-zsh themselves.
ZSH="$HOME/.oh-my-zsh"
ZSH_CUSTOM="$ZSH/custom"

# Disable LS colors to avoid conflict with eza
export DISABLE_LS_COLORS="true"

# Configure zsh-autosuggestions
export ZSH_AUTOSUGGEST_BUFFER_MAX_SIZE="20"
export ZSH_AUTOSUGGEST_USE_ASYNC=1

# Configure completion styles
zstyle ':completion:*:*:make:*' tag-order 'targets'

# Reuse the session ssh-agent (launchd on macOS, a desktop keyring on Linux),
# which GUI apps such as Docker Desktop also use, instead of starting a second
# agent. A value set in ~/.zshrc before sourcing Sparkdock is kept. Not over
# SSH, where the agent is forwarded from another machine, and not with
# `lifetime`, which the plugin applies only to an agent it starts itself.
if ! zstyle -m :omz:plugins:ssh-agent honor-existing '*' \
  && ! zstyle -m :omz:plugins:ssh-agent lifetime '*' \
  && [[ -z "${SSH_CONNECTION:-}" ]]; then
  zstyle :omz:plugins:ssh-agent honor-existing yes
fi

# Over SSH, keep the agent forwarded with `ssh -A` instead of starting an
# empty one. Without forwarding the plugin starts its own agent, as before.
if ! zstyle -m :omz:plugins:ssh-agent agent-forwarding '*' \
  && [[ -n "${SSH_CONNECTION:-}" ]]; then
  zstyle :omz:plugins:ssh-agent agent-forwarding yes
fi

# Only set plugins if they haven't been configured by the user already
# This respects user's existing plugin configuration
if [[ -z "$plugins" ]]; then
  plugins=(zsh-syntax-highlighting zsh-autosuggestions ssh-agent)
fi

# Source oh-my-zsh
if [[ -f "$ZSH/oh-my-zsh.sh" ]]; then
  source "$ZSH/oh-my-zsh.sh"
fi

