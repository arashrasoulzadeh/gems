"""Publish static, crawlable game pages and AI-readable catalog alongside the UI."""
import argparse, hashlib, html, json, shutil, urllib.parse, datetime as dt
from pathlib import Path
from email.utils import format_datetime
from update import https, ROOT
BASE='https://meetarash.ir/gems/'
REPO='https://github.com/arashrasoulzadeh/gems'
SPONSOR='https://takhfifbazaar.ir/?utm_source=gems&utm_medium=referral&utm_campaign=ai_games'
def esc(v):return html.escape(str(v or ''),quote=True)
def href(url):return esc(https(url) or '#')
def link(label,url,cls=''):
    return f'<a class="{esc(cls)}" href="{href(url)}" target="_blank" rel="noopener noreferrer">{esc(label)}</a>' if https(url) else ''
def external_image(g,cls=''):
    if not https(g.get('imageUrl')):return ''
    return f'<img class="{esc(cls)}" src="{href(g["imageUrl"])}" alt="{esc(g["title"])} preview" loading="lazy" decoding="async" referrerpolicy="no-referrer">'
def path(g):return 'game/'+g['slug']+'/'
def absolute(g):return BASE+path(g)
def repo_stats(g):
    out=[]
    if type(g.get('stars')) is int:out.append('★ '+f'{g["stars"]:,}')
    if type(g.get('forks')) is int:out.append('⑂ '+f'{g["forks"]:,}')
    return ' · '.join(out)
def tag(v,cls=''):return f'<span class="tag {cls}">{esc(v)}</span>'
def card(g):
    img=external_image(g);host=urllib.parse.urlsplit(g['playUrl']).hostname
    labels=''.join(tag(m,'model') for m in g['models'])+tag(g['engine']) if g.get('engine') else ''.join(tag(m,'model') for m in g['models'])
    metrics=repo_stats(g)
    stats=link(metrics,g.get('repoUrl') or g.get('sourceUrl'),'stats') if metrics else ''
    if metrics and not stats:stats=f'<span class="stats">{esc(metrics)}</span>'
    return f'''<article class="card"><div class="cover {'has-image' if img else ''}" data-symbol="◆">{img}<span class="genre">{esc(g['genre'])}</span>{'' if img else '<span class="cover-label">No preview</span>'}</div><div class="card-body"><h3 class="card-title"><a href="{path(g)}">{esc(g['title'])}</a></h3><div class="creator">{esc(g['creator'])}</div><div class="tags">{labels}</div><div class="meta">{link(host+' ↗',g['playUrl'],'host')}{stats}</div><div class="actions">{link('▶ Play',g['playUrl'],'btn primary')}{link('⌘ Source',g.get('sourceUrl'),'btn secondary')}<a href="{path(g)}" class="btn secondary details">Details</a></div></div></article>'''
def jsonld(data):
    return '<script type="application/ld+json">'+json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')+'</script>'
def game_schema(g):
    schema={'@context':'https://schema.org','@type':'VideoGame','name':g['title'],'description':g.get('description') or 'Playable AI-built game.','url':absolute(g),'sameAs':g['playUrl'],'gamePlatform':'Web browser','genre':g.get('subgenre') or g['genre'],'creator':{'@type':'Thing','name':g['creator']},'keywords':', '.join(g['models']+g.get('tools',[])),'citation':g['evidenceUrl']}
    if https(g.get('imageUrl')):schema['image']=g['imageUrl']
    return schema
