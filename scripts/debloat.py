#!/usr/bin/env python3
"""Strip Omarchy's default launchers, preinstalled apps and extra packages.

Reads the removal list from debloat.json next to this folder. Anything named in
~/.config/omarchy-debloat/keep (one name per line, # for comments) is never
touched; anything in ~/.config/omarchy-debloat/remove is removed even when the
list keeps it by default.

  debloat.py pick [--tier T]             tick what to remove, one section at a
                                         time (needs a terminal; uses gum), then
                                         apply it; the tier sets what starts ticked
  debloat.py list [--markdown]           print the removal list
  debloat.py plan [--tier T] [--only NAME...]
                                         show what is on this machine and would go
  debloat.py apply [--tier T] [--only NAME...] [--yes]
                                         remove it; --only limits it to the named
                                         items, whatever their tier
  debloat.py clean [--purge-config] [--yes]
                                         remove orphaned packages, trim the package
                                         cache, and move leftover app settings into
                                         a backup folder (with --purge-config)
  debloat.py ntp [set SERVER... | reset]
                                         unlocked once ntp-cloudflare is applied:
                                         show the time server, use your own (it is
                                         checked first), or go back to Cloudflare
  debloat.py keep NAME... / unkeep NAME...
                                         edit the keep list

Tiers build on each other: lite < standard < max < ultra (the default, the
whole list). Each section of the list belongs to one tier. Nothing under
/usr/share/omarchy is changed.

Entries come in six kinds (a section's kind, unless an entry names its own):
launcher (a .desktop file), package, widget (a bar widget in shell.json), file
(a system config file to write, such as a NetworkManager override), userfile
(files to put in your home folder, such as a replacement program and the
setting that points Omarchy at it) and check (a shell test that flags
something to fix by hand; reported, never applied).
"""

import argparse
import json
import os
import re
import shlex
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIST_FILE = ROOT / "debloat.json"
HOME = Path.home()
APPS_DIR = HOME / ".local/share/applications"
ICON_DIRS = [HOME / ".local/share/icons/hicolor/256x256/apps", APPS_DIR / "icons"]
CONFIG_HOME = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config")
KEEP_FILE = CONFIG_HOME / "omarchy-debloat/keep"
REMOVE_FILE = CONFIG_HOME / "omarchy-debloat/remove"
STATE_DIR = HOME / ".local/state/omarchy-debloat"
OPT_OUT_MARKER = HOME / ".local/state/omarchy/preinstalls-removed"
SHELL_JSON = CONFIG_HOME / "omarchy/shell.json"
# Where coding agents read skills; apps like Superwhisper link theirs in here.
SKILL_DIRS = [HOME / ".agents/skills", HOME / ".claude/skills", HOME / ".codex/skills",
              HOME / ".pi/agent/skills", HOME / ".gemini/config/skills", HOME / ".hermes/skills"]


def load_list():
    return json.loads(LIST_FILE.read_text())


def load_names(path):
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return set()
    return {line.split("#")[0].strip().lower() for line in lines if line.split("#")[0].strip()}


def save_names(path, names):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{name}\n" for name in sorted(names)))


def load_keep():
    return load_names(KEEP_FILE)


def save_keep(names):
    save_names(KEEP_FILE, names)


def run(cmd, **kwargs):
    return subprocess.run(cmd, capture_output=True, text=True, **kwargs)


def installed_packages():
    result = run(["pacman", "-Qq"])
    if result.returncode != 0:
        sys.exit("pacman -Qq failed; is this Arch?")
    return set(result.stdout.split())


def icon_name(app_name):
    out = "".join(c if c.isalnum() else "-" for c in app_name.lower())
    while "--" in out:
        out = out.replace("--", "-")
    return out.strip("-")


TIERS = ["lite", "standard", "max", "ultra"]


def in_tier(section, tier):
    return TIERS.index(section["tier"]) <= TIERS.index(tier)


def kind_of(section, entry):
    return entry.get("kind", section["kind"])


def load_shell():
    try:
        return json.loads(SHELL_JSON.read_text())
    except (OSError, ValueError):
        return {}


def bar_widgets(shell):
    """Every widget id on the bar, in any section of its layout."""
    layout = shell.get("bar", {}).get("layout", {})
    return {w.get("id") for widgets in layout.values() if isinstance(widgets, list)
            for w in widgets if isinstance(w, dict)}


