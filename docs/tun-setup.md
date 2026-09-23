# Whole-computer TUN setup

## Installed system components

The one-time `scripts/setup_tun.py` installer creates:

- `/usr/local/lib/omarchy-v2rayn/mihomo`: root-owned copy of the verified core.
- `/etc/systemd/system/omarchy-v2rayn-tun.service`: runs as the calling user,
  with only `CAP_NET_ADMIN` and `CAP_NET_RAW` in its capability bounding set.
- `/etc/polkit-1/rules.d/50-omarchy-v2rayn.rules`: permits that user to start,
  stop or restart only `omarchy-v2rayn-tun.service` without repeated prompts.

These are persistent files. The service is not enabled at boot. Its network
capabilities allow it to create TUN interfaces and change host routes/firewall
rules. It does not run as root, has `NoNewPrivileges=yes`, and its filesystem
is read-only except for its private core data directory. The binary itself
receives no file capabilities. The rule grants no general systemctl or unit-editing
permission. Existing user credentials and subscriptions stay in their private files.

## Runtime behavior

Connect starts `om-v2rayn`, with automatic routes, Linux TCP redirection, strict
routing and both IPv4/IPv6 capture. TCP/UDP DNS traffic on port 53 is captured;
application DNS resolution uses HTTPS resolvers through the selected proxy.
Separate direct bootstrap resolution is used only to reach proxy-server hostnames.
The core's own outbound sockets must use the physical network to avoid loops.

The generated traffic policy is `MATCH,PROXY`; there is no explicit public-IP,
private-LAN or application bypass list. Local kernel traffic and the proxy's own
transport are not carried recursively through the tunnel. TUN does not promise
proxy support for arbitrary non-TCP/UDP protocols. Disconnect stops the service
and checks interface removal. A failed start stops the service instead of silently
falling back to an app proxy.

The Verify action uses curl with all explicit/environment proxies disabled, so
it tests transparent routing. Status requires an enabled real TUN interface before
showing Connected. Live validation passed: IPv4/IPv6 rules were installed; proxy-free HTTPS returned
204; DNS queries to both a public resolver and the configured LAN resolver returned
tunnel fake-IP addresses. Disconnect removed the interface and all tunnel policy
rules. Auto mode was restored afterward. Physical IPv6 internet was unavailable,
so IPv6 routing rules were checked but end-to-end IPv6 was not tested.

## Installation

```sh
python3 scripts/install.py --setup-tun /tmp/v2rayN-linux-64.zip
```

For the existing installation, stop the old user service and restore its saved
app-proxy settings before starting the new system service. Keep the subscription
refresh timer as a user service. Existing app-mode backup:
`~/.local/share/omarchy-v2rayn/pre-tun-backup/`.

Source checks: 18 tests pass; the bundled core accepts the generated TUN config;
QML and plugin manifest validation pass. The system service and control rule are installed with user approval.
