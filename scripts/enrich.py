"""Refresh public GitHub counts and game link preview metadata; never execute games."""
import datetime as dt, ipaddress, socket, re, urllib.request, urllib.parse, urllib.error
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from update import api, read, write, DATA, https, now

def repo_name(g):
    for url in (g.get('repoUrl'),g.get('sourceUrl')):
        if not https(url):continue
        u=urllib.parse.urlsplit(url);parts=u.path.strip('/').split('/')
        if u.hostname=='github.com' and len(parts)>=2 and re.fullmatch(r'[\w.-]+/[\w.-]+','/'.join(parts[:2])):return '/'.join(parts[:2])
    u=urllib.parse.urlsplit(g['playUrl']);parts=u.path.strip('/').split('/')
    if u.hostname and u.hostname.endswith('.github.io') and len(parts)>=1:
        owner=u.hostname[:-10];repo=parts[0] or u.hostname
        if re.fullmatch(r'[\w.-]+/[\w.-]+',owner+'/'+repo):return owner+'/'+repo
    return None

def age(entry):
    try:return (dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(entry['checkedAt'].replace('Z','+00:00'))).total_seconds()/3600
    except (KeyError,ValueError,TypeError):return 999999

def fetch_repo(name):
    try:
        r=api('/repos/'+name)
        if r.get('private') or not r.get('html_url'):return {}
        fields={'repoUrl':r['html_url'],'stars':r.get('stargazers_count'),'forks':r.get('forks_count'),'language':r.get('language'),'license':(r.get('license') or {}).get('spdx_id'),'githubUpdatedAt':r.get('pushed_at'),'statsUpdatedAt':now()}
        return {k:v for k,v in fields.items() if v is not None and v!='NOASSERTION'}
    except Exception:return {}

def public_url(url):
    if not https(url):return False
    try:
        u=urllib.parse.urlsplit(url)
        if u.port not in (None,443) or not u.hostname or '.' not in u.hostname:return False
        return all(ipaddress.ip_address(a[4][0]).is_global for a in socket.getaddrinfo(u.hostname,443,type=socket.SOCK_STREAM))
    except (ValueError,OSError):return False

class PublicRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not public_url(newurl):raise ValueError('Non-public redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

class Preview(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.image=None;self.twitter=None
    def handle_starttag(self,tag,attrs):
        if tag!='meta':return
        a=dict(attrs);name=(a.get('property') or a.get('name') or '').lower();value=a.get('content')
        if name=='og:image' and value and not self.image:self.image=value
        if name=='twitter:image' and value and not self.twitter:self.twitter=value

def fetch_preview(url):
    # Metadata only. HTTPS public destinations, no authentication, bounded reads.
    if not public_url(url):return {}
    try:
        request=urllib.request.Request(url,headers={'User-Agent':'GEMS-Preview/1.0 (game link catalog)','Accept':'text/html'})
        with urllib.request.build_opener(PublicRedirect()).open(request,timeout=5) as response:
            if 'text/html' not in response.headers.get('Content-Type',''):return {}
            parser=Preview();parser.feed(response.read(180_000).decode('utf-8','replace'))
            image=urllib.parse.urljoin(response.geturl(),parser.image or parser.twitter or '')
            if (parser.image or parser.twitter) and public_url(image):
                return {'imageUrl':image,'imageSourceUrl':url,'imageCredit':'Game site link preview'}
    except Exception:pass
    return {}

def enrich(games,local=False,skip=False):
    cache=read(DATA/'metadata.json',{}) or {};repos=cache.setdefault('repos',{});previews=cache.setdefault('previews',{})
    names={n.lower():n for g in games if (n:=repo_name(g))}
    if not local:
        wanted=[(k,n) for k,n in names.items() if age(repos.get(k,{}))>=5.5]
        with ThreadPoolExecutor(max_workers=8) as pool:
            for (k,n),value in zip(wanted,pool.map(fetch_repo,[n for k,n in wanted])):
                repos[k]={'checkedAt':now(),'value':value or repos.get(k,{}).get('value',{})}
        # Prefer explicitly published gallery images; try game-specific site metadata otherwise.
        urls=list(dict.fromkeys(g['playUrl'] for g in games if not g.get('imageUrl') and age(previews.get(g['playUrl'],{}))>=168))
        urls=urls[:180]
        with ThreadPoolExecutor(max_workers=16) as pool:
            for url,value in zip(urls,pool.map(fetch_preview,urls)):
                previews[url]={'checkedAt':now(),'value':value or previews.get(url,{}).get('value',{})}
        write(DATA/'metadata.json',cache)
    for g in games:
        name=repo_name(g)
        if name:g.update(repos.get(name.lower(),{}).get('value',{}))
        if not g.get('imageUrl'):g.update(previews.get(g['playUrl'],{}).get('value',{}))
    print('Metadata:',sum(bool(g.get('imageUrl')) for g in games),'preview links;',sum('forks' in g for g in games),'repositories with fork counts')
    return games
