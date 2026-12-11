#!/usr/bin/env python3
"""Review the SSH keys available to the current user.

Keys come from files in ~/.ssh, the IdentityFile entries of ~/.ssh/config and
the agent at SSH_AUTH_SOCK. Every key is classified with ssh-keygen, which never
prompts here, and reported once per fingerprint with its algorithm, length,
passphrase state and findings. Nothing derived from private key material other
than the public fingerprint is printed or stored. macOS and Linux.

The audit never fails: it always exits 0, and anything that keeps it from
checking a source, such as a missing ssh-keygen or an unreachable agent, is
printed as a warning.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field

TIMEOUT = 10
MAX_KEY_FILE_BYTES = 64 * 1024
MAX_INCLUDE_DEPTH = 8

# Files in ~/.ssh that hold other people's or hosts' keys, never the user's own.
NOT_OWN_KEYS = re.compile(r"^(authorized_keys2?|known_hosts.*|config.*)$")
PRIVATE_HEADER = re.compile(
    rb"^-----BEGIN (OPENSSH |RSA |DSA |EC |ENCRYPTED )?PRIVATE KEY-----"
)
PUBLIC_KEY_TYPES = re.compile(
    r"^(ssh-rsa|ssh-dss|ssh-ed25519|ecdsa-sha2-nistp(256|384|521)"
    r"|sk-ssh-ed25519@openssh\.com|sk-ecdsa-sha2-nistp256@openssh\.com)\s+\S+"
)
# `ssh-keygen -l` and `ssh-add -l`: "<bits> <fingerprint> <comment> (<TYPE>)".
FINGERPRINT_LINE = re.compile(r"^(\d+)\s+(\S+)\s+(.*?)\s*\(([^()]+)\)\s*$")
WRONG_PASSPHRASE = re.compile(r"incorrect passphrase|bad passphrase", re.IGNORECASE)
# ssh_config tokens that do not depend on the destination host.
HOST_INDEPENDENT_TOKENS = ("%%", "%d", "%u")

OK, INFO, WARNING, CRITICAL = "ok", "info", "warning", "critical"
LEVEL_RANK = {OK: 0, INFO: 1, WARNING: 2, CRITICAL: 3}

# code: (level, reason shown on the key, summary line with the count)
FINDINGS = {
    "rsa-below-2048": (CRITICAL, "RSA below 2048 bits", "RSA {keys} below 2048 bits"),
    "dsa": (
        CRITICAL,
        "DSA, disabled since OpenSSH 9.8",
        "DSA {keys}, disabled since OpenSSH 9.8",
    ),
    "rsa-below-3072": (WARNING, "RSA below 3072 bits", "RSA {keys} below 3072 bits"),
    "no-passphrase": (
        WARNING,
        "no passphrase",
        "private {keys} without a passphrase",
    ),
    "unclassified": (
        WARNING,
        "unreadable, maybe a legacy encrypted PEM key",
        "{keys} that could not be read, maybe legacy encrypted PEM keys",
    ),
    "unreadable": (
        WARNING,
        "could not be read as a key",
        "{keys} that could not be read as SSH keys",
    ),
    "unreadable-private": (
        WARNING,
        "private key could not be read",
        "private {keys} that could not be read",
    ),
    "pub-mismatch": (
        WARNING,
        ".pub file does not match its private key",
        "{keys} in a .pub file that does not match its private key",
    ),
    "pub-unverified": (
        WARNING,
        ".pub file not checked against the private key",
        "{keys} whose .pub file could not be checked against the private key",
    ),
    "rsa-replace": (
        INFO,
        "replace with ECDSA P-384",
        "RSA {keys} of 3072 bits or more",
    ),
}
SUGGESTION = "Replace RSA keys with ECDSA P-384: ssh-keygen -t ecdsa -b 384"


@dataclass
class Result:
    returncode: int
    stdout: str = ""
    stderr: str = ""


def safe_env(environ=None):
    """Environment in which no OpenSSH tool can ask for a passphrase."""
    env = dict(os.environ if environ is None else environ)
    env.pop("SSH_ASKPASS", None)
    env["SSH_ASKPASS_REQUIRE"] = "never"
    return env


def run_command(cmd, timeout=TIMEOUT):
    """Run cmd with no stdin, no controlling terminal and no askpass helper."""
    try:
        proc = subprocess.run(
            cmd,
            check=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=safe_env(),
            timeout=timeout,
            start_new_session=True,
        )
    except FileNotFoundError:
        return Result(127, "", f"{cmd[0]}: command not found")
    except subprocess.TimeoutExpired:
        return Result(124, "", f"{cmd[0]}: timed out after {timeout}s")
    return Result(proc.returncode, proc.stdout, proc.stderr)


@dataclass
class Fingerprint:
    bits: int
    fingerprint: str
    comment: str
    key_type: str


def parse_fingerprint_line(line):
    """Parse one `ssh-keygen -l` / `ssh-add -l` line, or return None."""
    match = FINGERPRINT_LINE.match(line.strip())
    if not match:
        return None
    bits, fingerprint, comment, key_type = match.groups()
    if comment == "no comment":
        comment = ""
    # A certificate (RSA-CERT, ED25519-SK-CERT, ...) is graded as the key it
    # signs: it has the same fingerprint, algorithm and length.
    key_type = key_type.upper().removesuffix("-CERT")
    return Fingerprint(int(bits), fingerprint, comment, key_type)


def algorithm_label(key_type, bits):
    """Human label: RSA, DSA, ECDSA P-384, Ed25519, Ed25519-SK, ECDSA-SK P-256."""
    if key_type is None:
        return "unknown"
    if key_type in ("ECDSA", "ECDSA-SK"):
        return f"{key_type} P-{bits}"
    return key_type.replace("ED25519", "Ed25519")


def is_hardware(key_type):
    return bool(key_type) and key_type.endswith("-SK")


def fingerprint_private(path, runner, scratch):
    """Fingerprint the private key file itself, never its .pub sibling.

    ssh-keygen -l prefers <file>.pub when it exists, so the private key is
    reached through a symlink in an empty directory. The link holds no key data.
    """
    link = os.path.join(scratch, os.urandom(8).hex())
    os.symlink(os.path.abspath(path), link)
    try:
        return fingerprint_file(link, runner)
    finally:
        os.unlink(link)


def fingerprint_file(path, runner):
    result = runner(["ssh-keygen", "-l", "-f", path])
    if result.returncode != 0:
        return None
    for line in result.stdout.splitlines():
        parsed = parse_fingerprint_line(line)
        if parsed:
            return parsed
    return None


def passphrase_state(private_path, key_type, runner):
    """yes, no, hardware or unknown, by deriving the public key with an empty passphrase."""
    if is_hardware(key_type):
        return "hardware"
    result = runner(["ssh-keygen", "-y", "-P", "", "-f", private_path])
    if result.returncode == 0:
        return "no"
    if WRONG_PASSPHRASE.search(result.stderr or ""):
        return "yes"
    return "unknown"


def read_head(path):
    try:
        if not os.path.isfile(path) or os.path.getsize(path) > MAX_KEY_FILE_BYTES:
            return b""
        with open(path, "rb") as handle:
            return handle.readline(4096)
    except OSError:
        return b""


def file_kind(path):
    """'private', 'public' or None, from the first line of the file."""
    head = read_head(path)
    if PRIVATE_HEADER.match(head):
        return "private"
    if PUBLIC_KEY_TYPES.match(head.decode("utf-8", "replace")):
        return "public"
    return None


def ssh_dir_candidates(ssh_dir):
    """Regular files in ~/.ssh that may hold the user's keys, and a warning."""
    if not os.path.isdir(ssh_dir):
        return [], None
    try:
        names = sorted(os.listdir(ssh_dir))
    except OSError as error:
        return [], f"could not list {ssh_dir}: {error.strerror or error}"
    paths = []
    for name in names:
        if NOT_OWN_KEYS.match(name):
            continue
        path = os.path.join(ssh_dir, name)
        if os.path.isfile(path):
            paths.append(path)
    return paths, None