def is_present(section, entry, installed):
    kind = kind_of(section, entry)
    if kind == "launcher":
        return (APPS_DIR / f"{entry['name']}.desktop").exists()
    if kind == "widget":
        return entry["name"] in bar_widgets(load_shell())
    if kind == "check":
        # The test succeeds when there is something to fix.
        return run(["bash", "-c", entry["test"]]).returncode == 0
    if kind == "file":
        # Still to do: what it overrides is there, and our file is missing or out of date.
        # With done_if, any file of ours holding that text counts as done, so a
        # choice made after it (such as your own time server) is not undone.
        current = file_text(Path(entry["path"]))
        if entry.get("done_if") and current and entry["done_if"] in current:
            return False
        return Path(entry["when"]).exists() and current != entry["content"]
    if kind == "userfile":
        return any(file_text(target) != wanted for target, wanted, _ in user_files(entry))
    return entry["name"] in installed


def file_text(path):
    try:
        return path.read_text()
    except OSError:
        return None


def user_files(entry):
    """(target, wanted text, mode) for each file of a userfile entry."""
    out = []
    for spec in entry["files"]:
        wanted = (ROOT / spec["source"]).read_text() if "source" in spec else spec["content"]
        out.append((Path(spec["path"]).expanduser(), wanted, int(spec.get("mode", "644"), 8)))
    return out


def present(data):
    """The list's sections, holding only entries on this machine; empty ones dropped."""
    installed = installed_packages()
    out = []
    for section in data["sections"]:
        entries = [e for e in section["entries"] if is_present(section, e, installed)]
        if entries:
            out.append({**section, "entries": entries})
    return out


def removing(section, entry, tier, keep, opt_in):
    """Whether an entry goes: the keep list wins, then an explicit pick, then the tier."""
    name = entry["name"].lower()
    if name in keep:
        return False
    if name in opt_in:
        return True
    return in_tier(section, tier) and entry.get("default", True) is not False


def selection(data, tier, keep, only=None):
    """What goes on this machine: ({kind: [entries]}, kept).

    With only, just the named items go, whatever their tier or default; the
    keep list still wins.
    """
    opt_in = load_names(REMOVE_FILE)
    only = {name.lower() for name in only} if only else None
    kept, chosen = [], {"launcher": [], "package": [], "widget": [], "file": [], "userfile": [], "check": []}
    for section in present(data):
        for entry in section["entries"]:
            kind = kind_of(section, entry)
            if only is not None:
                if entry["name"].lower() in only and entry["name"].lower() not in keep:
                    chosen[kind].append(entry)
                continue
            if removing(section, entry, tier, keep, opt_in):
                chosen[kind].append(entry)
            elif in_tier(section, tier):
                kept.append((entry["name"], kind))
    return chosen, kept


def package_size(names):
    if not names:
        return ""
    result = run(["pacman", "-Qi", *names])
    total = 0.0
    units = {"B": 1 / 1024**2, "KiB": 1 / 1024, "MiB": 1, "GiB": 1024}
    for line in result.stdout.splitlines():
        if line.startswith("Installed Size"):
            value, unit = line.split(":", 1)[1].split()
            total += float(value) * units.get(unit, 0)
    return f"{total / 1024:.1f} GiB" if total >= 1024 else f"{total:.0f} MiB"


def cascade(names):
    """Every package pacman would remove for these, dependencies included.

    pacman --print needs no root and fails the same way the real removal
    would (a package something else still needs), so it doubles as a check.
    """
    if not names:
        return [], ""
    result = run(["pacman", "-Rs", "--print", "--print-format", "%n", *names])
    if result.returncode != 0:
        return [], result.stderr.strip() or result.stdout.strip()
    return result.stdout.split(), ""


def describe(names):
    """(name, pacman's one-line description) for each package."""
    result = run(["pacman", "-Qi", *names])
    found, name = {}, None
    for line in result.stdout.splitlines():
        if line.startswith("Name "):
            name = line.split(":", 1)[1].strip()
        elif line.startswith("Description ") and name:
            found[name] = line.split(":", 1)[1].strip()
    return [(n, found.get(n, "")) for n in names]


def desktop_ids(package):
    result = run(["pacman", "-Qlq", package])
    return [Path(line).stem for line in result.stdout.splitlines()
            if line.endswith(".desktop") and "/applications/" in line]


