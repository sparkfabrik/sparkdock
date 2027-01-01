# shellcheck shell=bash
# Source shared logging library (provides colors, log_*, gum integration)
# shellcheck source=logging.sh
source "$(dirname "${BASH_SOURCE[0]:-$0}")/logging.sh"

# Only set zsh options if we're running in zsh
if [[ -n "${ZSH_VERSION:-}" ]]; then
    setopt PROMPT_SUBST
fi

# Backward-compatible aliases (delegate to shared logging functions)
print_info() { log_info "$1"; }
print_success() { log_success "$1"; }
print_warning() { log_warn "$1"; }
print_error() { log_error "$1"; }
print_section() { log_section "$1"; }

# Deprecate old print function but keep for compatibility
print() { log_info "$1"; }

# --- Higher-level output helpers ---

# Run a command with a gum spinner (falls back to plain log + execution)
run_with_spinner() {
    local title="$1"
    shift
    if [[ "${HAS_GUM}" != true ]]; then
        log_info "${title}"
        "$@"
        return
    fi
    local status=0 saved_tty saved_traps
    # Local port of gum#1130, drop it once that ships. ICANON goes off with echo
    # or ghostty reads canonical-without-echo as a password prompt.
    # The group silences the error bash prints when /dev/tty cannot be opened
    # (no controlling terminal), which a trailing 2>/dev/null does not cover.
    saved_tty="$({ stty -g </dev/tty; } 2>/dev/null || :)"
    if [[ -n "${saved_tty}" ]]; then
        saved_traps="$(trap -p INT TERM)"
        # A signal restores the tty and the caller's own handlers, then re-raises,
        # so the spinner is transparent to whatever the caller does with signals.
        # shellcheck disable=SC2064  # expand saved_tty now, not on signal
        trap "stty ${saved_tty} </dev/tty 2>/dev/null || :; trap - INT TERM; eval \"\${saved_traps}\"; kill -INT \${BASHPID}" INT
        # shellcheck disable=SC2064  # expand saved_tty now, not on signal
        trap "stty ${saved_tty} </dev/tty 2>/dev/null || :; trap - INT TERM; eval \"\${saved_traps}\"; kill -TERM \${BASHPID}" TERM
        stty -icanon -echo </dev/tty 2>/dev/null || :
    fi
    gum spin --spinner dot --title "${title}" -- "$@" || status=$?
    drain_tty_input
    if [[ -n "${saved_tty}" ]]; then
        stty "${saved_tty}" </dev/tty 2>/dev/null || :
        trap - INT TERM
        eval "${saved_traps}"
    fi
    return "${status}"
}

# gum 2.x queries the terminal from a spinner that never reads the replies, so
# the unread bytes reach the next reader, prompt included. See #620 and #623.
drain_tty_input() {
    local tty_fd
    # A bare `exec {fd}</dev/tty 2>/dev/null` would also send the shell's stderr
    # to /dev/null for good. The group keeps that redirection temporary.
    { exec {tty_fd}</dev/tty; } 2>/dev/null || return 0
    IFS= read -rs -t 0.1 -N 256 -u "${tty_fd}" _ || :
    exec {tty_fd}<&-
}

# Colorize a text label via gum (falls back to plain text)
colorize() {
    local color="$1" text="$2"
    if [[ "${HAS_GUM}" = true ]]; then
        gum style --foreground "${color}" "${text}"
    else
        echo "${text}"
    fi
}

# Bold a text label via gum (falls back to plain text)
bold() {
    local text="$1"
    if [[ "${HAS_GUM}" = true ]]; then
        gum style --bold "${text}"
    else
        echo "${text}"
    fi
}

# Print a bold colored section label.
print_label() {
    local title="$1"
    if [[ "${HAS_GUM}" = true ]]; then
        gum style --bold --foreground 99 "${title}"
    else
        printf "${BOLD}%s${NC}\n" "${title}"
    fi
}

# Print dimmed text (adapts to terminal color scheme).
print_faint() {
    local text="$1"
    if [[ "${HAS_GUM}" = true ]]; then
        gum style --faint "${text}"
    else
        printf "\033[2m%s\033[0m\n" "${text}"
    fi
}

