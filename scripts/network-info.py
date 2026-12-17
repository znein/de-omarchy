#!/usr/bin/env python3
"""Add an info button to Omarchy's network panel showing where network features go.

  network-info.py install   clone the network panel (first time) or refresh the
                            clone from Omarchy's current panel, then add the
                            button. Run it again after an Omarchy update that
                            changes the panel; omarchy-debloat-netaudit says when.
  network-info.py status    whether the clone is built on Omarchy's current panel
  network-info.py remove    remove the clone; Omarchy's own panel comes back
  network-info.py portal    the address the Captive portal button opens
  network-info.py portal set <url> [--no-check]
                            open your own plain-HTTP address instead of Cloudflare's
  network-info.py portal reset
                            back to Cloudflare's http://cp.cloudflare.com/

The button sits left of the Wi-Fi QR code button. It opens a list read from
omarchy-debloat-netaudit (install that with debloat.py's network-audit item),
and turns the urgent color when something goes to Omarchy on its own.

Omarchy's panel is copied fresh on every install, so the clone never drifts
from upstream by more than this patch. When Omarchy changes the lines the patch
hooks onto, install stops with nothing changed.

The clone also points the panel's Captive portal button away from Omarchy's
http://ping.omacom.io/nm-check.txt. On a network with a sign-in page, the
portal catches any plain HTTP request and shows that page instead, so any
address that answers over HTTP works. The default is Cloudflare's
http://cp.cloudflare.com/, the address the connectivity-check item gives
NetworkManager. `portal set` saves your own in
~/.config/omarchy-debloat/captive-portal, and every install uses it.

Omarchy's sign-in window rule and the script that closes the window once you
are online both expect Chrome (a window class starting chrome-). So the button
runs omarchy-debloat-captive-portal, which runs Omarchy's script and then
closes the window whatever Chromium-based browser opened it, and
~/.config/hypr/omarchy-debloat.lua floats and centers it the way Omarchy's
rule does, for any browser. hyprland.lua loads that file with one guarded line.
"""

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "network-info"
OMARCHY_PATH = Path(os.environ.get("OMARCHY_PATH") or "/usr/share/omarchy")
SOURCE = OMARCHY_PATH / "shell/plugins/panels/network"
CONFIG_HOME = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
USER = os.environ.get("USER") or subprocess.run(["id", "-un"], capture_output=True, text=True).stdout.strip()
CLONE_ID = f"{USER}.network"
CLONE = CONFIG_HOME / "omarchy/plugins" / CLONE_ID
STAMP = CLONE / ".debloat-source"
STATE_DIR = Path.home() / ".local/state/omarchy-debloat"
SOURCE_FILES = ["Panel.qml", "Model.js"]
PORTAL_FILE = CONFIG_HOME / "omarchy-debloat/captive-portal"
PORTAL_DEFAULT = "http://cp.cloudflare.com/"
# Plain HTTP only: a portal can't answer an https request with its sign-in
# page without a certificate error. No quotes or backslashes: it goes into a JS string.
# No port either: the browser names the window after the host, which the
# window rule and the close match on.
PORTAL_URL = re.compile(r"http://[A-Za-z0-9.-]+(/[A-Za-z0-9._~/%?=&+-]*)?")
PORTAL_LINE = re.compile(r'^(var captivePortalUrl = )"[^"\n]*"$', re.MULTILINE)

WRAPPER = Path.home() / ".local/bin/omarchy-debloat-captive-portal"
HYPR_DIR = CONFIG_HOME / "hypr"
HYPR_RULES = HYPR_DIR / "omarchy-debloat.lua"
HYPR_MAIN = HYPR_DIR / "hyprland.lua"
HYPR_LOAD = ('-- omarchy-debloat: the captive-portal sign-in window rule (network-info.py).\n'
             'pcall(require, "hypr.omarchy-debloat")\n')