def expand_config_path(value, home, user):
    """Expand ~ and host-independent tokens; None when the path depends on the host."""

    def token(match):
        tok = match.group(0)
        if tok not in HOST_INDEPENDENT_TOKENS:
            raise KeyError(tok)
        return {"%%": "%", "%d": home, "%u": user}[tok]

    try:
        value = re.sub(r"%.", token, value)
    except KeyError:
        return None
    if value == "~" or value.startswith("~/"):
        value = home + value[1:]
    return value


def config_lines(path):
    """(keyword, value) pairs of an ssh_config file; raises OSError when unreadable."""
    with open(path, encoding="utf-8", errors="replace") as handle:
        text = handle.read()
    out = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = re.match(r"^(\S+?)\s*(?:=\s*|\s+)(.*)$", line)
        if match:
            out.append((match.group(1).lower(), match.group(2).strip()))
    return out


def split_values(value):
    return [part.strip('"') for part in re.findall(r'"[^"]*"|\S+', value)]


def identity_files(home, user):
    """IdentityFile paths from ~/.ssh/config and its Include files.

    Returns the paths, the config files read and a warning for every config file
    that exists but cannot be read, since its identities are then not checked.
    """
    ssh_dir = os.path.join(home, ".ssh")
    found, read, warnings = [], [], []

    def walk(path, depth):
        if depth > MAX_INCLUDE_DEPTH or path in read or not os.path.isfile(path):
            return
        read.append(path)
        try:
            lines = config_lines(path)
        except OSError as error:
            shown = display_dir(path, home) + "/" + os.path.basename(path)
            reason = error.strerror or error
            warnings.append(
                f"could not read {shown} ({reason}), so its IdentityFile keys were not checked"
            )
            return
        for keyword, value in lines:
            if keyword == "identityfile":
                for item in split_values(value):
                    expanded = expand_config_path(item, home, user)
                    if expanded and expanded.lower() != "none":
                        if not os.path.isabs(expanded):
                            expanded = os.path.join(ssh_dir, expanded)
                        found.append(expanded)
            elif keyword == "include":
                for item in split_values(value):
                    expanded = expand_config_path(item, home, user)
                    if not expanded:
                        continue
                    if not os.path.isabs(expanded):
                        expanded = os.path.join(ssh_dir, expanded)
                    for match in sorted(glob.glob(expanded)):
                        walk(match, depth + 1)

    walk(os.path.join(ssh_dir, "config"), 0)
    return found, read, warnings