# Display a styled summary box (single content argument)
print_summary_box() {
    local content="$1"
    if [[ "${HAS_GUM}" = true ]]; then
        echo ""
        echo "${content}" | gum style \
            --border normal \
            --border-foreground 99 \
            --padding "1 2" \
            --margin "0 1" \
            --bold
    else
        echo ""
        local first_line
        first_line="$(echo "${content}" | head -1)"
        printf "${BOLD}=== %s ===${NC}\n" "${first_line}"
        echo "${content}" | tail -n +2
    fi
}

# --- Utility functions ---

# Compute SHA256 of a file (portable across macOS/Linux)
# Returns: hash on stdout, exit 1 on failure
compute_sha256() {
    local file_path="$1"
    if command -v shasum &>/dev/null; then
        shasum -a 256 "${file_path}" | cut -d' ' -f1
    elif command -v sha256sum &>/dev/null; then
        sha256sum "${file_path}" | cut -d' ' -f1
    else
        log_error "No SHA256 tool found (need shasum or sha256sum)"
        return 1
    fi
}

get_harness_runner() {
    if [[ "$(uname -s)" == "Linux" ]] && command -v ajust &>/dev/null; then
        printf '%s\n' "ajust"
    else
        printf '%s\n' "sjust"
    fi
}

# List all keys from a manifest section (one per line).
# Requires MANIFEST_PATH to be set by the caller.
# Usage: manifest_list_keys <section>
manifest_list_keys() {
    local section="$1"
    if [[ ! -f "${MANIFEST_PATH}" ]]; then
        return
    fi
    python3 -c "
import json, sys
try:
    with open(sys.argv[1]) as f:
        data = json.load(f)
    for name in sorted(data.get(sys.argv[2], {}).keys()):
        print(name)
except Exception:
    pass
" "${MANIFEST_PATH}" "${section}" 2>/dev/null || true
}

checkMacosVersion() {
    if ! [[ $( sw_vers -productVersion ) =~ ^(26|27)\.[0-9]+ ]] ; then
        print_error "Sorry, this script is supposed to be executed on macOS Tahoe (26.x) or macOS 27.x. Please use a supported version."
        return 1
    fi
    return 0
}

# Lists the framework Info.plist files that record which Xcode built them.
clt_framework_plists() {
    local dev_dir="$1" dir
    for dir in "${dev_dir}/usr/lib/swift/pm" "${dev_dir}/usr/lib/swift/host"; do
        [[ -d "${dir}" ]] || continue
        find "${dir}" -name Info.plist -path '*.framework/*' -type f 2>/dev/null
    done
}

# Prints a framework's DTXcode, a four-digit string where 2700 means Xcode 27.0.
clt_plist_dtxcode() {
    local plist="$1" plutil_bin="${SPARKDOCK_PLUTIL_BIN:-plutil}" value=""
    if value="$("${plutil_bin}" -extract DTXcode raw -o - "${plist}" 2>/dev/null)" && [[ -n "${value}" ]]; then
        printf '%s\n' "${value}"
        return 0
    fi
    # Older systems whose plutil has no -extract.
    defaults read "${plist%.plist}" DTXcode 2>/dev/null
}

# Names a Software Update run that installed more than one Command Line Tools
# package, which is how a directory ends up with mixed builds. Advisory only.
clt_history_note() {
    local history_file duplicate waited=0 pid
    history_file="$(mktemp)"
    softwareupdate --history >"${history_file}" 2>/dev/null &
    pid=$!
    # macOS has no timeout(1); poll the background job instead.
    while kill -0 "${pid}" 2>/dev/null && [[ "${waited}" -lt 2 ]]; do
        sleep 1
        waited=$((waited + 1))
    done
    kill "${pid}" 2>/dev/null || true
    wait "${pid}" 2>/dev/null || true

    duplicate="$(grep 'Command Line Tools' "${history_file}" 2>/dev/null \
        | awk '{ print $(NF-1) " " $NF }' \
        | sort | uniq -c \
        | awk '$1 > 1 { print $2 " " $3 }' \
        | head -n 1)"
    rm -f "${history_file}"

    if [[ -n "${duplicate}" ]]; then
        printf ', several packages installed at %s' "${duplicate}"
    fi
}

