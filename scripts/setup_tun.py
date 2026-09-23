#!/usr/bin/env python3
"""One-time privileged install of a network-capability-only TUN service."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess
import tempfile

UNIT='omarchy-v2rayn-tun.service'
DEST=Path('/usr/local/lib/omarchy-v2rayn/mihomo')

def quoted(value):
    return '"'+str(value).replace('\\','\\\\').replace('"','\\"').replace('%','%%')+'"'


def unit_text(account, directory):
    return f'''[Unit]
Description=Omarchy whole-computer proxy tunnel
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User={account.pw_name}
Group={account.pw_gid}
ExecStart={quoted(DEST)} -d {quoted(directory)} -f {quoted(directory/'config.json')}
WorkingDirectory={str(directory).replace("%", "%%")}
Environment=SKIP_SYSTEM_IPV6_CHECK=1
AmbientCapabilities=CAP_NET_ADMIN CAP_NET_RAW
CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_RAW
NoNewPrivileges=yes
ProtectSystem=strict
ReadWritePaths={quoted(directory)}
ProtectHome=read-only
ProtectControlGroups=yes
ProtectKernelModules=yes
RestrictSUIDSGID=yes
RestrictRealtime=yes
UMask=0077
Restart=on-failure
RestartSec=3
TimeoutStopSec=15

[Install]
WantedBy=multi-user.target
'''


def rule_text(username):
    return '''// Only this user's start/stop/restart operations on this one tunnel unit.
polkit.addRule(function(action, subject) {
    if (action.id === "org.freedesktop.systemd1.manage-units"
        && subject.user === '''+json.dumps(username)+'''
        && action.lookup("unit") === "omarchy-v2rayn-tun.service"
        && ["start", "stop", "restart"].indexOf(action.lookup("verb")) !== -1) {
        return polkit.Result.YES;
    }
});
'''


def install_file(path, data, mode):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(prefix='.'+path.name,dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as stream: stream.write(data)
        os.chmod(temp,mode)
        os.chown(temp,0,0)
        os.replace(temp,path)
    finally:
        Path(temp).unlink(missing_ok=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('username')
    parser.add_argument('data_directory',type=Path)
    parser.add_argument('--sha256',required=True)
    args=parser.parse_args()
    if os.geteuid()!=0: parser.error('Run this setup once with pkexec (or sudo in a terminal).')
    account=pwd.getpwnam(args.username)
    if account.pw_uid==0 or not re.fullmatch(r'[a-z_][a-z0-9_-]*[$]?',account.pw_name): parser.error('Invalid user')
    caller=int(os.environ.get('PKEXEC_UID',os.environ.get('SUDO_UID',str(account.pw_uid))))
    if caller!=account.pw_uid: parser.error('Setup must target the invoking user')
    directory=args.data_directory.resolve(strict=True)
    if not directory.is_relative_to(Path(account.pw_dir)): parser.error('Data must be in the user home directory')
    source=directory/'mihomo'
    with source.open('rb') as stream: binary=stream.read()
    if hashlib.sha256(binary).hexdigest()!=args.sha256: parser.error('Core checksum changed; setup aborted')
    install_file(DEST,binary,0o755)
    install_file(Path('/etc/systemd/system')/UNIT,unit_text(account,directory).encode(),0o644)
    install_file(Path('/etc/polkit-1/rules.d/50-omarchy-v2rayn.rules'),rule_text(account.pw_name).encode(),0o644)
    subprocess.run(['systemctl','daemon-reload'],check=True)
    print('Installed TUN service. It runs as '+account.pw_name+' with CAP_NET_ADMIN and CAP_NET_RAW only.')

if __name__=='__main__':main()