def privileged(cmd, reason):
    """Run a root command: sudo in a terminal, pkexec with a reason otherwise."""
    if sys.stdin.isatty():
        return subprocess.run(["sudo", *cmd]).returncode
    if shutil.which("omarchy-shell"):
        run(["omarchy-shell", "-q", "omarchy.polkit", "expect", " ".join(cmd), reason])
    return subprocess.run(["pkexec", *cmd]).returncode


def confirm(question, assume_yes):
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        sys.exit("Not a terminal: pass --yes to go ahead.")
    return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")


def cmd_list(args):
    data = load_list()
    if args.markdown:
        print(markdown(data))
        return
    for tier in data["tiers"]:
        print(f"\n{tier['title']} ({tier['id']}): {tier['about']}")
    for section in data["sections"]:
        print(f"\n{section['title']} [tier {section['tier']}]")
        for entry in section["entries"]:
            note = f"  (risk: {entry['risk']})" if entry.get("risk") else ""
            off = "  [kept unless picked]" if entry.get("default", True) is False else ""
            print(f"  {entry['name']:<24} {entry['why']}{note}{off}")
    print("\nNever removed")
    for entry in data["never"]:
        print(f"  {entry['name']:<24} {entry['why']}")


def table(entries, note_default):
    risky = any(entry.get("risk") for entry in entries)
    out = ["| Name | What it is | Risk |" if risky else "| Name | What it is |",
           "| --- | --- | --- |" if risky else "| --- | --- |"]
    for entry in entries:
        why = entry["why"]
        if note_default and entry.get("default", True) is False:
            why += " (kept unless you pick it)"
        row = f"| `{entry['name']}` | {why} |"
        if risky:
            row += f" {entry.get('risk', '')} |"
        out.append(row)
    return out


def markdown(data):
    out = ["# Omarchy debloat list", "",
           "Generated from `debloat.json` by `scripts/debloat.py list --markdown`. "
           "Edit the JSON, then regenerate this file.", "",
           "## Tiers", "",
           "Each tier removes its own sections plus everything in the tiers before it. "
           "`scripts/debloat.py pick --tier <tier>` starts with that tier ticked and "
           "lets you change any item.", "",
           "| Tier | Removes |", "| --- | --- |"]
    for tier in data["tiers"]:
        titles = [s["title"] for s in data["sections"] if s["tier"] == tier["id"]]
        out.append(f"| `{tier['id']}` ({tier['title']}) | {tier['about']} "
                   f"Sections: {', '.join(titles)}. |")
    out.append("")
    for section in data["sections"]:
        out += [f"## {section['title']} (tier: {section['tier']})", "", section["about"], ""]
        out += table(section["entries"], True) + [""]
    out += ["## Never removed", "",
            "These look optional but other parts of Omarchy depend on them.", ""]
    out += table(data["never"], False)
    return "\n".join(out).rstrip() + "\n"