# Reports whether the Command Line Tools are internally consistent: 0 healthy,
# 1 broken with a one-line diagnosis on stdout. The SPARKDOCK_* vars below inject a stub toolchain.
check_clt_health() {
    local repair="Run 'sjust sparkdock-menubar-reinstall' to repair."
    local swift_bin="${SPARKDOCK_SWIFT_BIN:-swift}"
    local swiftc_bin="${SPARKDOCK_SWIFTC_BIN:-swiftc}"
    local clt_prefix="${SPARKDOCK_CLT_PREFIX:-/Library/Developer/CommandLineTools}"
    local dev_dir="${SPARKDOCK_DEVELOPER_DIR:-}"
    local out=""

    if [[ -z "${dev_dir}" ]]; then
        if ! dev_dir="$(xcode-select -p 2>&1)"; then
            echo "Command Line Tools are not selected: $(printf '%s\n' "${dev_dir}" | head -n 1). ${repair}"
            return 1
        fi
    fi

    # The tools must run at all: a mixed install aborts here with a dyld error.
    if ! out="$("${swift_bin}" package --version 2>&1)"; then
        echo "Command Line Tools do not run: $(printf '%s\n' "${out}" | head -n 1). ${repair}"
        return 1
    fi
    if ! out="$("${swiftc_bin}" --version 2>&1)"; then
        echo "Command Line Tools do not run: $(printf '%s\n' "${out}" | head -n 1). ${repair}"
        return 1
    fi

    # A full Xcode owns its own consistent toolchain, so only check the CLT dir.
    case "${dev_dir}" in
        "${clt_prefix}"*) ;;
        *) return 0 ;;
    esac

    # The package receipt and the frameworks must come from the same Xcode: a
    # layered install leaves 26.x tools next to 27.x frameworks.
    local pkgutil_bin="${SPARKDOCK_PKGUTIL_BIN:-pkgutil}"
    local receipt_version="" majors="" frameworks="" plist dtxcode major minor
    receipt_version="$("${pkgutil_bin}" --pkg-info=com.apple.pkg.CLTools_Executables 2>/dev/null \
        | awk '/^version:/ { print $2; exit }')"
    if [[ -n "${receipt_version}" ]]; then
        majors="${receipt_version%%.*}"
    fi

    while IFS= read -r plist; do
        [[ -n "${plist}" ]] || continue
        dtxcode="$(clt_plist_dtxcode "${plist}")"
        # DTXcode is four digits: 2700 is Xcode 27.0, 2660 is Xcode 26.6.
        case "${dtxcode}" in
            [0-9][0-9][0-9][0-9]) ;;
            *) continue ;;
        esac
        major="${dtxcode%??}"
        minor="${dtxcode#"${major}"}"
        majors="${majors}
${major}"
        frameworks="${frameworks}
${major}.${minor%?}"
    done < <(clt_framework_plists "${dev_dir}")

    local unique_majors
    unique_majors="$(printf '%s\n' "${majors}" | grep -v '^[[:space:]]*$' | sort -u)"
    if [[ "$(printf '%s\n' "${unique_majors}" | grep -c .)" -le 1 ]]; then
        return 0
    fi

    local detail="" unique_frameworks
    if [[ -n "${receipt_version}" ]]; then
        detail="receipt $(printf '%s' "${receipt_version}" | cut -d. -f1-2)"
    fi
    unique_frameworks="$(printf '%s\n' "${frameworks}" | grep -v '^[[:space:]]*$' | sort -u | tr '\n' ' ' | sed 's/ *$//')"
    if [[ -n "${unique_frameworks}" ]]; then
        if [[ -n "${detail}" ]]; then
            detail="${detail}, "
        fi
        detail="${detail}frameworks Xcode ${unique_frameworks}"
    fi
    echo "Command Line Tools mix packages (${detail})$(clt_history_note). ${repair}"
    return 1
}

# Note: The old install_update_service function has been removed
# Update checking is now handled by the Sparkdock Manager menu bar app

get_last_update() {
    if [ -f /opt/sparkdock/.last_update ]; then
        cat /opt/sparkdock/.last_update
    else
        echo "Never updated"
    fi
}