@dataclass
class Key:
    fingerprint: str | None
    key_type: str | None
    bits: int | None
    comment: str = ""
    names: list = field(default_factory=list)
    locations: list = field(default_factory=list)
    passphrases: list = field(default_factory=list)
    extra: list = field(default_factory=list)
    findings: list = field(default_factory=list)
    status: str = OK

    @property
    def algorithm(self):
        return algorithm_label(self.key_type, self.bits)

    @property
    def passphrase(self):
        for state in ("no", "unknown", "yes", "hardware"):
            if state in self.passphrases:
                return state
        return "n/a"

    def add(self, name, location, passphrase=None, codes=()):
        for code in codes:
            if code not in self.extra:
                self.extra.append(code)
        if name and name not in self.names:
            self.names.append(name)
        if location not in self.locations:
            self.locations.append(location)
        if passphrase:
            self.passphrases.append(passphrase)


def pair_files(paths, configured=()):
    """Group candidate files as (private, public, unreadable) triples.

    A private key and its .pub sibling form one pair, even when the private
    file cannot be read: its checks then report it. A .pub file that is not a
    readable public key, and a configured identity that is not a readable key,
    are returned as unreadable so they are reported instead of skipped.
    """
    configured = {os.path.realpath(path) for path in configured}
    kinds = {}
    for path in paths:
        real = os.path.realpath(path)
        if real not in kinds:
            kinds[real] = (path, file_kind(path))
    pairs, used = [], set()
    for real, (path, kind) in kinds.items():
        if real in used:
            continue
        if kind == "private":
            pub = path + ".pub"
            if os.path.isfile(pub) and file_kind(pub) == "public":
                used.update({real, os.path.realpath(pub)})
                pairs.append((path, pub, None))
            else:
                used.add(real)
                pairs.append((path, None, None))
            continue
        if path.endswith(".pub"):
            base = path[:-4]
            used.add(real)
            if kind != "public":
                pairs.append((None, None, path))
            elif os.path.isfile(base) and os.path.realpath(base) not in used:
                used.add(os.path.realpath(base))
                pairs.append((base, path, None))
            else:
                pairs.append((None, path, None))
            continue
        if kind == "public":
            used.add(real)
            pairs.append((None, path, None))
            continue
        # Neither header matched: leave a file with a public .pub sibling to
        # that sibling, and report it only when the config names it.
        if file_kind(path + ".pub") == "public":
            continue
        if real in configured and os.path.lexists(path):
            used.add(real)
            pairs.append((None, None, path))
    return pairs


