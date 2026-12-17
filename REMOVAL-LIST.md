# Omarchy debloat list

Generated from `debloat.json` by `scripts/debloat.py list --markdown`. Edit the JSON, then regenerate this file.

## Tiers

Each tier removes its own sections plus everything in the tiers before it. `scripts/debloat.py pick --tier <tier>` starts with that tier ticked and lets you change any item.

| Tier | Removes |
| --- | --- |
| `lite` (Lite) | Launcher shortcuts only. No packages are removed. Sections: Web apps and launchers. |
| `standard` (Standard) | Lite, plus the apps Omarchy itself calls preinstalls, and moving the connection check, time sync and speed test from Omarchy's servers to Cloudflare. Sections: Omarchy's preinstalled apps, Network lookups: move off Omarchy's servers, Browsers. |
| `max` (Max) | Standard, plus AI and agent tools and desktop extras. Sections: AI and agent tools, Desktop extras. |
| `ultra` (Ultra max) | Everything on the list: Max, plus input methods and CJK fonts, containers, printing, sharing extras and utilities. Sections: Input methods and CJK fonts, Containers, Printing, Sharing and capture extras, Utilities. |

## Web apps and launchers (tier: lite)

Shortcut files in `~/.local/share/applications/`. Deleting one removes the app-launcher entry; nothing else is installed for them.

| Name | What it is |
| --- | --- |
| `YouTube` | Web app shortcut to youtube.com |
| `X` | Web app shortcut to x.com |
| `Google Maps` | Web app shortcut to maps.google.com |
| `Google Photos` | Web app shortcut to photos.google.com |
| `Google Contacts` | Web app shortcut to contacts.google.com |
| `Google Messages` | Web app shortcut to messages.google.com |
| `Netflix` | Web app shortcut to netflix.com |
| `Spotify` | Web app shortcut to open.spotify.com |
| `WhatsApp` | Web app shortcut to web.whatsapp.com |
| `Discord` | Web app shortcut to discord.com |
| `ChatGPT` | Web app shortcut to chatgpt.com |
| `Zoom` | Web app and zoom:// link handler |
| `HEY` | Web app and mailto: handler for HEY webmail |
| `Basecamp` | Web app shortcut to Basecamp (37signals) |
| `Amap` | Web app shortcut (China region) |
| `Bilibili` | Web app shortcut (China region) |
| `DeepSeek` | Web app shortcut (China region) |
| `Qwen` | Web app shortcut (China region) |
| `Weibo` | Web app shortcut (China region) |
| `Game Vibes` | Omarchy's browser game studio launcher |
| `Herdr` | Terminal workspace manager for AI agents (launcher only; package is in max) |
| `Activity Monitor` | btop in its own window; btop itself stays (kept unless you pick it) |

## Omarchy's preinstalled apps (tier: standard)

The packages Omarchy's own `omarchy remove preinstalls` drops. When none of them is left, the script also sets Omarchy's opt-out marker, which turns off their hotkeys and stops later updates re-adding them.

| Name | What it is |
| --- | --- |
| `libreoffice-fresh` | Office suite, about 425 MiB |
| `obsidian` | Notes app (Electron) |
| `pinta` | Paint program (.NET) |
| `aether` | Theming app: pulls colors from a wallpaper into a theme |
| `cliamp` | Retro terminal music player (Winamp-style) |
| `omacut` | Omarchy's video length trimmer |
| `monologue` | Omarchy's webcam recorder |
| `omacalc` | Omarchy's calculator |
| `omawrite` | Omarchy's Markdown writing app |
| `hype` | Markdown slide presentations with a visual editor |
| `signed` | Sign PDFs and fill them in |
| `fantasi` | Makes and edits images with local AI models |
| `flowtunes` | Endless AI-generated music in a genre you pick |

## Network lookups: move off Omarchy's servers (tier: standard)

What contacts Omarchy's or 37signals' servers. None of it sends usage data, but each one shows your IP address. Where a neutral service does the same job the item moves it to Cloudflare, so everything keeps working: the connection check (cp.cloudflare.com), time sync (time.cloudflare.com) and the speed test (speed.cloudflare.com). The weather widget only asks geo.omarchy.org while no location is set, so pinning one is enough. The bar widgets stay by default. The network panel's ping already goes to your router and 1.1.1.1 (Cloudflare).

| Name | What it is | Risk |
| --- | --- | --- |
| `weather-location` | No weather location is set, so the weather widget asks geo.omarchy.org where your IP address is on every refresh |  |
| `connectivity-check` | Uses Omarchy: NetworkManager checks the connection against ping.omacom.io (37signals) on every network change. Moves it to Cloudflare's cp.cloudflare.com, which answers the same way | Cloudflare sees your IP address instead; captive-portal sign-in pages keep working |
| `speedtest-cloudflare` | Uses Omarchy: the network panel's speed test measures against speed.omarchy.org. Moves it to speed.cloudflare.com with a drop-in client the panel runs instead | The panel uses it from the next login; the omarchy network speedtest command uses it right away |
| `ntp-cloudflare` | Uses Omarchy: the clock syncs with ntp.omarchy.org, automatically and repeatedly. Moves it to Cloudflare's time.cloudflare.com, which Omarchy already lists as its backup | Cloudflare sees your IP address instead |
| `network-audit` | Installs omarchy-debloat-netaudit: shows where each network feature goes, read live, and flags new Omarchy hosts after an update |  |
| `omarchy.weather` | Bar weather (wttr.in and open-meteo; geo.omarchy.org only while no location is set) (kept unless you pick it) | No weather in the bar |
| `omarchy.system-update` | Bar update notice: checkupdates against Omarchy's mirror every 6 hours, the same servers omarchy update uses (kept unless you pick it) | No update notice; run omarchy update yourself |

