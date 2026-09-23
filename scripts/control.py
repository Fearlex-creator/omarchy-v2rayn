#!/usr/bin/env python3
"""Headless proxy CLI for Omarchy. All public output excludes subscription URLs and credentials."""
import argparse
import contextlib
import fcntl
import json
import os
import re
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import subscriptions

CONFIG = Path(os.environ.get('XDG_CONFIG_HOME', Path.home()/'.config'))/'omarchy-v2rayn'
DATA = Path(os.environ.get('XDG_DATA_HOME', Path.home()/'.local/share'))/'omarchy-v2rayn/core'
SETTINGS = CONFIG/'settings.json'
CORE = DATA/'mihomo'
UNIT = 'omarchy-v2rayn-tun.service'
TUN_DEVICE = 'om-v2rayn'
AUTO = 'AUTO'
SELECT = 'PROXY'
TEST_URL = 'https://www.gstatic.com/generate_204'

class Failure(Exception):
    pass


def private_json(path, value):
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    temp = path.with_name(path.name+'.'+secrets.token_hex(4)+'.tmp')
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def settings():
    if not SETTINGS.exists():
        private_json(SETTINGS, dict(secret=secrets.token_urlsafe(32),port=10809,apiPort=19091,subscriptions=[],systemProxy=True))
    return json.loads(SETTINGS.read_text())


def execute(args, timeout=20):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        raise Failure('A required command failed or timed out.') from None


def api(path, method='GET', payload=None, timeout=4):
    config = settings()
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(f'http://127.0.0.1:{config["apiPort"]}'+path, data=data, method=method,
                                 headers={'Authorization':'Bearer '+config['secret'], 'Content-Type':'application/json'})
    # Local control must never travel through environment proxy settings.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as response:
            value = response.read(16*1024*1024)
            return json.loads(value) if value else {}
    except (OSError, ValueError, urllib.error.URLError):
        raise Failure('The proxy core is unavailable or the request failed.') from None


def routing_rules(config):
    rules=[]
    for entry in config.get('bypass',[]):
        kind,value=entry['kind'],entry['value']
        validate_bypass(kind,value)
        rules.append(('PROCESS-PATH' if kind=='app' else 'DOMAIN-SUFFIX')+','+value+',DIRECT')
    return rules+['MATCH,'+SELECT]


def validate_bypass(kind,value):
    if not isinstance(value,str) or not value or len(value)>512 or any(c in value for c in ',\n\r\x00'):
        raise Failure('Enter a valid app path or domain.')
    if kind=='app':
        if not value.startswith('/') or any(c in value for c in '*?'): raise Failure('Use an exact absolute executable path.')
    elif kind=='domain':
        if not re.fullmatch(r'[a-zA-Z0-9](?:[a-zA-Z0-9.-]*[a-zA-Z0-9])?',value) or '..' in value:
            raise Failure('Use a domain such as example.com, without a URL or wildcard.')
    else: raise Failure('Choose app or domain.')


def bypass_change(values):
    if len(values)!=3 or values[0] not in ('add','remove'): raise Failure('Use bypass add/remove app/domain value.')
    operation,kind,value=values
    value=value.strip().lower().rstrip('.') if kind=='domain' else value.strip()
    validate_bypass(kind,value)
    config=settings(); previous=json.loads(json.dumps(config))
    entry={'kind':kind,'value':value}
    entries=config.setdefault('bypass',[])
    if operation=='add' and entry not in entries: entries.append(entry)
    if operation=='remove': config['bypass']=[e for e in entries if e!=entry]
    active=is_active()
    private_json(SETTINGS,config)
    try:
        generate()
        if active: api('/configs','PUT',{'path':str(DATA/'config.json')},timeout=60)
    except Failure:
        private_json(SETTINGS,previous); generate()
        if active: api('/configs','PUT',{'path':str(DATA/'config.json')},timeout=60)
        raise
    return 'Routing saved. New connections use the updated rules; reopen the app to move existing connections.'


def traffic():
    try:
        config=settings()
        req=urllib.request.Request(f'http://127.0.0.1:{config["apiPort"]}/traffic',headers={'Authorization':'Bearer '+config['secret']})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=3) as response:
            sample=json.loads(response.readline(4096))
        return {'up':max(0,int(sample['up'])),'down':max(0,int(sample['down'])),'available':True}
    except (OSError,ValueError,KeyError): return {'up':0,'down':0,'available':False}


