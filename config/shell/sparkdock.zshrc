#!/usr/bin/env zsh
# Sparkdock ZSH Configuration
# Add this line to your ~/.zshrc to enable Sparkdock shell enhancements:
#   source /opt/sparkdock/config/shell/sparkdock.zshrc

# Load once per shell, also when ~/.zshrc sources it from two paths (on Linux
# /opt/sparkdock links to ~/.local/spark/sparkdock). Not exported, so every new
# shell loads it; `reload-sparkdock` unsets it to load again.
# An exported value comes from a parent process, not from this shell: ignore it.
if [[ -n "${SPARKDOCK_SHELL_LOADED:-}" && "${(t)SPARKDOCK_SHELL_LOADED}" != *export* ]]; then
  return 0
fi
typeset -g SPARKDOCK_SHELL_LOADED=1
typeset +x SPARKDOCK_SHELL_LOADED

# Determine the directory where this script is located (works when sourced)
if [[ -n "${(%):-%N}" && "${(%):-%N}" != "zsh" ]]; then
  SPARKDOCK_SHELL_SOURCE="${(%):-%N}"
else
  SPARKDOCK_SHELL_SOURCE="${0}"
fi
SPARKDOCK_SHELL_DIR="${SPARKDOCK_SHELL_SOURCE:A:h}"

# Source shell tool initializations
if [[ -f "${SPARKDOCK_SHELL_DIR}/init.zsh" ]]; then
  source "${SPARKDOCK_SHELL_DIR}/init.zsh"
fi

# Ensure base completion system exists (only if never initialized).
if ! whence -w compdef >/dev/null 2>&1; then
  autoload -Uz compinit
  compinit
fi

# Source shell aliases
if [[ -f "${SPARKDOCK_SHELL_DIR}/aliases.zsh" ]]; then
  source "${SPARKDOCK_SHELL_DIR}/aliases.zsh"
fi

# Generate any missing completion files (fallback for non-Ansible installs).
# This must run BEFORE the autoload loop so freshly generated files are picked up.
: "${SPARKDOCK_ENABLE_COMPLETIONS:=1}" # Enabled by default
if [[ "$SPARKDOCK_ENABLE_COMPLETIONS" == "1" && -f "${SPARKDOCK_SHELL_DIR}/completions.zsh" ]]; then
  source "${SPARKDOCK_SHELL_DIR}/completions.zsh"
fi

# Register site-functions completions directly via autoload + compdef.
# This avoids re-running compinit (which wipes bashcompinit registrations
# like aws, gcloud) and works regardless of whether the user added
# site-functions to fpath before or after their own compinit call.
# Runs AFTER completions.zsh so freshly generated files are included.
_sparkdock_site_dir="${HOME}/.local/share/zsh/site-functions"
if [[ -d "${_sparkdock_site_dir}" ]]; then
  for _f in "${_sparkdock_site_dir}"/_*(N); do
    autoload -Uz "${_f:t}"
    compdef "${_f:t}" "${${_f:t}#_}" 2>/dev/null
  done
  unset _f
fi
unset _sparkdock_site_dir

# Source bashcompinit-based completions (gcloud, aws, etc.).
# These use bash-style `complete -F` via bashcompinit and must be sourced
# explicitly after the autoload loop to avoid compinit wipes.
if [[ -f "${SPARKDOCK_SHELL_DIR}/bashcompinit-completions.zsh" ]]; then
  source "${SPARKDOCK_SHELL_DIR}/bashcompinit-completions.zsh"
fi

# Optional: Source user customizations
if [[ -f "${HOME}/.config/spark/shell.zsh" ]]; then
  source "${HOME}/.config/spark/shell.zsh"
fi

# Source drop-in snippets deployed by MDM, package installers, or other tools.
# Each owner manages its own file so there is no shared edit surface; this is
# the standard Unix .d/ convention (cron.d, profile.d, tmpfiles.d, ...).
# Files are sourced in lexicographic order, AFTER shell.zsh, so drop-ins
# override conflicting settings from shell.zsh (later source wins).
# The (N) glob qualifier silently no-ops when the directory is empty.
if [[ -d "${HOME}/.config/spark/shell.d" ]]; then
  for _sparkdock_snippet in "${HOME}/.config/spark/shell.d"/*.zsh(N); do
    source "${_sparkdock_snippet}"
  done
  unset _sparkdock_snippet
fi
