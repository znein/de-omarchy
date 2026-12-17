#!/bin/bash
# Where each of Omarchy's network features goes, read live from this machine.
#
#   omarchy-debloat-netaudit            a table for people
#   omarchy-debloat-netaudit --tsv      status, feature, destination, detail per line
#                                       (the network panel's info button reads this)
#   omarchy-debloat-netaudit --accept   take the Omarchy hosts now in Omarchy's code
#                                       as known, after checking the new ones
#
# Status: ok (not Omarchy), omarchy (goes to Omarchy on its own), ondemand
# (Omarchy, but only when you act, or needed for updates), off, new (something
# an update changed that needs a look). Exits 1 when any line is omarchy or new.

set -uo pipefail

OMARCHY_PATH=${OMARCHY_PATH:-/usr/share/omarchy}
STATE_DIR="$HOME/.local/state/omarchy-debloat"
BASELINE="$STATE_DIR/omarchy-hosts"
SHELL_JSON="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/shell.json"
WEATHER_JSON="$HOME/.local/state/omarchy/settings/weather.json"
PATCHED_PANEL="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/plugins/${USER:-$(id -un)}.network"
OMARCHY_HOSTS='([a-z0-9-]+\.)+(omarchy\.org|omarchy\.cn|omacom\.io)'

mode=table
case "${1:-}" in
--tsv) mode=tsv ;;
--accept) mode=accept ;;
"") ;;
*) echo "Usage: omarchy-debloat-netaudit [--tsv|--accept]" >&2; exit 2 ;;
esac

rows=()
row() { rows+=("$1"$'\t'"$2"$'\t'"$3"$'\t'"$4"); }

# Omarchy's own, or not, by host name.
judge() { [[ $1 =~ omarchy\.(org|cn)|omacom\.io ]] && echo "$2" || echo ok; }
host_of() { sed -E 's#^[a-z]+://##; s#[/:].*$##' <<<"$1"; }
on_bar() { [[ -f $SHELL_JSON ]] && jq -e --arg id "$1" '[.bar.layout[]? | arrays | .[] | objects | .id] | index($id) != null' "$SHELL_JSON" >/dev/null 2>&1; }

code_hosts() {
  grep -rhoE "$OMARCHY_HOSTS" "$OMARCHY_PATH"/{bin,shell,default,config} 2>/dev/null |
    grep -vE '^[a-z]{2}(-[a-z]{2})?\.omarchy\.org$' | sort -u
}

if [[ $mode == accept ]]; then
  mkdir -p "$STATE_DIR"
  code_hosts >"$BASELINE"
  echo "Saved $(wc -l <"$BASELINE") Omarchy hosts as known: $BASELINE"
  exit 0
fi

# Connection check: NetworkManager's live setting.
nm() { busctl get-property org.freedesktop.NetworkManager /org/freedesktop/NetworkManager org.freedesktop.NetworkManager "$1" 2>/dev/null | sed -E 's/^[a-z] //; s/^"//; s/"$//'; }
enabled=$(nm ConnectivityCheckEnabled)
uri=$(nm ConnectivityCheckUri)
if [[ -z $enabled ]]; then
  row off "Connection check" "-" "NetworkManager is not running"
elif [[ $enabled != true ]]; then
  row off "Connection check" "-" "Turned off"
else
  row "$(judge "$uri" omarchy)" "Connection check" "$(host_of "$uri")" "On every network change"
fi

# Time sync: the server systemd-timesyncd is using, else the first it would try.
ntp=$(timedatectl show-timesync --property=ServerName --value 2>/dev/null)
[[ -n $ntp ]] || ntp=$(timedatectl show-timesync --property=SystemNTPServers --value 2>/dev/null | awk '{print $1}')
[[ -n $ntp ]] || ntp=$(timedatectl show-timesync --property=FallbackNTPServers --value 2>/dev/null | awk '{print $1}')
ntp_file=/etc/systemd/timesyncd.conf.d/zz-omarchy-debloat.conf
ntp_detail="Every few minutes to hours"
if grep -q '^# Written by omarchy-debloat' "$ntp_file" 2>/dev/null; then
  if grep -qx 'NTP=time.cloudflare.com' "$ntp_file"; then
    ntp_detail="Unlocked: use your own with debloat.py ntp set <server>"
  else
    ntp_detail="Your own time server; Cloudflare is the fallback"
  fi
fi
if [[ -n $ntp ]]; then
  row "$(judge "$ntp" omarchy)" "Time sync" "$ntp" "$ntp_detail"
else
  row off "Time sync" "-" "systemd-timesyncd is not running"
fi

# Speed test: whatever omarchy-network-speedtest would run in this environment.
bin=${OMARCHY_SPEEDTEST_BINARY:-/usr/lib/omarchy/speedtest}
envfile="${XDG_CONFIG_HOME:-$HOME/.config}/uwsm/env.d/50-omarchy-debloat-speedtest"
if [[ -x $bin ]] && grep -q 'omarchy-debloat' "$bin" 2>/dev/null; then
  speed_host=$("$bin" --server 2>/dev/null)
  row "$(judge "${speed_host:-?}" omarchy)" "Speed test" "${speed_host:-?}" "Only when you run it"
