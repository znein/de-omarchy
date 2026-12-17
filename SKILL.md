---
name: de-omarchy
description: Strip the default clutter from an Omarchy desktop and keep it gone: the web app launchers (YouTube, X, Google Maps, Netflix, WhatsApp, Discord, ChatGPT and more), Game Vibes, the preinstalled apps (LibreOffice, Obsidian, Pinta, Aether, cliamp and Omarchy's own apps), extra base packages (Superwhisper, local AI, Pi, Herdr, Fcitx5, CJK fonts, Docker, Podman, printing, live backgrounds) and Google Chrome, and move Omarchy's server lookups to Cloudflare (the ping.omacom.io connection check, ntp.omarchy.org time sync, the speed.omarchy.org speed test; flags the geo.omarchy.org weather lookup), with an audit command and a network-panel info button that show where each feature goes and flag changes after an update. Then clean orphaned packages, the pacman cache and leftover settings. Use when asked to debloat, declutter or de-omarchy Omarchy, remove its default apps or web apps, stop it phoning home, check what it contacts after an update, or when given this repo's link.
---

# Omarchy debloat

Removes what Omarchy installs by default that most people never asked for, and
cleans up after it. Everything is driven by one list, [`debloat.json`](debloat.json),
shown readably in [`REMOVAL-LIST.md`](REMOVAL-LIST.md). One script,
`scripts/debloat.py` (Python 3 standard library only), does the work.

## Getting the skill

When a user points you at this repository, clone it and run the script from
the clone; no install step:

```bash
git clone <repo-url> ~/.local/share/de-omarchy
cd ~/.local/share/de-omarchy
```

To have it as a Claude Code skill on every session, link the clone in:
`ln -s ~/.local/share/de-omarchy ~/.claude/skills/de-omarchy`.

## Rules

- **Never edit `/usr/share/omarchy/`.** It belongs to the `omarchy` package and
  an update overwrites it. Commands shipped there (like
  `omarchy-games-vibes-launch`) stay; removing their launcher is what hides them.
- **Always show the plan first** and get the user's go-ahead on the exact list,
  including every `RISK` line. Removing packages is reversible
  (`omarchy pkg add <name>`) but costs a download, and settings may be lost.
- Package removal needs root. In a terminal the script uses `sudo`; run by an
  agent (no terminal) it uses `pkexec` with a reason in the dialog, so the user
  sees one password prompt per step.
- Never remove anything in the list's `never` section. Each one looks optional
  but something in Omarchy uses it.
- `google-chrome` is listed but kept unless picked. Before removing it, set
  another default browser (`omarchy default browser firefox`, which installs
  Firefox if needed), or links and web apps stop opening. The script refuses to
  remove it while it is still the default.
- Writing the connection-check override needs root, like package removal.
- Keep the bar widgets unless the user asks to remove them: stop the lookups
  behind them instead. When the plan lists `weather-location` under "To fix by
  hand", ask the user for a town or postcode and run
  `omarchy weather location --set "<place>"` (add `lat,lon` for an exact spot).
  Never set it to a place you guessed.
- Before removing anything in the `max` or `ultra` tier, check whether the user uses it.
  For example, see if the program is running (`pgrep -a superwhisper`,
  `pgrep -a fcitx5`), has containers (`docker ps -a`), or has typed input
  methods beyond `keyboard-*` in `~/.config/fcitx5/profile`. Put anything they
  use on the keep list.

## Steps

### Tiers

| Tier | Removes |
| --- | --- |
| `lite` | Web app and launcher shortcuts only; no packages |
| `standard` | Lite, plus the apps Omarchy itself calls preinstalls (LibreOffice, Obsidian, Pinta, Omarchy's own apps…), and moving lookups off Omarchy's servers: the connection check to cp.cloudflare.com, the speed test to speed.cloudflare.com, and a pinned weather location. The bar widgets stay unless picked |
| `max` | Standard, plus AI and agent tools (Superwhisper, local AI, Pi, Herdr…) and desktop extras (live backgrounds…) |
| `ultra` | The whole list (the default): Max, plus input methods and CJK fonts, Docker and Podman, printing, LocalSend and QR capture, and small utilities |

Each section of `debloat.json` belongs to one tier. Offer the user a tier as a
starting point, then let them change individual items. `REMOVAL-LIST.md` shows
every item by section.

The user decides item by item. Never remove a whole tier without showing what is
in it.

**When the user is at a terminal**, the quickest way is the picker:

```bash
scripts/debloat.py pick                  # everything starts ticked (ultra)
scripts/debloat.py pick --tier standard  # only lite + standard start ticked
```

It shows one `gum` checklist per section, every section of the list, each
labelled with its tier. Only what is on the machine appears. The tier decides
what starts ticked, and the user can tick or untick anything. Unticking an item
puts it on the keep list. Ticking one from a higher tier puts it on the remove
list. Then it shows the plan and asks before applying. Choices are saved, so a
re-run starts from them.

**When you (the agent) drive it**, do the same in chat. The picker needs a
terminal, so:

1. Run `scripts/debloat.py plan` and group what it lists by section (the
   sections are in `debloat.json` and `REMOVAL-LIST.md`).
2. Show one section at a time as a short numbered list: name, what it is,
   and the risk if there is one. Ask which to keep.
3. Record the answers with `keep` / `unkeep`, then show the final plan
   before applying.

Step by step:

1. **Show the list and plan:**

   ```bash
   scripts/debloat.py plan                  # tier ultra (default): everything
   scripts/debloat.py plan --tier max
   scripts/debloat.py plan --tier standard
   scripts/debloat.py plan --tier lite
   scripts/debloat.py plan --deps           # also describe every dependency
   ```

   The plan lists only what is on this machine. It also prints the
   dependencies pacman would remove along with them, using `pacman --print`,
   which doubles as a check that the removal won't be refused.

2. **Protect what the user wants to keep**, then re-run `plan`:

   ```bash
   scripts/debloat.py keep superwhisper-bin docker Discord
   scripts/debloat.py unkeep Discord
   ```

   The keep list is `~/.config/omarchy-debloat/keep`, one package or launcher
   name per line, case-insensitive. Items the list keeps by default (Activity
   Monitor) are removed only when named in `~/.config/omarchy-debloat/remove`,
   which `pick` writes when one is ticked.

3. **Apply** once the user agrees:

   ```bash
   scripts/debloat.py apply --tier ultra --yes
   scripts/debloat.py apply --only connectivity-check speedtest-cloudflare --yes
   ```

   `--only` (also on `plan`) applies just the named items, whatever their
   tier, and never sets Omarchy's opt-out marker. Use it to try one item first.

   In order, this:
   - deletes the launcher files and their icons
   - takes any widgets the user picked off the bar in
     `~/.config/omarchy/shell.json` (it reloads on save; the old file is copied
     to `~/.local/state/omarchy-debloat/shell.json.<timestamp>` first). The
     widgets are kept unless picked
   - writes `/etc/NetworkManager/conf.d/zz-omarchy-debloat-connectivity.conf`,
     which points NetworkManager's connection check at `http://cp.cloudflare.com/`
     (it answers 204 with an empty body, as `ping.omacom.io` does, so captive
     portals are still detected), and reloads NetworkManager. Files there are
     read in alphabetical order and the last one wins, so the name starts with
     `zz-` to come after Omarchy's `omarchy-connectivity.conf`, which sets `uri`.
     Check it live with `busctl get-property org.freedesktop.NetworkManager
     /org/freedesktop/NetworkManager org.freedesktop.NetworkManager
     ConnectivityCheckUri`
   - installs `scripts/speedtest-cloudflare.py` as
     `~/.local/bin/omarchy-debloat-speedtest` and writes
     `~/.config/uwsm/env.d/50-omarchy-debloat-speedtest`, which sets
     `OMARCHY_SPEEDTEST_BINARY`. `omarchy-network-speedtest` runs whatever that
     names, so the panel's speed test goes to `speed.cloudflare.com` from the
     next login. The client prints what Omarchy's does (Mbps four times a
     second, the final rate last, or `--json`) and measured within 1% of it in
     both directions. Omarchy's own client accepts `OMARCHY_SPEEDTEST_URL`, but
     its `/latency`, `/down` and `/upload` endpoints exist only on Omarchy's
     server, so the client is replaced instead
   - unpins removed apps from the dock
   - creates `~/.local/state/omarchy/preinstalls-removed`, Omarchy's own
     opt-out marker, but only when none of Omarchy's preinstalls will be left.
     The marker turns off every preinstall's hotkeys and stops migrations
     re-adding them, so a kept app would lose its hotkey
   - removes the packages with `pacman -Rns`

   Without `--yes` the script asks in the terminal.

4. **Clean up:**

   ```bash
   scripts/debloat.py clean --purge-config --yes
   ```

   This removes orphaned packages, deletes broken agent skill links (apps like
   Superwhisper link a skill into `~/.claude/skills` and other agents' folders, and
   `pacman -R` leaves the link behind), and trims the pacman cache (keeping the
   newest copy of installed packages, deleting cached copies of removed ones).
   With `--purge-config`, it moves the settings folders of removed apps into
   `~/.local/state/omarchy-debloat/backup-<timestamp>/` instead of deleting
   them.

5. **Report** what went and how much space it freed (`df -h /` before and
   after), and mention anything kept.

Every apply and clean is logged to `~/.local/state/omarchy-debloat/log`.

## After an Omarchy update

The opt-out marker keeps Omarchy from re-adding the preinstalls, but a new
release can ship new launchers or packages. After `omarchy update`, run
`scripts/debloat.py plan` again. Anything new it finds that should go belongs
in `debloat.json`, so update the list there.

Then run `omarchy-debloat-netaudit` (installed by the `network-audit` item). It
reads the live system and prints where each network feature goes: connection
check, time sync, speed test, ping, captive-portal button, weather location,
package mirrors, update check and diagnostics upload. It flags `OMARCHY` for
anything that goes to Omarchy on its own and `NEW` for an Omarchy host that
appeared in Omarchy's code since the last accepted list
(`~/.local/state/omarchy-debloat/omarchy-hosts`). Look at each new host
(`grep -rn <host> /usr/share/omarchy`) and tell the user what it is before
running `omarchy-debloat-netaudit --accept`. It exits 1 while anything is
flagged; `--tsv` gives the same in tab-separated lines.

### The info button in the network panel

`scripts/network-info.py install` shows the same audit inside the network
panel, behind an info button left of the Wi-Fi QR code. The button turns the
urgent color while anything is flagged. It is a clone of Omarchy's panel
(`omarchy plugin clone omarchy.network`, as `<user>.network`) with the button
added by exact-text anchors. Each install copies Omarchy's current panel fresh
and patches it again, so run it after an update that changes the panel: the
audit's "Network panel patch" line says when. If Omarchy moves the lines the
patch hooks onto, install stops with nothing changed, and the anchors in
`scripts/network-info.py` need updating.

After installing, restart the shell (`omarchy restart shell`, which briefly
blinks the bar). The running shell caches the panel it loaded first, and saving
the clone does not replace it. `network-info.py status` checks the clone
against Omarchy's panel; `network-info.py remove` puts Omarchy's own panel back.

#### The Captive portal button

The clone also moves the panel's "Captive portal" button off Omarchy. It
opened `http://ping.omacom.io/nm-check.txt`. On a network with a sign-in page
the portal catches any plain HTTP request and shows its page, so the address
only has to answer over HTTP. Install sets Cloudflare's
`http://cp.cloudflare.com/`, the address the `connectivity-check` item gives
NetworkManager, unless the user saved their own:

```bash
scripts/network-info.py portal                          # the address it opens now
scripts/network-info.py portal set http://example.com/  # the user's own
scripts/network-info.py portal reset                    # back to Cloudflare
```

Ask the user for the address; never guess one. `set` accepts only plain
`http://` addresses without a port (a portal can't answer `https` with its
sign-in page without a certificate error), checks the address answers and
changes nothing if it doesn't (`--no-check` skips that). The choice is kept in
`~/.config/omarchy-debloat/captive-portal`, so every later install keeps it.
Restart the shell afterwards. `network-info.py remove` puts Omarchy's address
back with Omarchy's panel.

The sign-in window works with any Chromium-based default browser (Brave,
Chromium, Edge, Vivaldi, Helium), not only Chrome, so removing Chrome doesn't
break it. Omarchy's own window rule and the close at the end of
`omarchy-network-captive-portal` match only Chrome's window names
(`chrome-<host>__…`); Brave's are `brave-<host>__…`. So install also:

- installs `scripts/captive-portal.sh` as
  `~/.local/bin/omarchy-debloat-captive-portal`, which the button runs. It runs
  Omarchy's script unchanged, then, once the connection is fully online, closes
  the sign-in window whatever browser opened it
- writes `~/.config/hypr/omarchy-debloat.lua`, a copy of Omarchy's
  floating-window rule matching `^.+-<host>__` (any browser), and adds one line
  to `~/.config/hypr/hyprland.lua` that loads it with `pcall`, so a missing
  file can't break the config. `hyprland.lua` is backed up to
  `~/.local/state/omarchy-debloat/` first. `portal set` and `reset` rewrite the
  rule for the new host

## Network lookups the script doesn't change

Tell the user about these, but change them only if they ask:

- **Package mirrors.** `/etc/pacman.d/mirrorlist` points at
  `stable-mirror.omarchy.org`, and the `[omarchy]` repository in
  `/etc/pacman.conf` at `pkgs.omarchy.org`, so Omarchy sees your IP address and
  which packages you download. The `[omarchy]` repo has to stay: it is the only
  source of Omarchy's own packages. The stable mirror is Omarchy's tested
  snapshot of Arch, so moving to live Arch mirrors can pull packages ahead of
  what Omarchy has tested. An `omarchy update` may also put the mirror list back.
- **Time sync** goes to `ntp.omarchy.org` unless the `ntp-cloudflare` item
  moved it. Omarchy sets it as a fallback list
  (`/usr/lib/systemd/timesyncd.conf.d/10-omarchy.conf`), and `NTP=` in
  `/etc/systemd/timesyncd.conf.d/` comes before it. Check with
  `timedatectl show-timesync --property=ServerName`.

  **Unlocked after the move: your own time server.** Once `ntp-cloudflare` is
  applied, `scripts/debloat.py ntp` shows the server, and
  `scripts/debloat.py ntp set <server> [<server>...]` switches to the user's
  own (an internal NTP server, say), with `time.cloudflare.com` kept as the
  fallback. Ask the user for the server; never guess one. `set` accepts only
  host names and IP addresses, asks each server for the time first and
  changes nothing if none answers on UDP port 123 (`--no-check` skips that,
  for a server that is not reachable yet). `scripts/debloat.py ntp reset`
  goes back to Cloudflare. Before the move, `ntp` refuses and says how to
  unlock it. The `ntp-cloudflare` item counts any file of ours as done, so a
  later `apply` never puts Cloudflare back over the user's choice.
- **Diagnostics upload.** `logs.omarchy.org` only receives a debug log when the
  user uploads one. `radio.omarchy.org` is cliamp's welcome track, gone with
  cliamp.
- **Bar widgets, checked one by one.** The network panel's ping goes to your
  router and `1.1.1.1` (Cloudflare), not Omarchy. Its speed test goes to
  `speed.omarchy.org` when clicked, unless `speedtest-cloudflare` moved it. The
  panel's "Captive portal" button opens `http://ping.omacom.io/nm-check.txt`
  when clicked, unless the patched panel moved it (see "The Captive portal
  button" above). Weather goes to `wttr.in` and `api.open-meteo.com`, and to
  `geo.omarchy.org` only while no location is set (the `weather-location`
  check). The update widget runs `checkupdates` every 6 hours against the
  same servers `omarchy update` uses.
- **Time-zone clocks widget** (`omarchy.elsewhen`). It fetches GitHub avatars
  from `api.github.com` only for people added to it; plain cities fetch nothing.
- **Telemetry.** There is none to remove: no analytics, crash reporting or usage
  pings, and Omarchy's browser policy already turns off Chrome's usage reports.
  Check again after an update with
  `grep -rniE 'telemetry|analytics|posthog|sentry' /usr/share/omarchy` and by
  listing hosts: `grep -rhoE 'https?://[a-z0-9.-]+' /usr/share/omarchy/{bin,shell,default} | sort | uniq -c | sort -rn`.

## Undo

- Launchers: `omarchy refresh applications` restores every default launcher,
  so delete again the ones you don't want.
- Preinstalls: `omarchy install preinstalls` reinstalls them and removes the
  marker.
- One package: `omarchy pkg add <name>`.
- Bar widgets: `omarchy bar put omarchy.weather` (or `omarchy.system-update`),
  or copy a `shell.json.<timestamp>` backup from `~/.local/state/omarchy-debloat/`
  back over `~/.config/omarchy/shell.json`.
- Connection check: `sudo rm /etc/NetworkManager/conf.d/zz-omarchy-debloat-connectivity.conf && sudo nmcli general reload conf`.
- Speed test: `rm ~/.config/uwsm/env.d/50-omarchy-debloat-speedtest ~/.local/bin/omarchy-debloat-speedtest`, then log in again.
- Time sync: `scripts/debloat.py ntp reset` goes from your own server back to
  Cloudflare; `sudo rm /etc/systemd/timesyncd.conf.d/zz-omarchy-debloat.conf && sudo systemctl restart systemd-timesyncd`
  goes back to Omarchy's.
- Network panel info button: `scripts/network-info.py remove`, then `omarchy restart shell`.
- Captive portal button: `scripts/network-info.py portal reset` goes from your
  own address back to Cloudflare; `network-info.py remove` goes back to Omarchy's,
  and also deletes the wrapper, the window rule and its line in `hyprland.lua`.
- Network audit: `rm ~/.local/bin/omarchy-debloat-netaudit`.
- Settings moved by `clean --purge-config`: move them back from the backup folder.

## Changing the list

Edit `debloat.json`. Each entry has `name`, `why`, and optionally `risk`,
`config` (settings paths for `clean`) and `"default": false` (listed but kept
unless removed by hand). An entry is the kind its section says, unless it sets
`kind` itself:

- `launcher`: `name` is the file name in `~/.local/share/applications/` without `.desktop`
- `package`: `name` is the pacman package
- `widget`: `name` is the bar widget id in `~/.config/omarchy/shell.json`
- `file`: a root-owned config file to write. With `done_if`, a file at `path`
  holding that text counts as done even when its content differs, so a choice
  made afterwards sticks. `path` is where, `content` what,
  `when` a file that must exist for it to apply (what it overrides), and
  `reload` an optional command run as root afterwards
- `userfile`: files to put in the home folder. `files` lists each one's
  `path` with either `source` (a file in this repo) or `content`, and an
  optional octal `mode`. It applies while any of them is missing or differs, and
  `note` is printed afterwards
- `check`: something only the user can settle. `test` is a bash command that
  succeeds when there is something to fix, and `fix` says what to do. `plan`
  lists it under "To fix by hand"; `apply` never acts on it

Then regenerate the readable list:

```bash
scripts/debloat.py list --markdown > REMOVAL-LIST.md
```

To see what a fresh install ships, read `$OMARCHY_PATH/install/omarchy-base.packages`,
`$OMARCHY_PATH/applications/` and `$OMARCHY_PATH/default/regions/*/applications`.
To see what Omarchy itself treats as preinstalls, read
`$(which omarchy-remove-preinstalls)`.
