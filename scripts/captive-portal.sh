#!/bin/bash
# omarchy-debloat-captive-portal <url>: what the patched network panel's
# Captive portal button runs (network-info.py installs it).
#
# Omarchy's omarchy-network-captive-portal opens the sign-in window, pauses a
# Tailscale exit node and waits until the internet is reachable. It then closes
# the window only if its class starts with chrome-, so a sign-in window opened
# by Brave, Chromium, Edge or another Chromium-based default browser stays
# open. This runs Omarchy's script unchanged, then closes that window whatever
# browser opened it, but only once the connection is fully online: a second
# click, which Omarchy's script answers by reopening the window and returning
# at once, leaves it open.

set -uo pipefail

url=${1:?Usage: omarchy-debloat-captive-portal <url>}

omarchy-network-captive-portal "$url" || exit

# nmcli translates its answer, so read it in the C locale.
[[ $(LC_ALL=C timeout 5 nmcli networking connectivity check 2>/dev/null) == full ]] || exit 0

host=${url#*://}
host=${host%%/*}
# Chromium-based browsers name an app window <browser>-<host>__<path>-<profile>.
class="^.+-${host//./[.]}__.*$"
hyprctl clients -j | jq -e --arg class "$class" 'any(.[]; .class | test($class))' >/dev/null &&
  hyprctl dispatch "hl.dsp.window.close({ window = \"class:$class\" })" >/dev/null
exit 0