def detail_page(g,css):
    description=g.get('description') or 'A playable AI-built game.'
    rows=[('AI model',esc(', '.join(g['models']) or 'Unspecified')),('Creator',esc(g['creator'])),('Genre',esc(g.get('subgenre') or g['genre'])),('Game website',link(g['playUrl'],g['playUrl'])),('AI credit',link('View attribution',g['evidenceUrl']))]
    for label,field in [('Engine','engine'),('AI tools','tools'),('License','license'),('Collection','recognition'),('Repository language','language'),('Repository updated','githubUpdatedAt'),('Stats refreshed','statsUpdatedAt')]:
        v=g.get(field)
        if v:rows.append((label,esc(', '.join(v) if isinstance(v,list) else v)))
    if g.get('sourceUrl'):rows.append(('Source code',link(g['sourceUrl'],g['sourceUrl'])))
    elif g.get('repoUrl'):rows.append(('Related repository',link(g['repoUrl'],g['repoUrl'])))
    else:rows.append(('Source code','Not listed'))
    if 'stars' in g:rows.append(('GitHub stars',f'{g["stars"]:,}'))
    if 'forks' in g:rows.append(('GitHub forks',f'{g["forks"]:,}'))
    rowhtml=''.join(f'<dt>{esc(k)}</dt><dd>{v}</dd>' for k,v in rows)
    ogimg=f'<meta property="og:image" content="{href(g["imageUrl"])}">' if g.get('imageUrl') else ''
    credit=f'<p class="credit">Preview: {link(g.get("imageCredit") or "Published game preview",g.get("imageSourceUrl") or g["playUrl"])}. Image belongs to its respective creator or publisher.</p>' if g.get('imageUrl') else '<p class="credit">No game preview is currently listed.</p>'
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(g['title'])} — AI game | GEMS</title><meta name="description" content="{esc(description+' AI model: '+', '.join(g['models'])+'. Play online and explore source information.')}"><link rel="canonical" href="{absolute(g)}"><meta property="og:type" content="website"><meta property="og:title" content="{esc(g['title'])} | GEMS"><meta property="og:description" content="{esc(description)}"><meta property="og:url" content="{absolute(g)}">{ogimg}<meta name="twitter:card" content="summary_large_image"><link rel="stylesheet" href="../../{css}">{jsonld(game_schema(g))}</head><body><header class="top"><div class="wrap nav"><a class="brand" href="../../"><span class="brand-gem">◆</span> GEMS<span class="brand-dot">.</span></a><nav><a href="../../#games">Explore</a><a href="{REPO}">GitHub ↗</a></nav></div></header><main class="wrap detail-main"><a class="back" href="../../#games">← Back to all games</a><h1>{esc(g['title'])}</h1><p class="detail-description">{esc(description)}</p><div class="tags">{''.join(tag(m,'model') for m in g['models'])}</div><div class="detail-actions">{link('▶ Play game',g['playUrl'],'btn primary')}{link('⌘ Source code',g.get('sourceUrl'),'btn secondary')}{link('AI credit ↗',g['evidenceUrl'],'btn secondary')}</div>{external_image(g,'detail-image')}{credit}<dl>{rowhtml}</dl><p class="credit">GitHub counts refer to the linked repository, which may contain multiple games. Model claims are attributed to the cited sources, not independently benchmarked.</p></main><footer class="footer"><div class="wrap footer-inner"><a class="brand" href="../../"><span class="brand-gem">◆</span> GEMS<span class="brand-dot">.</span></a><div class="footer-links"><a href="https://meetarash.ir/">By Arash Rasoulzadeh</a><a href="{esc(SPONSOR)}">تخفیف‌بازار ↗</a></div></div></footer></body></html>'''
def build(root):
    data=json.loads((root/'data/games.json').read_text());games=data['games']
    if len({g['slug'] for g in games})!=len(games):raise ValueError('Duplicate game slugs')
    hashes={}
    for filename in ('app.js','style.css'):
        p=root/filename;content=p.read_bytes();hashed=p.stem+'.'+hashlib.sha256(content).hexdigest()[:12]+p.suffix
        (root/hashed).write_bytes(content);hashes[filename]=hashed
    ordered=sorted(games,key=lambda g:(not g.get('featured'),not g.get('imageUrl'),-g.get('stars',-1),g['title'].casefold()))
    if (root/'game').exists():shutil.rmtree(root/'game')
    for g in ordered:
        p=root/path(g);p.mkdir(parents=True,exist_ok=True);(p/'index.html').write_text(detail_page(g,hashes['style.css']),encoding='utf-8')
    picks=[g for g in ordered if https(g.get('imageUrl'))][:3] or ordered[:3]
    hero=''.join(f'<a class="hero-tile" href="{path(g)}">{external_image(g)}<span><small>{esc(g["models"][0] if g["models"] else "AI-built game")}</small>{esc(g["title"])}</span></a>' for g in picks)
    schema={'@context':'https://schema.org','@type':'CollectionPage','name':'GEMS — AI games','url':BASE,'description':'Living catalog of playable AI-built games, with creator and model credits.','mainEntity':{'@type':'ItemList','numberOfItems':len(games),'itemListElement':[{'@type':'ListItem','position':i+1,'name':g['title'],'url':absolute(g)} for i,g in enumerate(ordered)]}}
    seo=jsonld(schema)+(f'<meta property="og:image" content="{href(picks[0]["imageUrl"])}">' if picks and picks[0].get('imageUrl') else '')
    vals={'SEO':seo,'HERO':hero,'TOTAL':str(len(games)),'SOURCES':str(sum(bool(g.get('sourceUrl')) for g in games)),'MODELS':str(len({m for g in games for m in g['models']})),'IMAGES':str(sum(bool(g.get('imageUrl')) for g in games)),'UPDATED':esc((data.get('updatedAt') or 'Not yet refreshed').replace('T',' ').replace('Z',' UTC')),'CARDS':''.join(card(g) for g in ordered)}
    index=root/'index.html';text=index.read_text()
    for k,v in vals.items():text=text.replace('<!-- '+k+' -->',v)
    for old,new in hashes.items():text=text.replace('"'+old+'"','"'+new+'"')
    index.write_text(text,encoding='utf-8')
    urls=[BASE]+[absolute(g) for g in ordered]+[BASE+'llms.txt',BASE+'llms-full.txt']
    (root/'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+''.join('<url><loc>'+esc(u)+'</loc></url>' for u in urls)+'</urlset>\n')
    (root/'robots.txt').write_text('User-agent: *\nAllow: /gems/\nSitemap: '+BASE+'sitemap.xml\n')
    lines=['# GEMS — AI games','',f'> {len(games)} playable games credited to AI development. Refreshed every six hours.','',f'- [Full catalog in Markdown]({BASE}llms-full.txt)',f'- [Machine-readable JSON]({BASE}data/games.json)',f'- [Sitemap]({BASE}sitemap.xml)',f'- [Feed]({BASE}feed.xml)','','## Interpretation','Source and model claims link to attribution. GitHub counts describe repositories, not gameplay. Missing values are unknown.']
    (root/'llms.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    full=lines+['','## Games']
    for g in ordered:
        full+=['',f'### {g["title"]}',f'- Game page: {absolute(g)}',f'- Play: {g["playUrl"]}',f'- Creator: {g["creator"]}',f'- AI model: {", ".join(g["models"]) or "Unspecified"}',f'- Genre: {g.get("subgenre") or g["genre"]}',f'- Attribution: {g["evidenceUrl"]}']
        for col,label in [('sourceUrl','Source'),('repoUrl','Repository'),('stars','GitHub stars'),('forks','GitHub forks'),('engine','Engine'),('imageUrl','Preview')]:
            if col in g:full.append(f'- {label}: {g[col]}')
    (root/'llms-full.txt').write_text('\n'.join(full)+'\n',encoding='utf-8')
    rss=[]
    for g in sorted(games,key=lambda g:g.get('addedAt',''),reverse=True)[:100]:
        try:date=format_datetime(dt.datetime.fromisoformat(g['addedAt'].replace('Z','+00:00')))
        except (ValueError,KeyError):date=''
        rss.append(f'<item><title>{esc(g["title"])}</title><link>{absolute(g)}</link><guid isPermaLink="true">{absolute(g)}</guid><description>{esc(g.get("description") or "")}</description>{f"<pubDate>{date}</pubDate>" if date else ""}</item>')
    (root/'feed.xml').write_text('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>GEMS AI Games</title><link>'+BASE+'</link><description>Latest AI-built games</description>'+''.join(rss)+'</channel></rss>',encoding='utf-8')
    print(f'Built {len(games)} static game pages, sitemap, RSS and AI-readable indexes.')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path);args=p.parse_args();root=ROOT/'site'
    if args.output:
        if args.output.exists():shutil.rmtree(args.output)
        shutil.copytree(root,args.output);root=args.output
    build(root)