PORTAL_EXEC_ANCHOR = 'Quickshell.execDetached(["omarchy-network-captive-portal", Model.captivePortalUrl])'
PORTAL_EXEC = ('Quickshell.execDetached([Quickshell.env("HOME") + "/.local/bin/omarchy-debloat-captive-portal", '
               'Model.captivePortalUrl])')

PROPERTIES = """
  // omarchy-debloat: the info button beside the QR code and the list it opens.
  property bool debloatAuditOpen: false
  property bool debloatAuditFlagged: false  // set by DebloatAudit, which loads with the panel's content
  Commons.Translations { id: debloatStrings; directory: Qt.resolvedUrl("i18n") }
"""

BUTTON = """          // omarchy-debloat: where network features go.
          PanelActionButton {
            id: debloatInfoAction
            iconText: "\\u{F02FD}"
            tooltipText: debloatStrings.t("info.tooltip")
            foreground: root.debloatAuditFlagged ? root.bar.urgent : root.bar.foreground
            fontFamily: root.bar.fontFamily
            fontSize: Style.font.subtitle * 1.5
            Layout.alignment: Qt.AlignVCenter
            onClicked: root.debloatAuditOpen = !root.debloatAuditOpen
          }

"""

SECTION = """
      // omarchy-debloat: the list behind the info button.
      DebloatAudit {
        id: debloatAudit
        width: parent.width
        visible: root.debloatAuditOpen
        open: root.debloatAuditOpen
        bar: root.bar
        strings: debloatStrings
        onFlaggedChanged: root.debloatAuditFlagged = flagged
      }
"""

PROPERTY_ANCHOR = "  property var info: ({})"
BUTTON_ANCHOR = "          PanelActionButton {\n            id: qrAction\n"
HERO_ANCHOR = "      // ---------- Hero: network icon · SSID + state · actions ----------\n      Item {\n"


def source_hash():
    digest = hashlib.sha256()
    for name in SOURCE_FILES:
        digest.update((SOURCE / name).read_bytes())
    return digest.hexdigest()


def once(text, anchor, what):
    count = text.count(anchor)
    if count != 1:
        sys.exit(f"Omarchy changed the network panel ({what}: found {count} times, expected 1). "
                 "Nothing was changed; the patch in scripts/network-info.py needs updating.")
    return text.index(anchor)


def patch(panel):
    """Omarchy's Panel.qml with the button, the list and their state added."""
    at = once(panel, PROPERTY_ANCHOR, "the info property")
    line_end = panel.index("\n", at) + 1
    panel = panel[:line_end] + PROPERTIES + panel[line_end:]

    at = once(panel, BUTTON_ANCHOR, "the QR code button")
    panel = panel[:at] + BUTTON + panel[at:]

    # The hero row is the Item right after its comment; it ends at the first
    # line closing at the same indent.
    at = once(panel, HERO_ANCHOR, "the hero row") + len(HERO_ANCHOR)
    end = panel.find("\n      }\n", at)
    if end == -1:
        sys.exit("Omarchy changed the network panel (the hero row's end). Nothing was changed.")
    end += len("\n      }\n")
    panel = panel[:end] + SECTION + panel[end:]

    at = once(panel, PORTAL_EXEC_ANCHOR, "the Captive portal button's command")
    return panel[:at] + PORTAL_EXEC + panel[at + len(PORTAL_EXEC_ANCHOR):]


def portal_url():
    """The address the button should open: the user's own, else Cloudflare's."""
    try:
        saved = PORTAL_FILE.read_text().strip()
    except FileNotFoundError:
        return PORTAL_DEFAULT
    if not PORTAL_URL.fullmatch(saved):
        sys.exit(f"{PORTAL_FILE} holds {saved!r}, which is not a plain http:// address. "
                 "Fix it with: network-info.py portal set <url>, or portal reset.")
    return saved


