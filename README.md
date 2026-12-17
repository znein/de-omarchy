# de-omarchy

Arch gives you a bare system and gets out of the way. Slackware gives you even
less. Omarchy hands you YouTube, Netflix and X launchers, an office suite, AI
music generators, Chinese input methods and Docker, all installed before you've
typed a single command. Then every network change, clock sync and weather
refresh goes through Omarchy's own servers, so they see your IP address all day.

It's not telemetry. We checked: there are no analytics or usage pings. But it
isn't a distro that stays out of your way either. de-omarchy removes what you
didn't ask for, points the lookups at neutral services so everything keeps
working, and tells you when an update adds new ones.

## What it does

A Claude Code skill that strips the default clutter from an [Omarchy](https://omarchy.org/)
desktop: the web app launchers, the preinstalled apps, extra base packages
most setups never use. It moves the lookups that go to Omarchy's servers to
Cloudflare (the ping.omacom.io connection check, ntp.omarchy.org time sync and
the speed.omarchy.org speed test) so they keep working, and afterwards cleans out
orphaned packages, the pacman cache and settings the removed apps left behind.

To check what Omarchy contacts, especially after an update, run
`omarchy-debloat-netaudit` or click the info button that
`scripts/network-info.py install` adds to the network panel, left of the Wi-Fi
QR code. Both flag anything that goes to Omarchy on its own and any Omarchy
server an update adds. The patched panel's Captive portal button opens
Cloudflare's `http://cp.cloudflare.com/` instead of `ping.omacom.io`; set your
own with `scripts/network-info.py portal set <url>`. The sign-in window floats
and closes itself with any Chromium-based default browser, not only Chrome.

- [`REMOVAL-LIST.md`](REMOVAL-LIST.md): everything it can remove, in four tiers (lite, standard, max, ultra), with the risks.
- [`SKILL.md`](SKILL.md): the instructions Claude follows.
- `scripts/debloat.py`: the tool (Python 3 standard library only, plus `gum` for `pick`).

Point Claude at this repo and ask it to debloat Omarchy, or run it yourself:

```bash
scripts/debloat.py pick --tier max       # tick what to remove; tier sets the starting ticks
scripts/debloat.py plan                 # what would go on this machine
scripts/debloat.py keep docker          # protect something
scripts/debloat.py apply                # remove it (asks first)
scripts/debloat.py clean --purge-config # orphans, cache, leftover settings
```

## License

MIT. See [`LICENSE`](LICENSE).