# Records a completed provisioning run: the commit it provisioned, which the
# sparkdock update check compares with HEAD, and the time shown as "Last update".
record_successful_provisioning() {
    local root="$1"
    date "+%Y-%m-%d %H:%M:%S" > "${root}/.last_update"
    record_provisioned_commit "${root}" "${root}/.last_provisioned"
}

# Writes a checkout's HEAD to a record file. A copy without git history, as CI
# installs, has no commit to record, so nothing is written.
record_provisioned_commit() {
    local checkout="$1" record_file="$2" head
    if head="$(git -C "${checkout}" rev-parse HEAD 2>/dev/null)"; then
        echo "${head}" > "${record_file}"
    fi
}

get_version_info() {
    # check if /opt/sparkdock exists, if not, it is a first run, just return
    if [ ! -d /opt/sparkdock ]; then
        echo "First run, no version information available."
        return
    fi
    cd /opt/sparkdock
    local current_branch=$(git rev-parse --abbrev-ref HEAD)
    local current_version=$(git rev-parse --short HEAD)
    local last_commit_date=$(git log -1 --format=%cd --date=format:'%Y-%m-%d %H:%M:%S')
    echo "Version: ${current_version} (${current_branch})"
    echo "Last commit: ${last_commit_date}"
    echo "Last update: $(get_last_update)"
}