def cmd_plan(args):
    data = load_list()
    keep = load_keep()
    only = getattr(args, "only", None)
    chosen, kept = selection(data, args.tier, keep, only)
    launchers, packages = chosen["launcher"], chosen["package"]
    names = [entry["name"] for entry in packages]
    scope = f"only {', '.join(only)}" if only else f"tier {args.tier}"
    print(f"Scope: {scope}   keep list: {KEEP_FILE}\n")
    print(f"Launchers to delete ({len(launchers)}):")
    for entry in launchers:
        print(f"  - {entry['name']}")
    if chosen["widget"]:
        print(f"\nBar widgets to take off ({len(chosen['widget'])}):")
        for entry in chosen["widget"]:
            print(f"  - {entry['name']:<24} {entry['why']}   RISK: {entry.get('risk', '')}")
    if chosen["file"]:
        print(f"\nSystem files to write ({len(chosen['file'])}, needs your password):")
        for entry in chosen["file"]:
            print(f"  - {entry['name']:<24} {entry['why']}   RISK: {entry.get('risk', '')}")
            print(f"    {entry['path']}")
    print(f"\nPackages to remove ({len(packages)}, {package_size(names) or '0 MiB'} "
          "plus dependencies nothing else needs):")
    for entry in packages:
        risk = f"   RISK: {entry['risk']}" if entry.get("risk") else ""
        print(f"  - {entry['name']:<24} {entry['why']}{risk}")
    full, error = cascade(names)
    extra = [name for name in full if name not in names]
    if error:
        print(f"\npacman would refuse this removal:\n{error}")
    elif extra and getattr(args, "deps", False):
        print(f"\nDependencies that go with them ({len(extra)}, {package_size(extra)}):")
        for name, about in describe(extra):
            print(f"  - {name:<24} {about}")
    elif extra:
        print(f"\nDependencies that go with them ({len(extra)}, {package_size(extra)}; "
              "--deps describes each): " + " ".join(extra))
    if kept:
        print("\nKept (keep list or off by default):")
        for name, kind in kept:
            print(f"  = {name} ({kind})")
    if "google-chrome" in names and chrome_is_default():
        print("\nGoogle Chrome is your default browser: apply will refuse to remove it until "
              "you set another (omarchy default browser firefox).")
    if packages and not only and marker_due(data, packages) and not OPT_OUT_MARKER.exists():
        print(f"\nWill create {OPT_OUT_MARKER} (Omarchy's opt-out for preinstall hotkeys).")
    if chosen["userfile"]:
        print(f"\nFiles to put in your home folder ({len(chosen['userfile'])}):")
        for entry in chosen["userfile"]:
            print(f"  - {entry['name']:<24} {entry['why']}")
            for target, _, _ in user_files(entry):
                print(f"    {target}")
    if chosen["check"]:
        print(f"\nTo fix by hand ({len(chosen['check'])}):")
        for entry in chosen["check"]:
            print(f"  ! {entry['name']:<24} {entry['why']}")
            print(f"    {entry['fix']}")
    if not any(v for k, v in chosen.items() if k != "check"):
        print("\nNothing to remove.")


def marker_due(data, packages):
    """Omarchy's opt-out marker turns off every preinstall's hotkeys and stops
    updates re-adding them, so set it only when none of them will be left."""
    going = {entry["name"] for entry in packages}
    installed = installed_packages()
    preinstalls = next(s for s in data["sections"] if s["id"] == "preinstalls")["entries"]
    return all(e["name"] in going or e["name"] not in installed for e in preinstalls)


def chrome_is_default():
    result = run(["omarchy-cmd-default-browser"])
    return "chrome" in result.stdout.lower()


def remove_launcher(name):
    (APPS_DIR / f"{name}.desktop").unlink(missing_ok=True)
    for folder in ICON_DIRS:
        for icon in (icon_name(name), name):
            (folder / f"{icon}.png").unlink(missing_ok=True)


def unpin(ids):
    result = run(["omarchy", "dock", "pinned"])
    pinned = set(result.stdout.split("\n")) if result.returncode == 0 else set()
    for desktop_id in ids:
        if desktop_id in pinned:
            run(["omarchy", "dock", "unpin", desktop_id])
            print(f"Unpinned {desktop_id} from the dock")


def cmd_apply(args):
    data = load_list()
    only = getattr(args, "only", None)
    chosen, _ = selection(data, args.tier, load_keep(), only)
    launchers, packages = chosen["launcher"], chosen["package"]
    cmd_plan(args)
    if not any(v for k, v in chosen.items() if k != "check"):
        return
    if not confirm("\nRemove all of the above?", args.yes):
        print("Nothing changed.")
        return

    names = [entry["name"] for entry in packages]
    if "google-chrome" in names and chrome_is_default():
        sys.exit("Google Chrome is still your default browser; nothing changed. Set another "
                 "first (omarchy default browser firefox), or keep google-chrome.")
    if cascade(names)[1]:
        sys.exit("pacman would refuse this removal (see above); nothing changed. "
                 "Add the package it names to the keep list and try again.")
    dock_ids = [entry["name"] for entry in launchers]
    for name in names:
        dock_ids += desktop_ids(name)

    for entry in launchers:
        remove_launcher(entry["name"])
        print(f"Deleted launcher {entry['name']}")
    unpin(dock_ids)
    run(["update-desktop-database", str(APPS_DIR)])

    if chosen["widget"]:
        remove_widgets([entry["name"] for entry in chosen["widget"]])
    for entry in chosen["file"]:
        write_system_file(entry)
        if entry.get("note"):
            print(f"  {entry['note']}")
    for entry in chosen["userfile"]:
        for target, wanted, mode in user_files(entry):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(wanted)
            target.chmod(mode)
            print(f"Wrote {target}")
        if entry.get("note"):
            print(f"  {entry['note']}")

    if packages and not only and marker_due(data, packages):
        OPT_OUT_MARKER.parent.mkdir(parents=True, exist_ok=True)
        OPT_OUT_MARKER.touch()
        run(["omarchy-restart-hyprctl"])

    if names:
        code = privileged(["pacman", "-Rns", "--noconfirm", *names],
                          "Claude is removing Omarchy apps you chose to debloat")
        if code != 0:
            sys.exit("pacman could not remove the packages; nothing else was removed.")
        print(f"Removed {len(names)} packages")
    log(f"apply tier={args.tier} only={only} launchers={[e['name'] for e in launchers]} packages={names} "
        f"widgets={[e['name'] for e in chosen['widget']]} files={[e['path'] for e in chosen['file']]} "
        f"userfiles={[e['name'] for e in chosen['userfile']]}")


