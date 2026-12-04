#!/usr/bin/env python3
"""Install the Omarchy plugin and its independent headless core (no desktop GUI)."""
import argparse
import hashlib
import pwd
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('archive',nargs='?',type=Path)
parser.add_argument('--setup-tun',action='store_true',help='Install the dedicated system TUN service and its narrowly scoped polkit rule (requires administrator authentication)')
args=parser.parse_args()

VERSION='7.24.9'
DIGEST='8847f77fc1f7e8f9afed0790707326ec6685f7c3f10b63dd7a43772f4bfe5fef'
source=Path(__file__).resolve().parents[1]
data=Path(os.environ.get('XDG_DATA_HOME',Path.home()/'.local/share'))
config=Path(os.environ.get('XDG_CONFIG_HOME',Path.home()/'.config'))
plugin=config/'omarchy/plugins/sina.v2rayn'
core=data/'omarchy-v2rayn/core'
core.mkdir(parents=True,mode=0o700,exist_ok=True)
core.chmod(0o700)
if os.uname().machine!='x86_64': sys.exit('This installer supports Linux x86_64.')
if not (core/'mihomo').exists():
    with tempfile.TemporaryDirectory() as work:
        archive=args.archive if args.archive else Path(work)/'release.zip'
        if args.archive is None:
            subprocess.run(['curl','-fL','--retry','2',f'https://github.com/2dust/v2rayN/releases/download/{VERSION}/v2rayN-linux-64.zip','-o',str(archive)],check=True)
        with archive.open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!=DIGEST: sys.exit('Release checksum mismatch')
        with zipfile.ZipFile(archive) as z:
            (core/'mihomo').write_bytes(z.read('v2rayN-linux-64/bin/mihomo/mihomo'))
        (core/'mihomo').chmod(0o755)
if args.setup_tun:
    digest=hashlib.file_digest((core/'mihomo').open('rb'),'sha256').hexdigest()
    subprocess.run(['pkexec','/usr/bin/python3',str(source/'scripts/setup_tun.py'),pwd.getpwuid(os.getuid()).pw_name,str(core),'--sha256',digest],check=True)
if not Path('/etc/systemd/system/omarchy-v2rayn-tun.service').exists():
    sys.exit('TUN setup is required before replacing the active plugin. Review scripts/setup_tun.py, then run this installer with --setup-tun.')
# Migrate away from the previous app-only user service after system setup succeeds.
legacy_active=subprocess.run(['systemctl','--user','is-active','omarchy-v2rayn.service'],capture_output=True).returncode==0
if legacy_active:
    subprocess.run(['systemctl','--user','stop','omarchy-v2rayn.service'],check=True)
sys.path.insert(0,str(source/'scripts'))
import control
control.system_proxy(False)
plugin.mkdir(parents=True,exist_ok=True)
for name in ['HeadlessPanel.qml','LauncherIcon.qml','manifest.json','README.md','LICENSE']:
    shutil.copy2(source/name,plugin/name)
(plugin / 'assets').mkdir(exist_ok=True)
icon_asset = source / 'assets/omarchy-v2rayn.png'
shutil.copy2(icon_asset, plugin / 'assets' / icon_asset.name)
shutil.copy2(source / 'assets/COPYING.v2rayN', plugin / 'assets/COPYING.v2rayN')
(plugin/'scripts').mkdir(exist_ok=True)
for name in ['control.py','subscriptions.py']:
    shutil.copy2(source/'scripts'/name,plugin/'scripts'/name)
localbin=Path.home()/'.local/bin';localbin.mkdir(parents=True,exist_ok=True)
cli=localbin/'omarchy-v2rayn'
cli.write_text('#!/usr/bin/env python3\nimport runpy,sys\nsys.path.insert(0,'+repr(str(plugin/'scripts'))+')\nif len(sys.argv)==1: sys.argv.append("status")\nrunpy.run_path('+repr(str(plugin/'scripts/control.py'))+',run_name="__main__")\n')
cli.chmod(0o755)
units=config/'systemd/user';units.mkdir(parents=True,exist_ok=True)
# systemd quoted argument escaping, distinct from shell quoting.
def quote(path): return '"'+str(path).replace('\\','\\\\').replace('"','\\"').replace('%','%%')+'"'
# The tunnel runs in the dedicated system unit; refresh still runs unprivileged.
(units/'omarchy-v2rayn-refresh.service').write_text('[Unit]\nDescription=Refresh Omarchy proxy subscriptions\n\n[Service]\nType=oneshot\nExecStart='+quote(cli)+' refresh\nUMask=0077\nTimeoutStartSec=5min\n')
(units/'omarchy-v2rayn-refresh.timer').write_text('[Unit]\nDescription=Hourly proxy subscription refresh\n\n[Timer]\nOnBootSec=10min\nOnUnitActiveSec=1h\nPersistent=true\n\n[Install]\nWantedBy=timers.target\n')
icons = data / 'icons/hicolor/256x256/apps'
icons.mkdir(parents=True, exist_ok=True)
shutil.copy2(icon_asset, icons / icon_asset.name)
applications=data/'applications';applications.mkdir(parents=True,exist_ok=True)
(applications/'omarchy-v2rayn.desktop').write_text(
    '[Desktop Entry]\n'
    'Type=Application\n'
    'Name=v2rayN\n'
    'Comment=Headless proxy controls\n'
    'Exec=omarchy-shell sina.v2rayn open\n'
    'Icon=omarchy-v2rayn\n'
    'Terminal=false\n'
    'Categories=Network;\n'
)
icon_renderer = shutil.which('omarchy-theme-set-icons')
if icon_renderer:
    # The Omarchy renderer looks for user icon sets under HOME, even with a custom XDG_CONFIG_HOME.
    user_sets = Path.home() / '.config/omarchy/icons'
    template_name = 'omarchy-v2rayn.svg.tpl'
    for name in ('papercraft', 'arcade'):
        icon_set = user_sets / name
        if icon_set.is_symlink() or (icon_set / '.git').exists():
            continue
        if os.path.lexists(icon_set / 'omarchy-v2rayn.svg'):
            continue
        icon_set.mkdir(parents=True, exist_ok=True)
        template = (source / 'assets/icons' / name / template_name).read_bytes()
        try:
            with (icon_set / template_name).open('xb') as destination:
                destination.write(template)
        except FileExistsError:
            pass
    if os.environ.get('OMARCHY_PATH'):
        subprocess.run([icon_renderer], check=False)
subprocess.run(['omarchy','plugin','validate',str(plugin)],check=True)
subprocess.run(['systemctl','--user','daemon-reload'],check=True)
subprocess.run(['systemctl','--user','enable','--now','omarchy-v2rayn-refresh.timer'],check=True)
subprocess.run(['omarchy','plugin','enable','sina.v2rayn','--section','right'],check=True)
print('Installed whole-computer TUN controls. The connection is started from the panel.')
