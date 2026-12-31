#!/usr/bin/env python3
"""Refresh GEMS without executing anything from discovered repositories."""
import argparse, datetime as dt, json, os, re, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from html.parser import HTMLParser
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data'
CATALOG=ROOT/'site/data/games.json'
TOKEN=os.environ.get('GH_TOKEN','')
REPO=os.environ.get('GITHUB_REPOSITORY','arashrasoulzadeh/gems')
QUERIES=[
    'topic:browser-game topic:ai-generated stars:>=2',
    'topic:game topic:vibe-coding stars:>=2',
    '"built with Claude" game in:description,readme stars:>=2',
    '"made with ChatGPT" game in:description,readme stars:>=2',
    '"built with Codex" game in:description,readme stars:>=2',
    '"made with Gemini" game in:description,readme stars:>=2',
    'topic:ai-generated topic:game stars:>=3',
]
CURATED=[('JackChen-me/awesome-gpt-6.3-astra-games','GPT-6.3 Astra'),('JackChen-me/awesome-claude-opus-5.6-games','Claude Opus 5.6')]
GENRES={'action':'Action','shooter':'Action','survival':'Action','adventure':'Adventure','simulation':'Simulation','strategy':'Strategy','racing':'Racing','rpg':'RPG','puzzle':'Puzzle','sports':'Sports','arcade':'Arcade','platformer':'Arcade'}
# Only record AI credits when creator documentation connects a tool/model to development.
CREDIT=re.compile(r'(?i)(?:built|made|created|developed|coded|implemented|written|programmed|generated|vibe.?coded|designed)(?:[\w\s,–—-]{0,40})?\s+(?:with|using|by|through)\s+|(?:code|coding|development|implementation)\s*[:—-]\s*')
MODEL=re.compile(r'(?i)\b(?:Claude(?:\s+(?:Opus|Sonnet|Haiku|Fable)(?:\s+\d+(?:\.\d+)*)?)?|(?:GPT[- ]?\d+(?:\.\d+)*(?:\s+(?:Astra|Sol|Instant|Thinking))?|ChatGPT|GPT)|Gemini(?:\s+\d+(?:\.\d+)*(?:\s+(?:Pro|Flash|Argon|Ultra))?)?|DeepSeek(?:\s+[RV]\d+(?:\.\d+)*)?|Codex|Cursor)\b')
def now():return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace('+00:00','Z')
def read(path,default=None):
    try:return json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:return default
def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');temp.replace(path)
def https(v):
    if not isinstance(v,str) or len(v)>1000 or any(ord(c)<32 for c in v):return None
    try:
        x=urllib.parse.urlsplit(v.strip())
        if x.scheme=='https' and x.hostname and not x.username and not x.password:return v.strip()
    except ValueError:pass
def key(url):
    u=urllib.parse.urlsplit(url);return (u.netloc.lower()+u.path.rstrip('/')).lower()+('?' + u.query if u.query else '')
def clean(v,n=240):
    return re.sub(r'\s+',' ',v).strip()[:n] if isinstance(v,str) else ''
def strings(v,n=8):
    return list(dict.fromkeys(clean(x,100) for x in v if clean(x,100)))[:n] if isinstance(v,list) else []
def normalize(g,origin='manual'):
    if not isinstance(g,dict):return None
    play=https(g.get('playUrl'));evidence=https(g.get('evidenceUrl'));title=clean(g.get('title'),120)
    if not play or not evidence or not title:return None
    result={'id':key(play),'title':title,'creator':clean(g.get('creator'),100) or 'Unknown creator','description':clean(g.get('description')),'playUrl':play,'evidenceUrl':evidence,'models':strings(g.get('models')),'tools':strings(g.get('tools')),'genre':clean(g.get('genre'),40) or 'Other','origin':origin,'addedAt':clean(g.get('addedAt'),40) or '2026-12-31T00:00:00Z','featured':bool(g.get('featured'))}
    for f in ['sourceUrl','imageUrl']:
        if https(g.get(f)):result[f]=https(g[f])
    for f in ['license','recognition']:
        if clean(g.get(f),100):result[f]=clean(g[f],100)
    if type(g.get('stars')) is int and g['stars']>=0:result['stars']=g['stars']
    if type(g.get('issue')) is int:result['issue']=g['issue']
    return result
