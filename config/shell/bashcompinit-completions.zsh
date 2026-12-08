#!/usr/bin/env zsh
# Sparkdock Shell — bashcompinit-based completions
#
# Tools like gcloud and aws use bash-style `complete -F` via bashcompinit
# rather than native zsh completions. These must be sourced explicitly —
# autoload won't work. This file is sourced AFTER the site-functions
# autoload loop in sparkdock.zshrc to avoid compinit wipes.

# Google Cloud SDK
if command_exists gcloud; then
  local _gcloud_comp
  for _gcloud_comp in \
    /opt/google-cloud-sdk/completion.zsh.inc \
    /opt/google-cloud-cli/completion.zsh.inc \
    /opt/homebrew/share/google-cloud-sdk/completion.zsh.inc; do
    if [[ -f "${_gcloud_comp}" ]]; then
      source "${_gcloud_comp}"
      break
    fi
  done
  unset _gcloud_comp
fi

# The completions below register with bash's `complete`.
if command_exists aws_completer || command_exists spark-http-proxy; then
  autoload -U +X bashcompinit && bashcompinit
fi

# AWS CLI
if command_exists aws && command_exists aws_completer; then
  complete -C "$(command -v aws_completer)" aws
fi

# spark-http-proxy, cached and rebuilt when the command changes. The cache
# drops the script's own compinit call: compinit has already run here.
if command_exists spark-http-proxy; then
  _sparkdock_proxy_comp="${XDG_CACHE_HOME:-$HOME/.cache}/sparkdock/spark-http-proxy-completion.zsh"
  if [[ ! -s "${_sparkdock_proxy_comp}" || "$(command -v spark-http-proxy)" -nt "${_sparkdock_proxy_comp}" ]]; then
    mkdir -p "${_sparkdock_proxy_comp:h}"
    spark-http-proxy completion 2> /dev/null \
      | sed '/^[[:space:]]*autoload -U compinit && compinit[[:space:]]*$/d' >| "${_sparkdock_proxy_comp}.$$.tmp" \
      && mv -f "${_sparkdock_proxy_comp}.$$.tmp" "${_sparkdock_proxy_comp}"
    rm -f "${_sparkdock_proxy_comp}.$$.tmp"
  fi
  if [[ -s "${_sparkdock_proxy_comp}" ]]; then
    source "${_sparkdock_proxy_comp}"
  fi
  unset _sparkdock_proxy_comp
fi