print_banner() {
    # Display logo only in iTerm2 or Ghostty with pixel-perfect rendering
    BANNER_PRINTED=0
    if command -v chafa &> /dev/null; then
        local image_path
        image_path="/opt/sparkdock/static/sf_logo.png"

        if [[ -f "${image_path}" ]]; then
            if  [[ "${TERM_PROGRAM}" == "iTerm.app" ]] \
                || [[ "${TERM_PROGRAM}" == "ghostty" ]] \
                || [[ "${TERM}" == "xterm-kitty" ]] \
                || [[ -n "${KITTY_WINDOW_ID}" ]]; then
                chafa --format=kitty "${image_path}" 2>/dev/null
                BANNER_PRINTED=1
            fi
        fi
    fi
    if [[ "${BANNER_PRINTED}" -eq 0 ]]; then
cat <<"EOF"


  ___                _      _         _
 / __|_ __  __ _ _ _| |____| |___  __| |__
 \__ \ '_ \/ _` | '_| / / _` / _ \/ _| / /
 |___/ .__/\__,_|_| |_\_\__,_\___/\__|_\_\
     |_|

EOF
    fi

    print_section "System Information"
    get_version_info
    echo ""
}

# Check for Xcode command line tools issues using brew doctor
check_xcode_issues() {
    # Skip check in CI environments
    if [[ -n "${CI:-}" || -n "${GITHUB_ACTIONS:-}" || -n "${NON_INTERACTIVE:-}" ]]; then
        return 0
    fi

    # Check if brew is available
    if ! command -v brew &> /dev/null; then
        print_warning "Homebrew not found. Skipping Xcode command line tools check."
        return 0
    fi

    # Run brew doctor and capture output
    local brew_doctor_output
    brew_doctor_output=$(brew doctor 2>&1 || true)

    # Check for the specific Swift compilation issue mentioned in the GitHub issue
    if echo "${brew_doctor_output}" | grep -q "No Cask quarantine support available.*Swift compilation failed"; then
        print_error "Xcode command line tools issue detected!"
        echo ""
        print_warning "brew doctor reports: No Cask quarantine support available: Swift compilation failed."
        print_warning "This is usually due to a broken or incompatible Command Line Tools installation."
        echo ""
        print_info "To resolve this issue, please run:"
        echo "  sjust sparkdock-menubar-reinstall"
        echo ""
        print_info "Alternatively, manually download them from:"
        echo "  https://developer.apple.com/download/all/"
        echo ""

        # Ask user if they want to continue
        echo -n "Do you want to continue with the provisioning anyway? (y/N): "
        read -r response
        if [[ ! "${response}" =~ ^[Yy]$ ]]; then
            print_info "Exiting. Please resolve the Xcode issues first."
            exit 1
        fi
        echo ""
        return 1
    fi

    # Homebrew reports any release older than Xcode's current one as outdated, which
    # is a routine update rather than a broken toolchain.
    local clt_lines residual_lines
    clt_lines="$(printf '%s\n' "${brew_doctor_output}" | grep -i "command line tools\|xcode-select" || true)"
    if [[ -n "${clt_lines}" ]] && printf '%s\n' "${brew_doctor_output}" | grep -qi "newer Command Line Tools release is available"; then
        residual_lines="$(printf '%s\n' "${clt_lines}" | grep -viE "newer Command Line Tools release is available|Update them from Software Update|You should download the Command Line Tools|softwareupdate --all|rm -rf /Library/Developer/CommandLineTools|xcode-select --install" || true)"
        if [[ -z "${residual_lines}" ]]; then
            print_info "Homebrew reports a newer Command Line Tools release; update from Software Update or run 'sjust sparkdock-menubar-reinstall'"
            return 0
        fi
    fi

    # Check for other Command Line Tools related issues in brew doctor output
    if [[ -n "${clt_lines}" ]]; then
        print_warning "Potential Xcode command line tools issue detected in brew doctor output:"
        printf '%s\n' "${clt_lines}" | sed 's/^/  /'
        echo ""
        print_info "You may want to check your Xcode command line tools installation."
        print_info "If you encounter issues during provisioning, run: sjust sparkdock-menubar-reinstall"
        echo ""
        return 1
    fi

    print_success "No Xcode command line tools issues detected."
    return 0
}

# Ensure Python3 is installed and available at the expected location
ensure_python3() {
    if [[ ! -f /opt/homebrew/bin/python3 ]]; then
        print_info "Python3 symlink not found at /opt/homebrew/bin/python3"

        # Check if python@3 is installed but not linked
        if brew list python@3 &> /dev/null; then
            print_info "Python is installed but not linked, fixing symlinks..."
            brew unlink python@3 &> /dev/null || true
            brew link python@3 &> /dev/null || true
        else
            print_info "Installing Python3..."
            brew install python3
        fi

        # Verify python3 symlink is now available
        if [[ ! -f /opt/homebrew/bin/python3 ]]; then
            print_error "Failed to create python3 symlink. Please run: brew link python@3"
            exit 1
        fi
        print_info "Python3 is now available at /opt/homebrew/bin/python3"
    fi
}

# Check if we're running in a CI environment
is_ci_environment() {
    # An interactive terminal always means an interactive run: a stray
    # CI-style variable in a developer's shell must not silently disable
    # the become password prompt (casks that run sudo internally would
    # then fail late with "a terminal is required to read the password").
    if [[ -t 0 ]]; then
        return 1
    fi
    [[ -n "${CI:-}" ]] || \
    [[ -n "${GITHUB_ACTIONS:-}" ]] || \
    [[ -n "${RUNNER_OS:-}" ]] || \
    [[ -n "${CIRRUS_CI:-}" ]] || \
    [[ "${HOME}" == "/var/root" ]]
}

# Run ansible-playbook with the compact terminal output. CI and
# SPARKDOCK_VERBOSE=1 get the standard verbose output, and a stdout callback
# that the caller selected, as the TUI does, stays in place.
run_ansible_playbook() {
    if [[ -n "${ANSIBLE_STDOUT_CALLBACK:-}" ]]; then
        ansible-playbook "$@"
    elif [[ "${SPARKDOCK_VERBOSE:-0}" == "1" ]] || is_ci_environment; then
        ansible-playbook -v "$@"
    else
        local root plugins
        root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]:-$0}")/../.." && pwd)"
        # The variable replaces Ansible's default search path, so keep it.
        plugins="${ANSIBLE_CALLBACK_PLUGINS:-${HOME}/.ansible/plugins/callback:/usr/share/ansible/plugins/callback}"
        ANSIBLE_STDOUT_CALLBACK=sparkdock_terminal \
            ANSIBLE_CALLBACK_PLUGINS="${root}/ansible/callback_plugins:${plugins}" \
            ansible-playbook "$@"
    fi
}

# Keep old function name for backward compatibility
sparkdockfetch() {
    print_banner
}