def core_config(config):
    providers = {}
    for sub in config['subscriptions']:
        providers[sub['id']] = {
            'type':'file', 'path':'./providers/'+sub['id']+'.yaml',
            'health-check':{'enable':True,'url':TEST_URL,'interval':180,'timeout':5000,'lazy':False,'expected-status':204},
            'override':{'additional-prefix':sub['name']+' · '}
        }
    groups = [
        {'name':AUTO,'type':'url-test','use':list(providers),'url':TEST_URL,'interval':180,'tolerance':0,'lazy':False,'timeout':5000,'expected-status':204},
        {'name':SELECT,'type':'select','proxies':[AUTO],'use':list(providers)}
    ]
    return {'mixed-port':config['port'],'allow-lan':False,'bind-address':'127.0.0.1',
            'external-controller':f'127.0.0.1:{config["apiPort"]}','secret':config['secret'],
            'find-process-mode':'always','mode':'rule','log-level':'warning','ipv6':True,'unified-delay':True,
            'tun':{'enable':True,'device':TUN_DEVICE,'stack':'mixed','auto-route':True,
                   'auto-redirect':True,'auto-detect-interface':True,'strict-route':True,
                   'dns-hijack':['any:53','tcp://any:53'],'mtu':1500,
                   'inet6-address':['fdfe:dcba:9876::1/126'],
                   'iproute2-table-index':2025,'iproute2-rule-index':9025},
            'dns':{'enable':True,'listen':'127.0.0.1:1053','ipv6':True,
                   'enhanced-mode':'fake-ip','fake-ip-range':'198.18.0.1/16',
                   'fake-ip-range6':'fc00::/18',
                   'nameserver':['https://1.1.1.1/dns-query#PROXY','https://8.8.8.8/dns-query#PROXY'],
                   'proxy-server-nameserver':['https://1.1.1.1/dns-query','https://8.8.8.8/dns-query'],
                   'default-nameserver':['1.1.1.1','8.8.8.8']},
            'profile':{'store-selected':True},'proxy-providers':providers,'proxy-groups':groups,
            'rules':routing_rules(config)}


def generate():
    config = settings()
    if not config['subscriptions']:
        raise Failure('Add a subscription to get started.')
    DATA.mkdir(parents=True,mode=0o700,exist_ok=True)
    candidate = DATA/'candidate.json'
    private_json(candidate,core_config(config))
    result = execute([str(CORE),'-t','-d',str(DATA),'-f',str(candidate)],timeout=40)
    if result.returncode:
        # Core validation errors can contain secrets. Keep them private.
        private_json(DATA/'validation-error.json',{'detail':result.stdout+result.stderr})
        candidate.unlink(missing_ok=True)
        raise Failure('The core rejected the subscription configuration; previous settings were kept.')
    os.replace(candidate,DATA/'config.json')


def service(action):
    result = execute(['systemctl','--no-ask-password',action,UNIT],timeout=35)
    if result.returncode:
        raise Failure('Could not '+action+' the whole-computer tunnel. Run the one-time TUN setup from the installer.')


def is_active():
    return execute(['systemctl','is-active',UNIT],timeout=3).returncode == 0


PROXY_KEYS = [('org.gnome.system.proxy','mode'),('org.gnome.system.proxy','ignore-hosts'),
              ('org.gnome.system.proxy.http','host'),('org.gnome.system.proxy.http','port'),
              ('org.gnome.system.proxy.https','host'),('org.gnome.system.proxy.https','port'),
              ('org.gnome.system.proxy.socks','host'),('org.gnome.system.proxy.socks','port')]


def proxy_values(port):
    return ["'manual'", "['localhost', '127.0.0.0/8', '::1']", "'127.0.0.1'", str(port),
            "'127.0.0.1'", str(port), "'127.0.0.1'", str(port)]


def system_proxy(enable):
    backup = CONFIG/'previous-proxy.json'
    if not shutil.which('gsettings'):
        return 'SOCKS/HTTP proxy ready; system proxy settings are unavailable.'
    if enable:
        if not backup.exists():
            old=[]
            for schema,key in PROXY_KEYS:
                result=execute(['gsettings','get',schema,key])
                if result.returncode: return 'Proxy ready; this desktop does not expose system proxy settings.'
                old.append(result.stdout.strip())
            private_json(backup, {'old':old,'owned':proxy_values(settings()['port'])})
        state=json.loads(backup.read_text())
        for (schema,key),value in reversed(list(zip(PROXY_KEYS,state['owned']))):
            if execute(['gsettings','set',schema,key,value]).returncode:
                raise Failure('Core started, but system proxy settings could not be applied.')
    elif backup.exists():
        state=json.loads(backup.read_text())
        # Restore only keys still carrying our values, preserving intervening changes.
        for (schema,key),old,owned in zip(PROXY_KEYS,state['old'],state['owned']):
            current=execute(['gsettings','get',schema,key]).stdout.strip()
            if current == owned:
                execute(['gsettings','set',schema,key,old])
        backup.unlink()
    return ''