## Browsers (tier: standard)

Omarchy installs Google Chrome as its stock browser even when you use another. It is kept unless picked, and the script won't remove it while it is still your default browser.

| Name | What it is | Risk |
| --- | --- | --- |
| `google-chrome` | Omarchy's stock browser, about 460 MiB, installed even when you use another. It talks to Google on its own; Omarchy only turns off its usage reports and ad tracking (kept unless you pick it) | Set another default browser first (omarchy default browser firefox), or links stop opening |

## AI and agent tools (tier: max)

Dictation, local models and tools for coding agents.

| Name | What it is | Risk |
| --- | --- | --- |
| `superwhisper-bin` | Dictation app, about 200 MiB | Superwhisper dictation stops working |
| `omarchy-local-ai` | Local model recipes for coding agents | omarchy agent local models stop working |
| `pi-coding-agent` | Pi terminal coding agent, about 125 MiB |  |
| `playwright-cli` | Browser automation CLI for agents |  |
| `herdr` | Terminal workspace manager for AI agents | Super+Ctrl+Enter and Super+Ctrl+K do nothing |
| `tobi-try` | Makes a fresh scratch folder per experiment |  |

## Desktop extras (tier: max)

Eye candy and niche desktop tools.

| Name | What it is | Risk |
| --- | --- | --- |
| `omarchy-themes-loops` | Live (video) background loops, about 40 MiB | Themes fall back to still backgrounds |
| `gliff` | Hyprland remote desktop over SSH |  |
| `ttfx` | Animated text effects in the terminal |  |

## Input methods and CJK fonts (tier: ultra)

Only needed to type or read Chinese, Japanese or Korean.

| Name | What it is | Risk |
| --- | --- | --- |
| `fcitx5-mozc` | Japanese input method |  |
| `fcitx5-hangul` | Korean input method |  |
| `fcitx5-chewing` | Traditional Chinese input method |  |
| `fcitx5-table-extra` | Extra Chinese input tables |  |
| `fcitx5-chinese-addons` | Chinese input addons |  |
| `fcitx5-qt` | Input method module for Qt apps |  |
| `fcitx5-gtk` | Input method module for GTK apps |  |
| `fcitx5` | Input method framework | Only safe when you type in a Latin layout only (no CJK or compose through Fcitx) |
| `noto-fonts-cjk-vf` | Chinese, Japanese and Korean fonts, about 116 MiB | Korean text shows as boxes; Chinese and Japanese still show in Maple Mono NF CN, which stays |

## Containers (tier: ultra)

Docker and Podman. Keep these if you build or run containers locally.

| Name | What it is | Risk |
| --- | --- | --- |
| `docker-compose` | Docker Compose |  |
| `docker-buildx` | Docker Buildx |  |
| `ufw-docker` | Firewall rules for Docker |  |
| `docker` | Docker engine, about 120 MiB | Any local containers stop working |
| `podman` | Podman container engine |  |
| `qemu-user-static-binfmt` | Runs other-CPU binaries, mainly for container builds |  |

## Printing (tier: ultra)

The CUPS print system and its settings app.

| Name | What it is | Risk |
| --- | --- | --- |
| `system-config-printer` | Printer settings app |  |
| `cups-pk-helper` | Lets the desktop manage printers |  |
| `cups-filters` | Print format filters |  |
| `cups` | The print system | You can't print |

## Sharing and capture extras (tier: ultra)

Optional extras for Omarchy's share and capture menus.

| Name | What it is | Risk |
| --- | --- | --- |
| `localsend` | LocalSend file sharing, about 68 MiB | Share > LocalSend and Folio's LocalSend entry go away |
| `zbar` | QR code reader | Capture > QR code stops working |

## Utilities (tier: ultra)

Small command-line and GUI tools you may never open.

| Name | What it is | Risk |
| --- | --- | --- |
| `disktree-bin` | Disk space treemap, about 28 MiB |  |
| `gnome-disk-utility` | GNOME Disks: format and partition drives | No graphical disk formatter |
| `lazygit` | Terminal Git interface |  |
| `tldr` | Short command examples |  |
| `inxi` | Hardware info printer |  |
| `tzupdate` | Sets the time zone by looking up your IP address with an outside location service | Time zone no longer follows you when you travel |

## Never removed

These look optional but other parts of Omarchy depend on them.

| Name | What it is |
| --- | --- |
| `owe` | Omarchy's wallpaper engine: it draws every background |
| `omarchy-themes-intros` | Required by the omarchy package |
| `maplemono-nf-cn-basic` | Font required by sway, qt6-webengine and others |
| `omaview` | Default image, video and music viewer |
| `folio` | Default file manager |
| `omarchy-screensaver` | The idle screensaver |
| `kmscon` | The text console |
| `btop` | System monitor |
| `omasnap` | Omarchy's screenshot editor |
| `tesseract` | OCR for screenshots; omasnap needs it |