def display_dir(path, home):
    directory = os.path.dirname(os.path.abspath(path))
    if directory == home:
        return "~"
    if directory.startswith(home + os.sep):
        return "~" + directory[len(home) :]
    return directory


def key_name(private, public):
    name = os.path.basename(private or public)
    return name.removesuffix(".pub")


def agent_keys(environ, runner):
    """(fingerprints, note): note explains why the agent was not checked."""
    if not environ.get("SSH_AUTH_SOCK"):
        return [], "SSH agent not checked: SSH_AUTH_SOCK is not set"
    result = runner(["ssh-add", "-l"])
    if result.returncode == 1 and "no identities" in (result.stdout + result.stderr):
        return [], None
    if result.returncode != 0:
        return [], "SSH agent not checked: the agent did not answer"
    keys = [parse_fingerprint_line(line) for line in result.stdout.splitlines()]
    return [key for key in keys if key], None


def findings_for(key):
    codes = []
    if key.key_type is None and not key.extra:
        codes.append("unclassified")
    elif key.key_type == "DSA":
        codes.append("dsa")
    elif key.key_type == "RSA":
        if key.bits < 2048:
            codes.append("rsa-below-2048")
        elif key.bits < 3072:
            codes.append("rsa-below-3072")
        else:
            codes.append("rsa-replace")
    if key.passphrase == "no":
        codes.append("no-passphrase")
    elif key.passphrase == "unknown":
        codes.append("unreadable-private")
    return codes + key.extra


def worst(levels):
    return max(levels, key=LEVEL_RANK.__getitem__, default=OK)


def audit(home, environ, runner, user=None):
    """Collect, classify and grade every key; returns the report as a dict."""
    user = user or environ.get("USER") or os.path.basename(home)
    ssh_dir = os.path.join(home, ".ssh")
    configured, config_files, warnings = identity_files(home, user)
    ssh_files, ssh_dir_warning = ssh_dir_candidates(ssh_dir)
    if ssh_dir_warning:
        warnings.append(ssh_dir_warning)
    keys, by_fingerprint = [], {}

    def merge(parsed, name, location, passphrase, codes=()):
        if parsed is None:
            key = Key(None, None, None)
            keys.append(key)
        elif parsed.fingerprint in by_fingerprint:
            key = by_fingerprint[parsed.fingerprint]
        else:
            key = Key(parsed.fingerprint, parsed.key_type, parsed.bits, parsed.comment)
            by_fingerprint[parsed.fingerprint] = key
            keys.append(key)
        key.add(name, location, passphrase, codes)

    # A configured identity outside ~/.ssh brings its .pub sibling, so a
    # damaged private key there is still paired with it and reported.
    siblings = [
        path + ".pub"
        for path in configured
        if not path.endswith(".pub") and os.path.isfile(path + ".pub")
    ]
    candidates = ssh_files + configured + siblings
    with tempfile.TemporaryDirectory(prefix="ssh-keys-audit-") as scratch:
        for private, public, unreadable in pair_files(candidates, configured):
            if unreadable:
                name, where = (
                    os.path.basename(unreadable),
                    display_dir(unreadable, home),
                )
                merge(None, name, where, None, ("unreadable",))
                continue
            pub_fp = fingerprint_file(public, runner) if public else None
            if private is None:
                codes = () if pub_fp else ("unreadable",)
                merge(
                    pub_fp,
                    key_name(None, public),
                    display_dir(public, home),
                    None,
                    codes,
                )
                continue

            priv_fp = fingerprint_private(private, runner, scratch)
            parsed, codes = priv_fp or pub_fp, []
            if pub_fp and priv_fp and pub_fp.fingerprint != priv_fp.fingerprint:
                where = display_dir(public, home)
                merge(pub_fp, os.path.basename(public), where, None, ("pub-mismatch",))
            elif pub_fp and priv_fp:
                parsed = pub_fp
            elif pub_fp:
                codes.append("pub-unverified")
            key_type = parsed.key_type if parsed else None
            passphrase = passphrase_state(private, key_type, runner)
            where = display_dir(private, home)
            merge(parsed, key_name(private, public), where, passphrase, codes)

    agent, agent_note = agent_keys(environ, runner)
    for parsed in agent:
        merge(parsed, None, "agent", None)

    for key in keys:
        if not key.names:
            key.names.append(key.comment or "(agent)")
        key.findings = findings_for(key)
        key.status = worst(FINDINGS[code][0] for code in key.findings)

    keys.sort(key=lambda k: (-LEVEL_RANK[k.status], k.names[0]))
    counts = {}
    for key in keys:
        for code in key.findings:
            counts[code] = counts.get(code, 0) + 1
    findings = [
        {
            "code": code,
            "level": FINDINGS[code][0],
            "count": counts[code],
            "message": summary_line(code, counts[code]),
        }
        for code in FINDINGS
        if code in counts
    ]
    return {
        "status": worst(key.status for key in keys),
        "warnings": warnings + ([agent_note] if agent_note else []),
        "keys": [key_dict(key) for key in keys],
        "findings": findings,
        "suggestion": SUGGESTION if any(k.key_type == "RSA" for k in keys) else None,
        "sources": {
            "ssh_dir": ssh_dir,
            "config_files": config_files,
            "identity_files": configured,
            "agent": {"checked": agent_note is None, "note": agent_note},
        },
    }