def start():
    if not is_active():
        if any(not (DATA/'providers'/(s['id']+'.yaml')).exists() for s in settings()['subscriptions']):
            refresh_subscriptions()
        generate()
        service('start')
    for _ in range(40):
        try:
            api('/version')
            if not tunnel_active(): raise Failure('Tunnel is not ready')
            system_proxy(False)
            return
        except Failure:
            time.sleep(.25)
    service('stop')
    raise Failure('The TUN interface did not become ready. The service was stopped to restore routing.')


def stop():
    # Restore the desktop first so applications are not left pointing at a dead listener.
    system_proxy(False)
    service('stop')
    for _ in range(20):
        if not (Path('/sys/class/net')/TUN_DEVICE).exists(): return 'Disconnected; normal routing restored'
        time.sleep(.1)
    raise Failure('Service stopped, but the tunnel interface has not disappeared yet.')


def proxy_rows(proxies, selected):
    rows=[]
    for name,item in proxies.items():
        if item.get('type') in ('Direct','Reject','RejectDrop','Pass','PassRule','Compatible') or name in (AUTO, SELECT, 'GLOBAL', 'DIRECT', 'REJECT', 'COMPATIBLE','PASS','PASS-RULE','REJECT-DROP') or item.get('all') is not None:
            continue
        history=item.get('history') or []
        delay=history[-1].get('delay',0) if history else None
        rows.append(dict(id=name,name=name,protocol=item.get('type',''),delay=delay,
                         alive=bool(item.get('alive')) and bool(delay),selected=name==selected,
                         tested=bool(history)))
    rows.sort(key=lambda row:(0 if row['alive'] else 1, row['delay'] or 999999,row['name']))
    return rows


def tunnel_active():
    if not (Path('/sys/class/net')/TUN_DEVICE).exists(): return False
    try:
        tun=api('/configs').get('tun',{})
        return bool(tun.get('enable')) and tun.get('device')==TUN_DEVICE
    except Failure:
        return False


def status():
    config=settings()
    result=dict(running=False,ready=False,auto=True,selected='',delay=None,port=config['port'],
                servers=[],subscriptions=[dict(id=s['id'],name=s['name']) for s in config['subscriptions']],
                bypass=config.get('bypass',[]),healthy=0,total=0,mode='Whole computer',tunActive=False,error='')
    try:
        proxies=api('/proxies')['proxies']
        for provider in api('/providers/proxies').get('providers',{}).values():
            for node in provider.get('proxies',[]):
                if node.get('name'): proxies[node['name']]=node
        choice=proxies.get(SELECT,{}).get('now',AUTO)
        selected=proxies.get(AUTO,{}).get('now','') if choice==AUTO else choice
        rows=proxy_rows(proxies,selected)
        selected_row=next((r for r in rows if r['id']==selected),{})
        tun_active=tunnel_active()
        result.update(running=True,tunActive=tun_active,ready=bool(selected_row.get('alive')) and tun_active,auto=choice==AUTO,selected=selected,
                      delay=selected_row.get('delay'),servers=rows,healthy=sum(r['alive'] for r in rows),total=len(rows))
        if not tun_active: result['error']='Whole-computer routing is not active.'
        # Only public metadata is cached; no URLs, passwords or controller token.
        private_json(CONFIG/'last-status.json',result)
    except (Failure,KeyError):
        cache=CONFIG/'last-status.json'
        if cache.exists():
            previous=json.loads(cache.read_text())
            result.update(servers=[dict(r,alive=False,selected=False,delay=None,tested=False) for r in previous.get('servers',[])],total=previous.get('total',0))
        if is_active(): result['error']='Starting core and loading subscriptions…'
    return result


def select(name):
    start()
    available=api('/proxies')['proxies']
    allowed=available.get(SELECT,{}).get('all',[])
    if name not in allowed:
        raise Failure('This server is no longer available. Refresh the list.')
    api('/proxies/'+SELECT,'PUT',{'name':name})
    return 'Automatic lowest latency enabled' if name==AUTO else 'Selected '+name


def test_all():
    start()
    query=urllib.parse.urlencode({'url':TEST_URL,'timeout':5000,'expected':'204'})
    delays=api('/group/'+AUTO+'/delay?'+query,timeout=300)
    good={n:d for n,d in delays.items() if isinstance(d,(int,float)) and d>0 and d<65535}
    if not good: raise Failure('No working servers passed the connection test. Try refreshing subscriptions.')
    # Refreshes AUTO's choice without replacing the user's manual selection.
    return f'Tested servers · {len(good)} working · fastest {min(good.values())} ms'


