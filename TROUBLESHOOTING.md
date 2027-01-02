## Troubleshooting

### General

Please find hints and troubleshooting information on our company playbook: http://playbook.sparkfabrik.com/guides/local-development-environment-configuration

### System Requirements

**Supported macOS Versions:**

- macOS Tahoe (26.x)
- macOS 27.x

**Prerequisites:**

- Administrator privileges required for installation
- Stable internet connection for downloading packages
- At least 5GB free disk space for development tools
- Homebrew will be installed automatically if not present

### Provisioning Output

Provisioning prints one line per task, with its messages, warnings and failures, and ends with a recap of what changed when no task failed. The commands, output and errors of every task in the last run are in `~/.cache/sparkdock/ansible.log`. To print everything in the terminal instead:

```bash
SPARKDOCK_VERBOSE=1 sparkdock
```

### SparkJust (sjust) Commands

Sparkdock includes the `sjust` task runner for common development tasks. If you encounter issues:

**Check available commands:**

```bash
sjust                    # Show welcome message and basic info
sjust --list             # List all available tasks
```

**Common sjust commands:**

```bash
sjust system-device-info      # Display system information
sjust docker-ps              # Show running Docker containers
sjust system-upgrade         # Update Homebrew packages
sjust http-proxy-start       # Start the HTTP proxy system
sjust http-proxy-stop        # Stop the HTTP proxy system
```

**Custom tasks:**
Add your own tasks to `~/.config/sjust/100-custom.just` for project-specific automation.

### Docker Desktop Issues

**Run Docker Desktop diagnostics to collect system information:**

```bash
sjust docker-desktop-diagnose
```

**Run diagnostics and upload to Docker support:**

```bash
sjust docker-desktop-diagnose true
```

**Restart Docker Desktop to resolve common issues:**

```bash
docker desktop restart
```

**Network connectivity problems with containers:** the kernel networking for UDP and host networking options now live in Docker Desktop under Settings, Resources, Network. Toggle them there rather than editing `settings-store.json`.

### Linux

#### Clear the DNS cache or restart systemd-resolved

Open a terminal and run:

```
systemctl restart systemd-resolved
```

To check the status of `systemd-resolved` run: `resolvectl status` from the command line and you
should see something like this:

```
Global
       LLMNR setting: no
MulticastDNS setting: no
  DNSOverTLS setting: no
      DNSSEC setting: no
    DNSSEC supported: no
  Current DNS Server: 172.17.0.1
         DNS Servers: 172.17.0.1
          DNS Domain: ~loc
          DNSSEC NTA: 10.in-addr.arpa
                      16.172.in-addr.arpa
                      168.192.in-addr.arpa
                      17.172.in-addr.arpa
                      18.172.in-addr.arpa
                      19.172.in-addr.arpa
                      20.172.in-addr.arpa
```

### Common Sparkdock Issues

#### Installation Problems

**Permission errors during installation:**

- Ensure you have administrator privileges on your macOS system
- Installation requires `sudo` access for some system modifications

**Network connectivity issues:**

- Check your internet connection
- Verify access to GitHub and Homebrew repositories
- Some corporate networks may block required domains

#### Menu bar compiler requirements

Sparkdock builds the menu bar app with Apple's selected compiler and SDK. `src/menubar-app/.swift-minimum-version` requires Swift 6.1 or newer; builds check this before compilation. No separate Swift.org toolchain or Swiftly setup is required.

```bash
cd /opt/sparkdock/src/menubar-app
swift --version
xcode-select -p
make check-swift-version
make build
```

If the compiler is too old, update Command Line Tools or select a supported Xcode installation. An unreadable or failing `swift --version` stops the build with its diagnosis. The minimum check does not detect every compiler regression or repair mixed CLT installations; keep the health preflight and use the repair instructions below. The native-build-system retry addresses backend failures, not broken executable loading.

#### Menu bar rebuilds and CI checks