def api(endpoint,accept='application/vnd.github+json'):
    assert endpoint.startswith('/')
    req=urllib.request.Request('https://api.github.com'+endpoint,headers={'Accept':accept,'User-Agent':'GEMS-Catalog','X-GitHub-Api-Version':'2022-11-28',**({'Authorization':'Bearer '+TOKEN} if TOKEN else {})})
    with urllib.request.urlopen(req,timeout=20) as r:
        body=r.read(2_000_000)
        return body.decode('utf-8',errors='replace') if accept.endswith('raw+json') else json.loads(body)
def credits(text):
    result=[];tools=[]
    for line in text.splitlines():
        if len(line)>800:continue
        for match in CREDIT.finditer(line):
            part=line[match.end():match.end()+130]
            first=MODEL.match(part.lstrip(' *`_['))
            if not first:continue
            for found in MODEL.finditer(part[:first.end()+80]):
                label=found.group().strip()
                if label.lower() in ('cursor','codex','chatgpt'):
                    tools.append({'cursor':'Cursor','codex':'Codex','chatgpt':'ChatGPT'}[label.lower()])
                elif label.lower() in ('claude','gemini','gpt','deepseek'):result.append(label.capitalize()+' (version unspecified)')
                else:result.append(label)
    if not result and tools:result=['Model unspecified']
    return strings(result),strings(tools)
def candidate(r,readme,previous):
    if r.get('private') or r.get('fork') or r.get('archived') or r.get('disabled'):return None
    description=clean(r.get('description'),240);name=r.get('name','');topics=r.get('topics') or []
    build_only=bool(re.search(r'\b(?:built files|build.only|compiled build|deployment only|holds the built game)\b',description+' '+readme[:2000],re.I))
    if not re.search(r'\b(game|gaming|rpg|simulator|arcade|platformer|roguelike|racing|puzzle)\b',' '.join([name,description,*topics]),re.I):return None
    if re.search(r'\b(awesome|template|starter|toolkit|engine|framework|collection|directory|catalog|library|sdk|plugin|generator|benchmark)\b',name+' '+description,re.I):return None
    play=https(r.get('homepage'))
    if not play:
        links=re.findall(r'(?im)^.{0,45}(?:play(?: now| online| the game)?|live demo)\s*[:：]?\s*\]?\(?\s*(https://[^\s)>]+)',readme)
        play=next((https(x) for x in links if https(x)),None)
    if not play:return None
    if urllib.parse.urlsplit(play).hostname in {'github.com','www.github.com','youtube.com','www.youtube.com','youtu.be','x.com','twitter.com','docs.google.com'}:return None
    models,tools=credits(description+'\n'+readme[:100000])
    if not models:return None
    heading=re.search(r'(?m)^#\s+([^\n]{1,110})$',readme)
    title=clean(heading.group(1).strip('#* `') if heading else name.replace('-',' ').replace('_',' '),120)
    genre=next((label for term,label in GENRES.items() if re.search(r'\b'+term+r'\b',' '.join(topics)+' '+description,re.I)),'Other')
    old=previous.get(key(play),{})
    return normalize({'title':title,'creator':r['owner']['login'],'description':description or 'A browser game with AI development credit in its README.','playUrl':play,'sourceUrl':None if build_only else r['html_url'],'evidenceUrl':r['html_url'],'models':models,'tools':tools,'genre':genre,'stars':r.get('stargazers_count',0),'license':(r.get('license') or {}).get('spdx_id',''),'addedAt':old.get('addedAt') or now()},'discovered')