else
  speed_host=$(host_of "${OMARCHY_SPEEDTEST_URL:-https://speed.omarchy.org}")
  detail="Only when you run it"
  [[ -f $envfile ]] && detail="Moves to Cloudflare at your next login"
  row "$(judge "$speed_host" ondemand)" "Speed test" "$speed_host" "$detail"
fi

# Internet ping in the network panel.
probe=$(sed -n 's/^internet_probe=//p' "$(command -v omarchy-network-status 2>/dev/null || echo /dev/null)" | head -1)
row "$(judge "${probe:-?}" omarchy)" "Internet ping" "${probe:-?}" "While the network panel is open"

# Captive-portal button: the address in the patched panel, else Omarchy's own.
portal=$(grep -hoE 'captivePortalUrl = "[^"]+"' "$PATCHED_PANEL/Model.js" "$OMARCHY_PATH/shell/plugins/panels/network/Model.js" 2>/dev/null | head -1 | cut -d'"' -f2)
portal_status=$(judge "${portal:-?}" ondemand)
if [[ $portal_status == ok ]]; then
  portal_detail="Only when you click it; change with network-info.py portal set <url>"
else
  portal_detail="Only when you click it; network-info.py install moves it to Cloudflare"
fi
row "$portal_status" "Captive-portal button" "$(host_of "${portal:-?}")" "$portal_detail"

# Weather: geo.omarchy.org only while no location is set.
if ! on_bar omarchy.weather; then
  row off "Weather location" "-" "Weather is not on the bar"
elif [[ -s $WEATHER_JSON ]] && jq -e '((.name // "") | tostring) != "" or .latitude != null' "$WEATHER_JSON" >/dev/null 2>&1; then
  row ok "Weather location" "wttr.in, open-meteo" "Pinned to $(jq -r '.name // "coordinates"' "$WEATHER_JSON" | head -c 40)"
else
  row omarchy "Weather location" "geo.omarchy.org" "No location set: run omarchy weather location --set \"<place>\""
fi

# Packages: the mirror and Omarchy's own repository.
mirror=$(sed -n 's/^Server *= *//p' /etc/pacman.d/mirrorlist 2>/dev/null | head -1)
repo=$(awk '/^\[omarchy\]/{f=1;next} /^\[/{f=0} f && /^Server/{sub(/^Server *= */,""); print; exit}' /etc/pacman.conf 2>/dev/null)
row "$(judge "$(host_of "$mirror")" ondemand)" "Package mirror" "$(host_of "${mirror:-?}")" "On updates"
row "$(judge "$(host_of "$repo")" ondemand)" "Omarchy packages" "$(host_of "${repo:-?}")" "On updates; nowhere else has them"
if on_bar omarchy.system-update; then
  row "$(judge "$(host_of "$mirror")" ondemand)" "Update check" "$(host_of "${mirror:-?}")" "Every 6 hours, from the bar"
fi
row ondemand "Diagnostics upload" "logs.omarchy.org" "Only when you upload a debug log"

# Omarchy hosts in Omarchy's code, against the last accepted list.
mapfile -t now < <(code_hosts)
if [[ ! -s $BASELINE ]]; then
  mkdir -p "$STATE_DIR"
  printf '%s\n' "${now[@]}" >"$BASELINE"
  row ok "Omarchy hosts in code" "${#now[@]} known" "First run: saved as the list to compare against"
else
  mapfile -t added < <(printf '%s\n' "${now[@]}" | grep -vxF -f "$BASELINE")
  if (( ${#added[@]} )); then
    row new "Omarchy hosts in code" "$(IFS=,; echo "${added[*]}")" "New since last check: look, then omarchy-debloat-netaudit --accept"
  else
    row ok "Omarchy hosts in code" "${#now[@]} known" "Nothing new since last check"
  fi
fi

# The network panel's info button: is the patch still on top of Omarchy's current panel?
if [[ -f $PATCHED_PANEL/.debloat-source ]]; then
  current=$(cat "$OMARCHY_PATH/shell/plugins/panels/network/"{Panel.qml,Model.js} 2>/dev/null | sha256sum | cut -d' ' -f1)
  if [[ $current == "$(cat "$PATCHED_PANEL/.debloat-source")" ]]; then
    row ok "Network panel patch" "up to date" "Built on Omarchy's current panel"
  else
    row new "Network panel patch" "out of date" "Omarchy updated the panel: run network-info.py install again"
  fi
fi

flagged=0
for line in "${rows[@]}"; do
  [[ ${line%%$'\t'*} == omarchy || ${line%%$'\t'*} == new ]] && flagged=1
done

if [[ $mode == tsv ]]; then
  printf '%s\n' "${rows[@]}"
else
  for line in "${rows[@]}"; do
    IFS=$'\t' read -r status feature dest detail <<<"$line"
    case $status in
    ok) mark="ok      " ;; omarchy) mark="OMARCHY " ;; ondemand) mark="on use  " ;; off) mark="off     " ;; *) mark="NEW     " ;;
    esac
    printf '%s %-22s %-28s %s\n' "$mark" "$feature" "$dest" "$detail"
  done
fi
exit $flagged