def window_rule(url):
    """Lua for ~/.config/hypr/omarchy-debloat.lua: Omarchy's sign-in window rule, for any browser."""
    host = url.split("://", 1)[1].split("/", 1)[0]
    pattern = "^.+-" + host.replace(".", "[.]") + "__.*$"
    return f"""-- Written by omarchy-debloat (scripts/network-info.py); rewritten on every
-- install and portal set/reset, so change the address with those, not here.
-- The Captive portal button's sign-in window: small, floating and centered,
-- as Omarchy's captive-portal rule does for Chrome, but for whatever
-- Chromium-based browser opens it ({url}).
local captive_portal = "{pattern}"
o.window(captive_portal, {{ tag = "-chromium-based-browser" }})
o.window(captive_portal, {{ float = true, center = true, size = {{ 900, 760 }} }})
"""


def reload_hyprland():
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") and shutil.which("hyprctl"):
        subprocess.run(["hyprctl", "reload"], capture_output=True)


def install_window_rule(url):
    """Write the rule and make hyprland.lua load it. Returns False if there is no hyprland.lua."""
    if not HYPR_MAIN.exists():
        print(f"No {HYPR_MAIN}, so the sign-in window won't float; the button still works.")
        return False
    HYPR_RULES.write_text(window_rule(url))
    main = HYPR_MAIN.read_text()
    if HYPR_LOAD not in main:
        stamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S%z")
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy2(HYPR_MAIN, STATE_DIR / f"hyprland.lua.{stamp}")
        HYPR_MAIN.write_text(main + ("" if main.endswith("\n") else "\n") + "\n" + HYPR_LOAD)
        print(f"{HYPR_MAIN} now loads {HYPR_RULES.name} (backup in {STATE_DIR}).")
    reload_hyprland()
    return True


def remove_window_rule():
    if HYPR_MAIN.exists():
        main = HYPR_MAIN.read_text()
        if HYPR_LOAD in main:
            HYPR_MAIN.write_text(main.replace("\n" + HYPR_LOAD, "").replace(HYPR_LOAD, ""))
    HYPR_RULES.unlink(missing_ok=True)
    WRAPPER.unlink(missing_ok=True)
    reload_hyprland()


def install_wrapper():
    WRAPPER.parent.mkdir(parents=True, exist_ok=True)
    WRAPPER.write_text((ROOT / "captive-portal.sh").read_text())
    WRAPPER.chmod(0o755)


def patch_model(model, url):
    """Omarchy's Model.js with the Captive portal button opening url."""
    model, count = PORTAL_LINE.subn(lambda m: f'{m.group(1)}"{url}"', model)
    if count != 1:
        sys.exit(f"Omarchy changed the network panel (the captive-portal address: found {count} "
                 "times, expected 1). Nothing was changed; the patch in scripts/network-info.py "
                 "needs updating.")
    return model


def cmd_install(_args):
    if not (ASSETS / "DebloatAudit.qml").exists():
        sys.exit(f"Missing {ASSETS}/DebloatAudit.qml; run this from the omarchy-debloat checkout.")
    # Both fail before anything changes.
    patched = patch((SOURCE / "Panel.qml").read_text())
    model = patch_model((SOURCE / "Model.js").read_text(), portal_url())

    if CLONE.exists():
        stamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S%z")
        backup = STATE_DIR / f"network-panel-{stamp}"
        n = 1
        while backup.exists():  # two installs within one second
            n += 1
            backup = STATE_DIR / f"network-panel-{stamp}-{n}"
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(CLONE, backup)
        print(f"Backed up the current clone to {backup}")
    else:
        result = subprocess.run(["omarchy", "plugin", "clone", "omarchy.network"])
        if result.returncode != 0 or not CLONE.exists():
            sys.exit("omarchy plugin clone omarchy.network failed; nothing else was changed.")

    (CLONE / "Model.js").write_text(model)
    install_wrapper()
    install_window_rule(portal_url())
    (CLONE / "DebloatAudit.qml").write_text((ASSETS / "DebloatAudit.qml").read_text())
    (CLONE / "i18n").mkdir(exist_ok=True)
    for catalog in (ASSETS / "i18n").glob("*.json"):
        (CLONE / "i18n" / catalog.name).write_text(catalog.read_text())
    # Panel.qml last: saving it reloads the plugin with everything in place.
    (CLONE / "Panel.qml").write_text(patched)
    STAMP.write_text(source_hash() + "\n")
    print(f"Added the info button to {CLONE_ID} (left of the QR code in the network panel).")
    print(f"The Captive portal button opens {portal_url()}.")
    if not shutil.which("omarchy-debloat-netaudit") and \
            not (Path.home() / ".local/bin/omarchy-debloat-netaudit").exists():
        print("Install the audit it shows: scripts/debloat.py apply --only network-audit --yes")