class CuratedHTML(HTMLParser):
    """Read factual links/credits only from CC0 curated README table cells."""
    def __init__(self):
        super().__init__(convert_charrefs=True);self.cells=[];self.cell=None;self.anchor=None
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=='td':self.cell=[]
        elif tag=='a' and self.cell is not None:self.anchor=[attrs.get('href',''),'']
    def handle_data(self,data):
        if self.anchor is not None:self.anchor[1]+=data
    def handle_endtag(self,tag):
        if tag=='a' and self.anchor is not None:
            if self.cell is not None:self.cell.append(self.anchor)
            self.anchor=None
        elif tag=='td' and self.cell is not None:
            self.cells.append(self.cell);self.cell=None
def curate(readme,repo,model,previous):
    parser=CuratedHTML();parser.feed(readme);found={}
    for cell in parser.cells:
        play=next((https(u) for u,t in cell if clean(t).lower()=='play' and https(u)),None)
        if not play or urllib.parse.urlsplit(play).hostname in {'x.com','twitter.com','youtube.com','youtu.be','github.com'}:continue
        detail=next(((u,clean(t,120)) for u,t in cell if https(u) and 'agentplugins.pro/ai-games/' in u and clean(t) and clean(t).lower() not in ('play','prompt')),None)
        if not detail:continue
        link,title=detail
        # Model lists can contain comparison experiments; only collect their explicit Play entries.
        creator=next((clean(t,100) for u,t in cell if urllib.parse.urlsplit(u).hostname in {'x.com','twitter.com'} and clean(t) and clean(t).lower() not in ('view on x','post','original post')),None)
        if not creator:continue
        genre=next((label for term,label in GENRES.items() if re.search(r'\b'+term+r'\b',title,re.I)),'Other')
        if re.search(r'\b(race|driving|driver|rally|car|kart|bike)\b',title,re.I):genre='Racing'
        if re.search(r'\b(flight|surfing|sailing|simulator)\b',title,re.I):genre='Simulation'
        evidence=urllib.parse.urlunsplit(urllib.parse.urlsplit(link)._replace(query='',fragment=''))
        source=next((https(u) for u,t in cell if urllib.parse.urlsplit(u).hostname=='github.com' and clean(t).lower() in ('source','source code','github','code')),None)
        old=previous.get(key(play),{})
        g=normalize({'title':title,'creator':creator,'description':'Playable project credited in the AgentPlugins AI game collection.','playUrl':play,'sourceUrl':source,'evidenceUrl':evidence,'models':[model],'genre':genre,'recognition':'AgentPlugins curated selection','addedAt':old.get('addedAt') or now()},'discovered')
        if g:found[g['id']]=g
    return list(found.values())
def discover(old):
    previous={g['id']:g for g in old if isinstance(g,dict) and 'id' in g};found=dict(previous);errors=0;seen=set()
    for q in QUERIES:
        try:results=api('/search/repositories?'+urllib.parse.urlencode({'q':q+' is:public fork:false archived:false','sort':'stars','order':'desc','per_page':25})).get('items',[])
        except Exception as e:print('Search failed:',type(e).__name__,file=sys.stderr);errors+=1;continue
        for r in results:
            if r['id'] in seen:continue
            seen.add(r['id'])
            try:
                readme=api('/repos/'+r['full_name']+'/readme','application/vnd.github.raw+json')
                g=candidate(r,readme,previous)
                if g:found[g['id']]=g
            except urllib.error.HTTPError as e:
                if e.code!=404:errors+=1
            except Exception as e:errors+=1;print('Candidate error:',type(e).__name__,file=sys.stderr)
    for repo,model in CURATED:
        try:
            readme=api('/repos/'+repo+'/readme','application/vnd.github.raw+json')
            entries=curate(readme,repo,model,previous)
            if not entries:errors+=1
            for g in entries:
                # Prefer direct creator repository metadata over third-party curated metadata.
                if g['id'] not in found or found[g['id']].get('recognition')=='AgentPlugins curated selection':
                    found[g['id']]=g
        except Exception as e:errors+=1;print('Curated source failed:',repo,type(e).__name__,file=sys.stderr)
    return list(found.values()), 'partial' if errors else 'success'