def refresh_subscriptions():
    active=is_active()
    failed=0
    skipped=0
    for sub in settings()['subscriptions']:
        path=DATA/'providers'/(sub['id']+'.yaml')
        previous=path.read_bytes() if path.exists() else None
        try:
            payload,count=subscriptions.fetch(sub)
            path.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
            temporary=path.with_suffix('.tmp')
            fd=os.open(temporary,os.O_CREAT|os.O_WRONLY|os.O_TRUNC,0o600)
            with os.fdopen(fd,'w') as stream: stream.write(payload)
            os.replace(temporary,path)
            if active: api('/providers/proxies/'+sub['id'],'PUT',timeout=60)
            skipped+=count
        except (Failure,OSError,ValueError):
            failed+=1
            if previous is not None: path.write_bytes(previous)
            else: path.unlink(missing_ok=True)
    if failed: raise Failure(f'{failed} subscription update(s) failed; previous servers were kept.')
    return 'Subscriptions updated'+(f' · {skipped} malformed entries skipped' if skipped else '')


def add_subscription(name,url):
    parts=urllib.parse.urlsplit(url)
    if parts.scheme not in ('https','http') or not parts.hostname or parts.username or parts.password:
        raise Failure('Enter a valid HTTP or HTTPS subscription URL.')
    if not name.strip() or len(name)>80: raise Failure('Use a subscription name between 1 and 80 characters.')
    config=settings()
    if any(s['url']==url for s in config['subscriptions']): raise Failure('This subscription is already added.')
    previous=json.loads(json.dumps(config))
    sub=dict(id=secrets.token_hex(6),name=name.strip(),url=url,userAgent='v2rayN/7.24.9')
    try: payload,_=subscriptions.fetch(sub)
    except (OSError,ValueError): raise Failure('Could not download a supported subscription.') from None
    path=DATA/'providers'/(sub['id']+'.yaml')
    path.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as stream: stream.write(payload)
    config['subscriptions'].append(sub)
    private_json(SETTINGS,config)
    try:
        generate()
        if is_active(): api('/configs','PUT',{'path':str(DATA/'config.json')},timeout=60)
    except Failure:
        private_json(SETTINGS,previous)
        if previous['subscriptions']: generate()
        raise
    return 'Subscription added'


def check():
    if not is_active(): raise Failure('Connect first to test the active server.')
    if not tunnel_active(): raise Failure('Whole-computer routing is not active.')
    result=execute(['curl','--silent','--fail','--max-time','15','--noproxy','*','--proxy','',
                    '--output','/dev/null','--write-out','%{http_code} %{time_total}',TEST_URL])
    if result.returncode or not result.stdout.startswith('204 '): raise Failure('Active server could not reach the internet.')
    return f'Whole-computer route verified · {round(float(result.stdout.split()[1])*1000)} ms'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['status','connect','disconnect','auto','select','test','refresh','add','copy','check','generate','bypass','traffic'])
    parser.add_argument('values', nargs='*')
    args=parser.parse_args()
    try:
        if args.action=='status': value=status()
        elif args.action=='traffic': value=traffic()
        else:
            CONFIG.mkdir(parents=True,mode=0o700,exist_ok=True)
            with (CONFIG/'command.lock').open('w') as lock:
                try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError: raise Failure('Another operation is in progress.')
                if args.action=='connect': start(); message='Whole-computer tunnel connected; automatic server checks are running'
                elif args.action=='disconnect': message=stop()
                elif args.action=='auto': message=select(AUTO)
                elif args.action=='select':
                    if len(args.values)!=1: raise Failure('Choose a server.')
                    message=select(args.values[0])
                elif args.action=='test': message=test_all()
                elif args.action=='refresh': message=refresh_subscriptions()
                elif args.action=='add':
                    # URL is read from stdin; it never appears in process arguments.
                    if len(args.values)!=1: raise Failure('Provide a subscription name.')
                    message=add_subscription(args.values[0],sys.stdin.read(8192).strip())
                elif args.action=='bypass': message=bypass_change(args.values)
                elif args.action=='check': message=check()
                elif args.action=='generate': generate(); message='Core configuration validated'
                elif args.action=='copy':
                    result=subprocess.run(['wl-copy','--',f'socks5h://127.0.0.1:{settings()["port"]}'],capture_output=True,timeout=5)
                    if result.returncode: raise Failure('Clipboard unavailable')
                    message='Proxy address copied'
                value=dict(ok=True,message=message)
    except (Failure,OSError,ValueError,KeyError,subprocess.SubprocessError) as error:
        # Never echo arbitrary exceptions: source parsing can contain private URLs.
        value=dict(ok=False,message=str(error) if isinstance(error,Failure) else 'Operation failed. Check the local configuration or service log.')
    print(json.dumps(value,ensure_ascii=False))
    return 1 if value.get('ok') is False else 0

if __name__=='__main__': sys.exit(main())