def cmd_status(_args):
    if not STAMP.exists():
        print(f"Not installed ({CLONE} has no omarchy-debloat patch).")
        return 1
    if STAMP.read_text().strip() == source_hash():
        print("Up to date: built on Omarchy's current network panel.")
        return 0
    print("Out of date: Omarchy updated its network panel. Run: network-info.py install")
    return 1


def answers(url):
    """Whether url answers over HTTP at all (any status)."""
    try:
        with urlopen(Request(url, headers={"User-Agent": "omarchy-debloat"}), timeout=5):
            return True
    except HTTPError:
        return True  # it answered, just not with 2xx
    except (URLError, OSError, ValueError):
        return False


def apply_portal(url):
    """Put url into the installed clone, if there is one."""
    model_path = CLONE / "Model.js"
    if not STAMP.exists() or not model_path.exists():
        print("The network panel patch isn't installed yet; network-info.py install will use it.")
        return
    model_path.write_text(patch_model(model_path.read_text(), url))
    install_window_rule(url)
    print(f"The Captive portal button now opens {url}.")
    print("Restart the shell to load it: omarchy restart shell (the bar blinks briefly).")


def cmd_portal(args):
    if args.action is None:
        source = "your own" if PORTAL_FILE.exists() else "Cloudflare, the default"
        print(f"{portal_url()}  ({source})")
        if not STAMP.exists():
            print("Not in use yet: the network panel patch isn't installed (network-info.py install).")
        return 0
    if args.action == "reset":
        if args.url:
            sys.exit("portal reset takes no address.")
        PORTAL_FILE.unlink(missing_ok=True)
        apply_portal(PORTAL_DEFAULT)
        return 0
    if not args.url:
        sys.exit("Usage: network-info.py portal set <url> [--no-check]")
    url = args.url.strip()
    if not PORTAL_URL.fullmatch(url):
        sys.exit(f"{url!r} isn't a plain http:// address without a port (no https: a portal "
                 "can't show its sign-in page in answer to one). Example: http://example.com/")
    if not args.no_check and not answers(url):
        sys.exit(f"{url} didn't answer over HTTP within 5 seconds, so nothing was changed. "
                 "Use --no-check for an address that isn't reachable yet.")
    PORTAL_FILE.parent.mkdir(parents=True, exist_ok=True)
    PORTAL_FILE.write_text(url + "\n")
    print(f"Saved {url} in {PORTAL_FILE}.")
    apply_portal(url)
    return 0


def cmd_remove(_args):
    remove_window_rule()
    if not CLONE.exists():
        print("Nothing to remove.")
        return 0
    return subprocess.run(["omarchy", "plugin", "remove", CLONE_ID, "--yes"]).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name, func in (("install", cmd_install), ("status", cmd_status), ("remove", cmd_remove)):
        sub.add_parser(name).set_defaults(func=func)
    portal = sub.add_parser("portal", help="show or change the Captive portal button's address")
    portal.add_argument("action", nargs="?", choices=("set", "reset"))
    portal.add_argument("url", nargs="?")
    portal.add_argument("--no-check", action="store_true",
                        help="save an address even if it doesn't answer yet")
    portal.set_defaults(func=cmd_portal)
    args = parser.parse_args()
    sys.exit(args.func(args) or 0)


if __name__ == "__main__":
    main()
