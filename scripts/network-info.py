#!/usr/bin/env python3
"""Add an info button to Omarchy's network panel showing where network features go.

  network-info.py install   clone the network panel (first time) or refresh the
                            clone from Omarchy's current panel, then add the
                            button. Run it again after an Omarchy update that
                            changes the panel; omarchy-debloat-netaudit says when.
  network-info.py status    whether the clone is built on Omarchy's current panel
  network-info.py remove    remove the clone; Omarchy's own panel comes back

The button sits left of the Wi-Fi QR code button. It opens a list read from
omarchy-debloat-netaudit (install that with debloat.py's network-audit item),
and turns the urgent color when something goes to Omarchy on its own.

Omarchy's panel is copied fresh on every install, so the clone never drifts
from upstream by more than this patch. When Omarchy changes the lines the patch
hooks onto, install stops with nothing changed.
"""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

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
    return panel[:end] + SECTION + panel[end:]


def cmd_install(_args):
    if not (ASSETS / "DebloatAudit.qml").exists():
        sys.exit(f"Missing {ASSETS}/DebloatAudit.qml; run this from the omarchy-debloat checkout.")
    patched = patch((SOURCE / "Panel.qml").read_text())  # fails before anything changes

    if CLONE.exists():
        stamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S%z")
        backup = STATE_DIR / f"network-panel-{stamp}"
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(CLONE, backup)
        print(f"Backed up the current clone to {backup}")
    else:
        result = subprocess.run(["omarchy", "plugin", "clone", "omarchy.network"])
        if result.returncode != 0 or not CLONE.exists():
            sys.exit("omarchy plugin clone omarchy.network failed; nothing else was changed.")

    shutil.copy2(SOURCE / "Model.js", CLONE / "Model.js")
    (CLONE / "DebloatAudit.qml").write_text((ASSETS / "DebloatAudit.qml").read_text())
    (CLONE / "i18n").mkdir(exist_ok=True)
    for catalog in (ASSETS / "i18n").glob("*.json"):
        (CLONE / "i18n" / catalog.name).write_text(catalog.read_text())
    # Panel.qml last: saving it reloads the plugin with everything in place.
    (CLONE / "Panel.qml").write_text(patched)
    STAMP.write_text(source_hash() + "\n")
    print(f"Added the info button to {CLONE_ID} (left of the QR code in the network panel).")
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


def cmd_remove(_args):
    if not CLONE.exists():
        print("Nothing to remove.")
        return 0
    return subprocess.run(["omarchy", "plugin", "remove", CLONE_ID, "--yes"]).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name, func in (("install", cmd_install), ("status", cmd_status), ("remove", cmd_remove)):
        sub.add_parser(name).set_defaults(func=func)
    args = parser.parse_args()
    sys.exit(args.func(args) or 0)


if __name__ == "__main__":
    main()
