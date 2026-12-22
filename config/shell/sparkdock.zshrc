#!/usr/bin/env zsh
# Sparkdock ZSH Configuration
# Add this line to your ~/.zshrc to enable Sparkdock shell enhancements:
#   source /opt/sparkdock/config/shell/sparkdock.zshrc

# Determine the directory where this script is located (works when sourced)
if [[ -n "${(%):-%N}" && "${(%):-%N}" != "zsh" ]]; then
  SPARKDOCK_SHELL_SOURCE="${(%):-%N}"
else
  SPARKDOCK_SHELL_SOURCE="${0}"
fi
SPARKDOCK_SHELL_DIR="${SPARKDOCK_SHELL_SOURCE:A:h}"

# A shell that is not a login shell, such as a Herdr or tmux pane started over SSH on
# Linux, can start without LANG and run in the C locale, which breaks UTF-8 prompts and
# completion. Default to a UTF-8 locale that exists on each system.
if [[ -z "${LANG:-}" ]]; then
  if [[ "${OSTYPE}" == darwin* ]]; then
    export LANG=en_US.UTF-8
  else
    export LANG=C.UTF-8
  fi
fi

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

# Source user customizations, then the drop-in snippets deployed by MDM, package
# installers, or other tools. Each owner manages its own drop-in file so there is
# no shared edit surface; this is the standard Unix .d/ convention (cron.d,
# profile.d, tmpfiles.d, ...). Later files win: drop-ins override custom.zsh, and
# within a folder the order is lexicographic.
# shell.zsh and shell.d are the previous locations. They still load, each just
# before its replacement. A file reachable from both, through a symlink, loads once.
# The (N) glob qualifier drops paths that do not exist.
_sparkdock_sourced=":"
for _sparkdock_snippet in \
  "${HOME}/.config/spark/shell.zsh"(N) \
  "${HOME}/.config/spark/shell/custom.zsh"(N) \
  "${HOME}/.config/spark/shell.d"/*.zsh(N) \
  "${HOME}/.config/spark/shell/custom.d"/*.zsh(N); do
  [[ "${_sparkdock_sourced}" == *":${_sparkdock_snippet:A}:"* ]] && continue
  _sparkdock_sourced+="${_sparkdock_snippet:A}:"
  source "${_sparkdock_snippet}"
done
unset _sparkdock_snippet _sparkdock_sourced