def remove_widgets(ids):
    """Take widgets off the bar; shell.json reloads on save. A backup goes first."""
    shell = load_shell()
    if not shell:
        print(f"Could not read {SHELL_JSON}; bar widgets left alone.")
        return
    stamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S%z")
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    backup = STATE_DIR / f"shell.json.{stamp}"
    shutil.copy2(SHELL_JSON, backup)
    layout = shell["bar"]["layout"]
    for key, widgets in layout.items():
        if isinstance(widgets, list):
            layout[key] = [w for w in widgets if not (isinstance(w, dict) and w.get("id") in ids)]
    SHELL_JSON.write_text(json.dumps(shell, indent=2, ensure_ascii=False) + "\n")
    print(f"Took {', '.join(ids)} off the bar (backup: {backup})")


def write_system_file(entry):
    """Install a root-owned config file, then run its reload command, in one prompt."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=STATE_DIR, suffix=".conf", delete=False) as handle:
        handle.write(entry["content"])
    try:
        script = f"install -Dm644 {shlex.quote(handle.name)} {shlex.quote(entry['path'])}"
        if entry.get("reload"):
            script += " && " + shlex.join(entry["reload"])
        code = privileged(["sh", "-c", script], f"Claude is writing {entry['path']} for debloat")
    finally:
        os.unlink(handle.name)
    if code != 0:
        sys.exit(f"Could not write {entry['path']}.")
    print(f"Wrote {entry['path']}")


NTP_ENTRY = "ntp-cloudflare"
NTP_FALLBACK = "time.cloudflare.com"
SERVER_NAME = re.compile(r"^(?=.{1,253}$)([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")


def ntp_entry():
    return next(e for s in load_list()["sections"] for e in s["entries"] if e["name"] == NTP_ENTRY)


def valid_server(name):
    """A host name, IPv4 or IPv6 address: nothing that could break the config file."""
    if SERVER_NAME.match(name):
        return True
    for family in (socket.AF_INET, socket.AF_INET6):
        try:
            socket.inet_pton(family, name)
            return True
        except OSError:
            pass
    return False


def ntp_probe(server, timeout=2.0):
    """Ask a server for the time once (SNTP), trying each address it resolves to.

    Returns (clock offset in seconds, "") or (None, why it failed).
    """
    try:
        addresses = socket.getaddrinfo(server, 123, type=socket.SOCK_DGRAM)
    except OSError as error:
        return None, f"cannot resolve: {error.strerror or error}"
    why = "no answer"
    for family, _, _, _, address in addresses[:6]:
        with socket.socket(family, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout)
            sent = time.time()
            try:
                sock.sendto(b"\x1b" + 47 * b"\0", address)  # version 3, client mode
                data, _ = sock.recvfrom(512)
            except OSError as error:
                why = "no answer" if isinstance(error, socket.timeout) else str(error)
                continue
        received = time.time()
        if len(data) < 48 or data[1] == 0:
            why = "answered, but is not synchronized (stratum 0)"
            continue
        seconds, fraction = struct.unpack("!II", data[40:48])
        server_time = seconds - 2208988800 + fraction / 2**32  # NTP counts from 1900
        return server_time - (sent + received) / 2, ""
    return None, why


def ntp_content(servers):
    entry = ntp_entry()
    if servers == [NTP_FALLBACK]:
        return entry["content"]
    marker = entry["done_if"]
    return (f"{marker}: sync the clock with your own time server, not ntp.omarchy.org.\n"
            "# Cloudflare stays the fallback. `debloat.py ntp reset` goes back to Cloudflare;\n"
            "# delete this file and run `systemctl restart systemd-timesyncd` to undo it all.\n"
            f"[Time]\nNTP={' '.join(servers)}\nFallbackNTP={NTP_FALLBACK}\n")


def cmd_ntp(args):
    entry = ntp_entry()
    path = Path(entry["path"])
    current = file_text(path) or ""
    if entry["done_if"] not in current:
        sys.exit("Locked: time sync still uses Omarchy's server. Unlock it by moving it to "
                 f"Cloudflare first:\n  scripts/debloat.py apply --only {NTP_ENTRY} --yes")
    configured = next((line.split("=", 1)[1].split() for line in current.splitlines()
                       if line.startswith("NTP=")), [])
    active = run(["timedatectl", "show-timesync", "--property=ServerName", "--value"]).stdout.strip()

    if args.action is None:
        print(f"Time server: {' '.join(configured) or '(none)'}  (fallback {NTP_FALLBACK})")
        print(f"Syncing with: {active or 'nothing yet'}")
        print("Use your own: scripts/debloat.py ntp set <server> [<server>...]")
        return
    if args.action == "reset":
        servers = [NTP_FALLBACK]
    else:
        servers = args.servers
        if not servers or len(servers) > 8:
            sys.exit("Give one to eight servers: scripts/debloat.py ntp set ntp.example.lan")
        bad = [name for name in servers if not valid_server(name)]
        if bad:
            sys.exit(f"Not a host name or IP address: {', '.join(bad)}")
    if servers == configured:
        print(f"Already using {' '.join(servers)}.")
        return

    if not args.no_check:
        answered = 0
        for server in servers:
            offset, error = ntp_probe(server)
            if error:
                print(f"  {server}: {error}")
            else:
                answered += 1
                print(f"  {server}: answers, clock offset {offset:+.3f} s")
        if not answered:
            sys.exit("No server answered on UDP port 123, so nothing changed. "
                     "Check the name and the firewall, or pass --no-check to set it anyway.")
    if not confirm(f"Sync the clock with {' '.join(servers)} (fallback {NTP_FALLBACK})?", args.yes):
        print("Nothing changed.")
        return
    write_system_file({**entry, "content": ntp_content(servers)})
    time.sleep(3)
    active = run(["timedatectl", "show-timesync", "--property=ServerName", "--value"]).stdout.strip()
    print(f"Syncing with: {active or 'not yet (check timedatectl timesync-status)'}")
    log(f"ntp servers={servers}")


def cmd_clean(args):
    data = load_list()
    orphans = run(["pacman", "-Qdtq"]).stdout.split()
    print(f"Orphaned packages ({len(orphans)}): {' '.join(orphans) or 'none'}")
    installed = installed_packages()
    leftovers = []
    for section in data["sections"]:
        for entry in section["entries"]:
            if kind_of(section, entry) != "package" or entry["name"] in installed:
                continue
            for raw in entry.get("config", []):
                path = Path(raw).expanduser()
                if path.exists():
                    leftovers.append(path)
    print(f"Settings left by removed apps ({len(leftovers)}):")
    for path in leftovers:
        print(f"  {path}")
    dead_links = broken_skill_links()
    print(f"Agent skill links pointing at removed apps ({len(dead_links)}):")
    for link in dead_links:
        print(f"  {link} -> {os.readlink(link)}")
    print("Package cache: keep the newest copy of installed packages, drop the rest")
    if not confirm("\nClean up?", args.yes):
        print("Nothing changed.")
        return

    if orphans:
        privileged(["pacman", "-Rns", "--noconfirm", *orphans],
                   "Claude is removing packages nothing needs any more")
    for link in dead_links:
        link.unlink()
    if dead_links:
        print(f"Removed {len(dead_links)} broken agent skill links")
    if shutil.which("paccache"):
        privileged(["sh", "-c", "paccache -rk1 && paccache -ruk0"],
                   "Claude is trimming the pacman package cache")
    if args.purge_config and leftovers:
        stamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S%z")
        backup = STATE_DIR / f"backup-{stamp}"
        backup.mkdir(parents=True)
        for path in leftovers:
            shutil.move(str(path), backup / path.name)
        print(f"Moved {len(leftovers)} settings folders to {backup}")
    elif leftovers:
        print("Left the settings folders alone (pass --purge-config to move them out).")
    log(f"clean orphans={orphans} purge_config={args.purge_config}")


def broken_skill_links():
    """Skill links whose target is gone, such as an uninstalled app's skill."""
    found = []
    for folder in SKILL_DIRS:
        if folder.is_dir():
            found += [link for link in folder.iterdir() if link.is_symlink() and not link.exists()]
    return found