def parse_issue(issue):
    if not str(issue.get('title','')).startswith('[Game] ') or issue.get('pull_request'):return None
    match=re.search(r'```json\s*([\s\S]{1,12000}?)\s*```',issue.get('body') or '')
    if not match:return None
    try:g=json.loads(match.group(1))
    except (ValueError,TypeError):return None
    if not isinstance(g,dict):return None
    g={k:g[k] for k in ('title','creator','description','playUrl','sourceUrl','evidenceUrl','models','tools','genre') if k in g}
    g.update(issue=issue.get('number'),addedAt=now())
    return normalize(g) if strings(g.get('models')) else None
def import_issues(manual):
    known={g.get('issue') for g in manual if g.get('issue')};keys={key(g['playUrl']) for g in manual if https(g.get('playUrl'))};issues=[]
    # Owner-created open issues are explicitly authorized; community entries are accepted
    # only on a maintainer's approved-label event, never merely by user-submitted JSON.
    try:
        for page in range(1,6):
            batch=api(f'/repos/{REPO}/issues?state=open&per_page=100&page={page}')
            issues.extend(i for i in batch if i.get('author_association')=='OWNER')
            if len(batch)<100:break
    except Exception as e:print('Could not list owner issues:',type(e).__name__,file=sys.stderr)
    if os.environ.get('GITHUB_EVENT_NAME')=='issues' and os.environ.get('GITHUB_EVENT_PATH'):
        event=read(Path(os.environ['GITHUB_EVENT_PATH']),{})
        if event.get('action')=='labeled' and event.get('label',{}).get('name')=='approved':
            issue=event.get('issue',{})
            if issue:issues.append(issue)
    for i in issues:
        if i.get('number') in known:continue
        g=parse_issue(i)
        if g and g['id'] not in keys:manual.append(g);keys.add(g['id']);known.add(g['issue'])
    return manual
def merge(manual,discovered,excluded):
    items={};blocked={key(u) for u in excluded if https(u)}
    # Manual records take precedence; duplicate source repositories are also suppressed.
    seen_sources=set()
    for group,origin in ((manual,'manual'),(discovered,'discovered')):
        for raw in group:
            g=normalize(raw,origin)
            if not g or g['id'] in blocked or g['id'] in items:continue
            source=key(g['sourceUrl']) if g.get('sourceUrl') else ''
            if source and source in seen_sources:continue
            if source:seen_sources.add(source)
            items[g['id']]=g
    return sorted(items.values(),key=lambda g:(not g.get('featured'),-(g.get('stars',-1)),g['title'].lower()))
def main():
    p=argparse.ArgumentParser();p.add_argument('--local',action='store_true',help='Build offline fixture without changing discovery timestamp');p.add_argument('--skip-discovery',action='store_true');args=p.parse_args()
    manual=read(DATA/'manual.json',[]);discovered=read(DATA/'discovered.json',[]);excluded=read(DATA/'excluded.json',[])
    previous=read(CATALOG,{}) or {};updated=previous.get('updatedAt');status=previous.get('discoveryStatus','not-run')
    if not args.local:
        manual=import_issues(manual);write(DATA/'manual.json',manual)
        if not args.skip_discovery:
            discovered,status=discover(discovered);write(DATA/'discovered.json',discovered);updated=now()
    games=merge(manual,discovered,excluded)
    write(CATALOG,{'updatedAt':updated,'discoveryStatus':status,'games':games})
    print(f'{len(games)} games; discovery: {status}')
if __name__=='__main__':main()