def summary_line(code, count):
    noun = "key" if count == 1 else "keys"
    return f"{count} " + FINDINGS[code][2].format(keys=noun)


def key_dict(key):
    return {
        "names": key.names,
        "locations": key.locations,
        "algorithm": key.algorithm,
        "type": key.key_type,
        "bits": key.bits,
        "fingerprint": key.fingerprint,
        "comment": key.comment,
        "passphrase": key.passphrase,
        "status": key.status,
        "findings": [
            {"code": code, "level": FINDINGS[code][0], "reason": FINDINGS[code][1]}
            for code in key.findings
        ],
    }


def status_cell(key):
    if not key["findings"]:
        return key["status"]
    reasons = "; ".join(item["reason"] for item in key["findings"])
    return f"{key['status']}: {reasons}"


def empty_report(warning):
    """Report for an audit that could not look at any key."""
    return {
        "status": WARNING,
        "warnings": [warning],
        "keys": [],
        "findings": [],
        "suggestion": None,
        "sources": None,
    }


def render(report):
    lines = []
    warnings = [f"Warning: {text}" for text in report["warnings"]]
    if not report["keys"]:
        lines.append("No SSH keys found.")
        return "\n".join(lines + warnings) + "\n"

    header = ("NAME", "LOCATION", "ALGORITHM", "BITS", "PASSPHRASE", "STATUS")
    rows = [
        (
            ", ".join(key["names"]),
            ", ".join(key["locations"]),
            key["algorithm"],
            "-" if key["bits"] is None else str(key["bits"]),
            key["passphrase"],
            status_cell(key),
        )
        for key in report["keys"]
    ]
    widths = [max(len(row[i]) for row in [header, *rows]) for i in range(len(header))]
    for row in [header, *rows]:
        cells = [cell.ljust(widths[i]) for i, cell in enumerate(row[:-1])]
        lines.append("  ".join([*cells, row[-1]]).rstrip())

    if report["findings"] or report["suggestion"] or warnings:
        lines.append("")
    marks = {CRITICAL: "!!", WARNING: "!", INFO: "i"}
    for finding in report["findings"]:
        lines.append(f"{marks[finding['level']]} {finding['message']}")
    if report["suggestion"]:
        lines.append(f"-> {report['suggestion']}")
    return "\n".join(lines + warnings) + "\n"


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(0, f"Warning: {self.prog}: {message}\n")


def main(argv=None, environ=None, runner=run_command, which=shutil.which, out=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    parser = Parser(
        prog="sec-ssh-keys-audit",
        description="Review the SSH keys in ~/.ssh, ~/.ssh/config and the SSH agent.",
        epilog="Always exits 0: findings and problems are printed as warnings.",
    )
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args, unknown = parser.parse_known_args(argv)

    if which("ssh-keygen") is None:
        report = empty_report(
            "ssh-keygen not found, so no key was checked; install OpenSSH"
        )
    else:
        home = os.path.realpath(environ.get("HOME") or os.path.expanduser("~"))
        try:
            report = audit(home, environ, runner)
        except Exception as error:  # noqa: BLE001 - the audit must never fail
            report = empty_report(f"the audit stopped early: {error}")
    if unknown:
        report["warnings"].append(f"ignored unknown arguments: {' '.join(unknown)}")
    if args.json:
        out.write(json.dumps(report, indent=2) + "\n")
    else:
        out.write(render(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