def log(message):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    with open(STATE_DIR / "log", "a") as handle:
        handle.write(f"{stamp} {message}\n")


def gum_pick(title, entries, ticked):
    """A gum checklist; returns the names left ticked, or None if cancelled."""
    labels = {}
    for entry in entries:
        note = f" - risk: {entry['risk']}" if entry.get("risk") else ""
        # gum splits --selected on commas, so labels must not hold any.
        label = f"{entry['name']}  ({entry['why']}{note})".replace(",", ";")
        labels[label] = entry["name"]
    cmd = ["gum", "choose", "--no-limit", "--height", str(min(len(entries) + 2, 20)),
           "--header", f"{title}: ticked = remove. Space toggles, Enter moves on.",
           "--selected", ",".join(label for label, name in labels.items() if name in ticked),
           *labels]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, text=True)
    if result.returncode != 0:
        return None
    return {labels[line] for line in result.stdout.splitlines() if line in labels}


def cmd_pick(args):
    if not sys.stdin.isatty() or not shutil.which("gum"):
        sys.exit("pick needs a terminal and gum. Use keep/unkeep, then apply.")
    data = load_list()
    keep, opt_in = load_keep(), load_names(REMOVE_FILE)
    for section in present(data):
        entries = section["entries"]
        ticked = {e["name"] for e in entries
                  if removing(section, e, args.tier, keep, opt_in)}
        title = f"{section['title']} (tier {section['tier']})"
        chosen = gum_pick(title, entries, ticked)
        if chosen is None:
            sys.exit("Cancelled; nothing changed.")
        for entry in entries:
            name = entry["name"].lower()
            keep.discard(name)
            opt_in.discard(name)
            by_tier = removing(section, entry, args.tier, set(), set())
            if entry["name"] in chosen and not by_tier:
                opt_in.add(name)
            elif entry["name"] not in chosen and by_tier:
                keep.add(name)
    save_keep(keep)
    save_names(REMOVE_FILE, opt_in)
    print(f"Saved your choices to {KEEP_FILE.parent}\n")
    cmd_apply(args)