Provisioning skips compilation and bundle replacement when the installed app passes `--status` and its verified source fingerprint matches. Missing bundles, failed resource checks, missing stamps, and changed build inputs trigger rebuilding. The sidecar `~/Applications/Sparkdock Manager.app.source-fingerprint` is written after LaunchAgent running verification, without changing the bundle signature. CI writes the stamp after the installed CLI `--status` check succeeds, so subsequent provisioning reuses the verified bundle.

To rebuild unchanged sources, run `SPARKDOCK_FORCE_MENUBAR_BUILD=1 sparkdock`. The CLT repair command `sjust sparkdock-menubar-reinstall` also forces a rebuild.

The menu bar workflow retains Xcode tests and adds CLT-only jobs with Apple's CLT compiler. One uses installed CLT; another installs the newest offered CLT label. Logs include the selected Swift version, developer directory, and SDK version. If Software Update offers no CLT package, the newest-tools job fails with an explicit message; it has not tested a new package. Installed symlink `--status` and signature checks verify the artifact, not a GUI status item or login registration.

#### Inconsistent Command Line Tools

**Symptom:** a Swift build aborts with `dyld[...]: Symbol not found`, or with `error: SessionFailedError(error: Could not initialize build system)`. The menu bar app fails to build.

**Cause:** Software Update installed more than one Command Line Tools package into `/Library/Developer/CommandLineTools`, so binaries from different toolchains sit side by side. `xcode-select --install` can trigger this when several packages are advertised at once.

Sparkdock checks for it before provisioning and skips the menu bar app build (the only Swift build; the TUI is Go and still builds) rather than failing the whole run. Check the state yourself with `sjust device-info`, which reports `Command Line Tools: ok` or `inconsistent`.

**Repair:**

```bash
sjust sparkdock-menubar-reinstall   # installs the newest package, then rebuilds
sparkdock                           # re-run provisioning
```

Set `SPARKDOCK_SKIP_CLT_CHECK=1` to bypass the check.

#### Update Problems

**Failed updates:**

- Sparkdock rolls back only when downloading the update fails. A run that fails later, for example on a wrong password, keeps the new code: the menu bar shows **Retry** on the Sparkdock row until `sparkdock` completes
- An HTTP proxy upgrade that fails during provisioning works the same way: the HTTP proxy row shows **Retry** until `sjust http-proxy-install-update` completes
- Check `/opt/sparkdock` directory exists and has proper permissions
- Ensure git repository in `/opt/sparkdock` is in a clean state

#### HTTP Proxy Issues

**Proxy services not starting:**

```bash
spark-http-proxy status    # Check service status
spark-http-proxy restart   # Restart all proxy services
```

**`.loc` domains not resolving:**

```bash
sjust http-proxy-restart        # Restart HTTP proxy system
sjust dns-flush-cache          # Clear macOS DNS cache
```

- Verify DNS resolver configuration in `/etc/resolver/loc`

**Old proxy version after an upgrade made with Docker stopped:**

An upgrade with Docker stopped skips the container restart, so the old containers come back when Docker starts. Restarting them, from Docker Desktop or with `spark-http-proxy restart`, keeps the old version. Recreate them with the new one:

```bash
spark-http-proxy start          # Recreate the proxy containers
```

#### Package Installation Issues

**Homebrew formula conflicts:**

```bash
sjust system-upgrade      # Update all Homebrew packages
brew doctor               # Check for Homebrew issues
```

**Cask installation failures:**

- Some casks require manual intervention or have specific system requirements
- Check the specific error message and consult Homebrew cask documentation

### MacOS Quick Checks

- Clear the system DNS cache with the following commands:

```
sudo dscacheutil -flushcache
sudo killall -HUP mDNSResponder
```

### Ubuntu quick checks

- Check if dnsmasq can actually start or dnsdock is binding port 53 on 0.0.0.0
- Check the other way around
- Check you are running dnsmasq with the default configuration in `/etc/dnsmasq.conf` (you really should use `/etc/dnsmasq.d` to store personal config files!)
- Are your user in the `docker` group?
- Did your read the last notice about loggin' out, then in again to make unix know your user was added to such group?
