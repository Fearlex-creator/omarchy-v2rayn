"""Normalize subscription transport only; protocol interpretation stays in Mihomo."""
import base64
import urllib.parse
import urllib.request

SUPPORTED = ('ss://','vmess://','vless://','trojan://','hysteria2://','hy2://','tuic://','socks5://','http://','https://','anytls://')

def decode64(value):
    return base64.urlsafe_b64decode(value + '=' * (-len(value) % 4)).decode('utf-8')


def normalize(text):
    text=text.strip().lstrip('\ufeff')
    if text.startswith('proxies:') or text.startswith('{'):
        # YAML/JSON proxy-provider documents are interpreted by the core.
        return text,0
    if not any(line.strip().startswith(SUPPORTED) for line in text.splitlines()):
        try: text=decode64(''.join(text.split()))
        except (ValueError,UnicodeError): raise ValueError('Unrecognized subscription format') from None
    result=[]
    skipped=0
    seen=set()
    for line in text.splitlines():
        line=line.strip()
        if not line or line.startswith('#'): continue
        if not line.startswith(SUPPORTED): skipped+=1;continue
        if line.startswith('ss://'):
            try:
                # Normalize plain, SIP002 and legacy SS credentials to one format.
                body=line[5:]
                fragment=''
                if '#' in body: body,fragment=body.split('#',1)
                if '@' not in body:
                    body=decode64(body)
                auth,endpoint=body.rsplit('@',1)
                auth=urllib.parse.unquote(auth)
                if ':' not in auth: auth=decode64(auth)
                method,password=auth.split(':',1)
                if not method or not password or not method.isascii(): raise ValueError()
                auth=base64.urlsafe_b64encode((method+':'+password).encode()).decode().rstrip('=')
                line='ss://'+auth+'@'+endpoint+('#'+fragment if fragment else '')
            except (ValueError,UnicodeError): skipped+=1;continue
        if line not in seen: result.append(line);seen.add(line)
    if not result: raise ValueError('Subscription contained no supported servers')
    return '\n'.join(result)+'\n',skipped


def fetch(sub):
    req=urllib.request.Request(sub['url'],headers={'User-Agent':sub.get('userAgent') or 'v2rayN/7.24.9'})
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req,timeout=30) as response:
        if urllib.parse.urlsplit(response.url).scheme not in ('http','https'): raise ValueError('Invalid redirect')
        body=response.read(20*1024*1024+1)
        if len(body)>20*1024*1024: raise ValueError('Subscription too large')
    return normalize(body.decode('utf-8'))