def cmd_keep(args):
    save_keep(load_keep() | {name.lower() for name in args.names})
    print(f"Keeping: {', '.join(sorted(load_keep()))}")


def cmd_unkeep(args):
    save_keep(load_keep() - {name.lower() for name in args.names})
    print(f"Keeping: {', '.join(sorted(load_keep())) or 'nothing'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("list")
    p.add_argument("--markdown", action="store_true")
    p.set_defaults(func=cmd_list)
    for name, func in (("pick", cmd_pick), ("plan", cmd_plan), ("apply", cmd_apply)):
        p = sub.add_parser(name)
        p.add_argument("--tier", choices=TIERS, default="ultra")
        p.add_argument("--deps", action="store_true", help="describe each dependency too")
        p.add_argument("--yes", action="store_true")
        if name != "pick":
            p.add_argument("--only", nargs="+", metavar="NAME",
                           help="just these items, whatever their tier")
        p.set_defaults(func=func)
    p = sub.add_parser("clean")
    p.add_argument("--purge-config", action="store_true")
    p.add_argument("--yes", action="store_true")
    p.set_defaults(func=cmd_clean)
    p = sub.add_parser("ntp", help="choose the time server, once ntp-cloudflare is applied")
    p.add_argument("action", nargs="?", choices=["set", "reset"])
    p.add_argument("servers", nargs="*")
    p.add_argument("--no-check", action="store_true", help="set servers even if they don't answer")
    p.add_argument("--yes", action="store_true")
    p.set_defaults(func=cmd_ntp)
    for name, func in (("keep", cmd_keep), ("unkeep", cmd_unkeep)):
        p = sub.add_parser(name)
        p.add_argument("names", nargs="+")
        p.set_defaults(func=func)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
