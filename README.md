# Headless v2rayN controls for Omarchy

The Omarchy panel is the only GUI. A Python CLI controls the standalone
Mihomo core bundled by v2rayN; the v2rayN desktop application is not used.

- Right-click the v2rayN icon in the bar to connect or disconnect.
- Search servers and click one to select it immediately.
- Auto selects the lowest measured working latency and retests every 3 minutes.
- Test all runs a fresh group test. Manual selection stays manual until Auto is clicked.
- Add subscriptions in the panel; refresh manually or automatically every hour.
- Server latency and failed/untested states come from the core's actual HTTPS tests.
- Verify checks internet connectivity through the chosen proxy, with no direct fallback.

## Installation

Requires Omarchy's Quickshell plugin system, Python 3, systemd, polkit, curl
and wl-clipboard. Linux x86_64:

```sh
python3 scripts/install.py --setup-tun
```

Downloads the pinned official v2rayN 7.24.9 archive, verifies SHA-256, and
extracts only Mihomo. An existing core is preserved. An archive path can be
passed as the first argument for offline installation. The one-time TUN setup
requests administrator authentication. Subsequent connections use a dedicated,
narrowly scoped service rule. Adding the marketplace widget alone does not
install the TUN service or Mihomo core; run this installer before connecting.

## CLI

```sh
omarchy-v2rayn status
omarchy-v2rayn connect
omarchy-v2rayn disconnect
omarchy-v2rayn auto
omarchy-v2rayn select 'exact server name from status'
omarchy-v2rayn test
omarchy-v2rayn refresh
omarchy-v2rayn check
omarchy-v2rayn add 'Subscription name' < private-url.txt
```

JSON output contains only public display metadata. Subscription URLs travel
over stdin when added from the panel and are kept in a mode-0600 settings
file. The local controller requires a random bearer token and listens only
on loopback. Cache/config directories are private. There is no web dashboard.

## Connection behavior

Connect starts a whole-computer TUN interface, capturing IPv4/IPv6 traffic and
DNS. The panel is the only GUI; no v2rayN desktop process is needed.
Disconnect stops the tunnel and removes its routing rules. Existing app-proxy
settings from the previous version are restored during migration.
The service runs as your user with only network administration/raw socket
capabilities; startup at boot is not enabled. See [TUN setup](docs/tun-setup.md).

All eligible subscription servers are in one native Mihomo URL-test group:
180-second interval, zero tolerance, HTTPS endpoint expecting 204. Automatic
selection uses measured request latency, not ICMP ping. Existing connections
may continue on their original server; new connections use the selection.
The measured minimum varies with network conditions. If every test fails,
the panel does not claim internet access. No DIRECT fallback is in the server
group. The traffic policy has no explicit LAN or application bypass.

Feeds support URI/base64 or YAML/JSON proxy-provider data through Mihomo.
The CLI normalizes Shadowsocks credentials and ignores comment lines.
Malformed subscription updates preserve cached servers. Some unsupported
protocols or malformed credentials may still be rejected by the core;
updates report failure instead of silently deleting the working list.
Provider names are prefixed by subscription name to disambiguate servers.

## Files and maintenance

- CLI: `~/.local/bin/omarchy-v2rayn`
- Launcher icon: `~/.local/share/icons/hicolor/256x256/apps/omarchy-v2rayn.png`
- Plugin: `~/.config/omarchy/plugins/sina.v2rayn/`
- Settings: `~/.config/omarchy-v2rayn/settings.json`
- Core/private provider caches: `~/.local/share/omarchy-v2rayn/core/`
- Units: system `omarchy-v2rayn-tun.service`, user `omarchy-v2rayn-refresh.timer`
- Logs: `journalctl -u omarchy-v2rayn-tun.service`

XDG config and data roots are respected. Legacy v2rayN files are retained
as a backup; the plugin never writes its profile database. Existing sources
were migrated locally during setup. The launcher now opens the plugin.

On Omarchy versions with icon sets, the installer adds matching Papercraft
and Arcade templates under `~/.config/omarchy/icons/`. The application
launcher and bar widget use those icons as Omarchy redraws them with the
current theme palette. Existing custom v2rayN art and Git-managed sets are
preserved. Original and sets without a v2rayN icon show the upstream PNG.
Icon pack authors can add `omarchy-v2rayn.svg` or `omarchy-v2rayn.svg.tpl`
to their set to supply their own artwork.

To stop and disable the plugin:

```sh
omarchy-v2rayn disconnect
systemctl --user disable --now omarchy-v2rayn-refresh.timer
omarchy plugin disable sina.v2rayn
```

To remove the installed components, review and run these commands after
disconnecting. They remove files created by this installer. Private
subscription settings and cache remain at the paths above until you choose
to delete them separately.

```sh
sudo systemctl stop omarchy-v2rayn-tun.service
sudo rm -f /etc/systemd/system/omarchy-v2rayn-tun.service \
  /etc/polkit-1/rules.d/50-omarchy-v2rayn.rules \
  /usr/local/lib/omarchy-v2rayn/mihomo
sudo systemctl daemon-reload
rm -f ~/.local/bin/omarchy-v2rayn \
  ~/.config/systemd/user/omarchy-v2rayn-refresh.service \
  ~/.config/systemd/user/omarchy-v2rayn-refresh.timer \
  ~/.local/share/applications/omarchy-v2rayn.desktop \
  ~/.local/share/icons/hicolor/256x256/apps/omarchy-v2rayn.png
systemctl --user daemon-reload
```

If you installed the bundled icon templates, you can remove those copies
from `~/.config/omarchy/icons/papercraft/` and `~/.config/omarchy/icons/arcade/`
and redraw the active icon set with `omarchy theme set icons`.

The plugin copy can then be removed with `omarchy plugin remove sina.v2rayn`.
Source checks: `python3 -m unittest discover -s tests -v` and
`omarchy plugin validate .`.

Plugin: MIT. Mihomo and v2rayN retain their upstream GPL licenses.
The fallback image is the
[v2rayN 7.24.9 Linux icon by 2dust](https://github.com/2dust/v2rayN/blob/7.24.9/v2rayN/v2rayN.Desktop/v2rayN.png).
It and the Papercraft and Arcade templates derived from it are distributed under
[GPL-3.0](assets/COPYING.v2rayN).

References: [Mihomo URL-test](https://wiki.metacubex.one/en/config/proxy-groups/url-test/),
[controller API](https://wiki.metacubex.one/en/api/),
[subscription formats](https://wiki.metacubex.one/en/config/proxy-providers/content/).
