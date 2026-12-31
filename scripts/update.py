#!/usr/bin/env python3
"""Refresh GEMS without executing anything from discovered repositories."""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
from html.parser import HTMLParser
from pathlib import Path

from common import CATALOG, DATA, REPO, api, clean, https, key, normalize, now, read, strings, write
from enrich import enrich

QUERIES = ['topic:browser-game topic:ai-generated stars:>=2', 'topic:game topic:vibe-coding stars:>=2', '"built with Claude" game in:description,readme stars:>=2', '"made with ChatGPT" game in:description,readme stars:>=2', '"built with Codex" game in:description,readme stars:>=2', '"made with Gemini" game in:description,readme stars:>=2', 'topic:ai-generated topic:game stars:>=2']
CURATED = [('JackChen-me/awesome-gpt-6.3-astra-games', 'GPT-6.3 Astra'), ('JackChen-me/awesome-claude-opus-5.6-games', 'Claude Opus 5.6')]
GENRES = {'action': 'Action', 'shooter': 'Action', 'survival': 'Action', 'adventure': 'Adventure', 'simulation': 'Simulation', 'strategy': 'Strategy', 'racing': 'Racing', 'rpg': 'RPG', 'puzzle': 'Puzzle', 'sports': 'Sports', 'arcade': 'Arcade', 'platformer': 'Arcade'}
CREDIT = re.compile('(?i)(?:built|made|created|developed|coded|implemented|written|programmed|generated|vibe.?coded|designed)(?:[\\w\\s,–—-]{0,40})?\\s+(?:with|using|by|through)\\s+|(?:code|coding|development|implementation)\\s*[:—-]\\s*')
MODEL = re.compile('(?i)\\b(?:Claude(?:\\s+(?:Opus|Sonnet|Haiku|Fable)(?:\\s+\\d+(?:\\.\\d+)*)?)?|(?:GPT[- ]?\\d+(?:\\.\\d+)*(?:\\s+(?:Astra|Sol|Instant|Thinking))?|ChatGPT|GPT)|Gemini(?:\\s+\\d+(?:\\.\\d+)*(?:\\s+(?:Pro|Flash|Argon|Ultra))?)?|DeepSeek(?:\\s+[RV]\\d+(?:\\.\\d+)*)?|Codex|Cursor)\\b')

def credits(text):
    """Extract explicit development credits, not AI gameplay features."""
    result = []
    tools = []
    for line in text.splitlines():
        if len(line) > 800:
            continue
        for match in CREDIT.finditer(line):
            part = line[match.end():match.end() + 130]
            first = MODEL.match(part.lstrip(' *`_['))
            if not first:
                continue
            for found in MODEL.finditer(part[:first.end() + 80]):
                label = found.group().strip()
                if label.lower() in ('cursor', 'codex', 'chatgpt'):
                    tools.append({'cursor': 'Cursor', 'codex': 'Codex', 'chatgpt': 'ChatGPT'}[label.lower()])
                elif label.lower() in ('claude', 'gemini', 'gpt', 'deepseek'):
                    result.append(label.capitalize() + ' (version unspecified)')
                else:
                    result.append(label)
    if not result and tools:
        result = ['Model unspecified']
    return (strings(result), strings(tools))

def candidate(r, readme, previous):
    """Accept public, playable game repositories with attributable AI development."""
    if r.get('private') or r.get('fork') or r.get('archived') or r.get('disabled'):
        return None
    description = clean(r.get('description'), 240)
    name = r.get('name', '')
    topics = r.get('topics') or []
    build_only = bool(re.search('\\b(?:built files|build.only|compiled build|deployment only|holds the built game)\\b', description + ' ' + readme[:2000], re.I))
    if not re.search('\\b(game|gaming|rpg|simulator|arcade|platformer|roguelike|racing|puzzle)\\b', ' '.join([name, description, *topics]), re.I):
        return None
    if re.search('\\b(awesome|template|starter|toolkit|engine|framework|collection|directory|catalog|library|sdk|plugin|generator|benchmark)\\b', name + ' ' + description, re.I):
        return None
    play = https(r.get('homepage'))
    if not play:
        links = re.findall('(?im)^.{0,45}(?:play(?: now| online| the game)?|live demo)\\s*[:：]?\\s*\\]?\\(?\\s*(https://[^\\s)>]+)', readme)
        play = next((https(x) for x in links if https(x)), None)
    if not play:
        return None
    if urllib.parse.urlsplit(play).hostname in {'github.com', 'www.github.com', 'youtube.com', 'www.youtube.com', 'youtu.be', 'x.com', 'twitter.com', 'docs.google.com'}:
        return None
    models, tools = credits(description + '\n' + readme[:100000])
    if not models:
        return None
    heading = re.search('(?m)^#\\s+([^\\n]{1,110})$', readme)
    title = clean(heading.group(1).strip('#* `') if heading else name.replace('-', ' ').replace('_', ' '), 120)
    genre = next((label for term, label in GENRES.items() if re.search('\\b' + term + '\\b', ' '.join(topics) + ' ' + description, re.I)), 'Other')
    old = previous.get(key(play), {})
    return normalize({'title': title, 'creator': r['owner']['login'], 'description': description or 'A browser game with AI development credit in its README.', 'playUrl': play, 'sourceUrl': None if build_only else r['html_url'], 'evidenceUrl': r['html_url'], 'models': models, 'tools': tools, 'genre': genre, 'stars': r.get('stargazers_count', 0), 'forks': r.get('forks_count'), 'repoUrl': r['html_url'], 'language': r.get('language'), 'githubUpdatedAt': r.get('pushed_at'), 'license': (r.get('license') or {}).get('spdx_id', ''), 'addedAt': old.get('addedAt') or now(), 'slug': old.get('slug')}, 'discovered')

class CuratedHTML(HTMLParser):
    """Read factual links/credits only from CC0 curated README table cells."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cells = []
        self.cell = None
        self.anchor = None
        self.images = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'td':
            self.cell = []
        elif tag == 'a' and self.cell is not None:
            self.anchor = [attrs.get('href', ''), '']
        elif tag == 'img' and self.anchor and https(attrs.get('src')):
            self.images[self.anchor[0].split('?')[0].rstrip('/')] = attrs['src']

    def handle_data(self, data):
        if self.anchor is not None:
            self.anchor[1] += data

    def handle_endtag(self, tag):
        if tag == 'a' and self.anchor is not None:
            if self.cell is not None:
                self.cell.append(self.anchor)
            self.anchor = None
        elif tag == 'td' and self.cell is not None:
            self.cells.append(self.cell)
            self.cell = None

def curate(readme, repo, model, previous):
    """Import explicit play links and thumbnail attribution from curated lists."""
    parser = CuratedHTML()
    parser.feed(readme)
    found = {}
    for cell in parser.cells:
        play = next((https(u) for u, t in cell if clean(t).lower() == 'play' and https(u)), None)
        if not play or urllib.parse.urlsplit(play).hostname in {'x.com', 'twitter.com', 'youtube.com', 'youtu.be', 'github.com'}:
            continue
        detail = next(((u, clean(t, 120)) for u, t in cell if https(u) and 'agentplugins.pro/ai-games/' in u and clean(t) and (clean(t).lower() not in ('play', 'prompt'))), None)
        if not detail:
            continue
        link, title = detail
        creator = next((clean(t, 100) for u, t in cell if urllib.parse.urlsplit(u).hostname in {'x.com', 'twitter.com'} and clean(t) and (clean(t).lower() not in ('view on x', 'post', 'original post'))), None)
        if not creator:
            continue
        genre = next((label for term, label in GENRES.items() if re.search('\\b' + term + '\\b', title, re.I)), 'Other')
        if re.search('\\b(race|driving|driver|rally|car|kart|bike)\\b', title, re.I):
            genre = 'Racing'
        if re.search('\\b(flight|surfing|sailing|simulator)\\b', title, re.I):
            genre = 'Simulation'
        evidence = urllib.parse.urlunsplit(urllib.parse.urlsplit(link)._replace(query='', fragment=''))
        source = next((https(u) for u, t in cell if urllib.parse.urlsplit(u).hostname == 'github.com' and clean(t).lower() in ('source', 'source code', 'github', 'code')), None)
        old = previous.get(key(play), {})
        g = normalize({'title': title, 'creator': creator, 'description': 'Playable project credited in the AgentPlugins AI game collection.', 'playUrl': play, 'sourceUrl': source, 'evidenceUrl': evidence, 'models': [model], 'genre': genre, 'recognition': 'AgentPlugins curated selection', 'imageUrl': parser.images.get(link.split('?')[0].rstrip('/')), 'imageSourceUrl': evidence, 'imageCredit': 'AgentPlugins gallery preview', 'addedAt': old.get('addedAt') or now(), 'slug': old.get('slug')}, 'discovered')
        if g:
            found[g['id']] = g
    return list(found.values())

def frontier_data(raw, catalog, paths, previous):
    """Read factual records from the public Frontier Games catalog; do not copy prose."""
    import yaml
    entries = yaml.safe_load(raw)
    categories = yaml.safe_load(catalog)
    genres = {str(g).casefold(): k.title() for k, v in categories.get('browser', {}).items() for g in v.get('genres', [])}
    models = {'gpt-6.3-astra': 'GPT-6.3 Astra', 'gpt-6.2-astra': 'GPT-6.2 Astra', 'gpt-6-astra': 'GPT-6 Astra', 'claude-opus-5.5': 'Claude Opus 5.5', 'claude-fable-5.2': 'Claude Fable 5.2', 'claude-fable-5.1': 'Claude Fable 5.1', 'gemini-4-neon': 'Gemini 4 Neon'}
    found = {}
    for r in entries:
        if not isinstance(r, dict) or r.get('tier') != 'play' or r.get('kind') not in (None, 'game') or (not https(r.get('play_url'))):
            continue
        title = clean(r.get('title'), 120)
        play = r['play_url']
        model = models.get(r.get('model'))
        if not model or not title:
            continue
        slug = clean(r.get('id'), 100)
        if not re.fullmatch('[a-z0-9-]+', slug):
            continue
        source = https(r.get('repo_url'))
        post = https(r.get('post_url'))
        prompt = https(r.get('prompt_url'))
        detail = 'https://github.com/theolundqvist/frontier-games/blob/main/data/games.yaml'
        evidence = post or prompt or source or detail
        genre = clean(r.get('genre'), 100)
        category = genres.get(genre.casefold(), 'Other')
        if category == 'Puzzles':
            category = 'Puzzle'
        path = 'media/' + slug + '/preview.webp'
        image = 'https://raw.githubusercontent.com/theolundqvist/frontier-games/main/' + path if path in paths else None
        old = previous.get(key(play), {})
        g = normalize({'title': title, 'creator': r.get('creator_name'), 'description': 'Playable ' + (genre.lower() if genre else 'AI-built') + ' game listed by Frontier Games.', 'playUrl': play, 'evidenceUrl': evidence, 'sourceUrl': source, 'imageUrl': image, 'imageSourceUrl': 'https://github.com/theolundqvist/frontier-games/tree/main/media/' + slug, 'imageCredit': 'Frontier Games gallery preview', 'models': [model], 'genre': category, 'subgenre': genre, 'engine': r.get('engine'), 'recognition': 'Frontier Games selection', 'addedAt': old.get('addedAt') or now(), 'slug': old.get('slug')}, 'discovered')
        if g:
            found[g['id']] = g
    return list(found.values())

def discover(old):
    """Refresh public sources, retaining previously known games on partial failure."""
    previous = {g['id']: g for g in old if isinstance(g, dict) and 'id' in g}
    found = dict(previous)
    errors = 0
    seen = set()
    for q in QUERIES:
        try:
            results = api('/search/repositories?' + urllib.parse.urlencode({'q': q + ' is:public fork:false archived:false', 'sort': 'stars', 'order': 'desc', 'per_page': 40})).get('items', [])
        except Exception as e:
            print('Search failed:', type(e).__name__, file=sys.stderr)
            errors += 1
            continue
        for r in results:
            if r['id'] in seen:
                continue
            seen.add(r['id'])
            try:
                readme = api('/repos/' + r['full_name'] + '/readme', 'application/vnd.github.raw+json')
                g = candidate(r, readme, previous)
                if g:
                    found[g['id']] = g
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    errors += 1
            except Exception as e:
                errors += 1
                print('Candidate error:', type(e).__name__, file=sys.stderr)
    for repo, model in CURATED:
        try:
            readme = api('/repos/' + repo + '/readme', 'application/vnd.github.raw+json')
            entries = curate(readme, repo, model, previous)
            if not entries:
                errors += 1
            for g in entries:
                if g['id'] not in found or found[g['id']].get('recognition') == 'AgentPlugins curated selection':
                    found[g['id']] = g
        except Exception as e:
            errors += 1
            print('Curated source failed:', repo, type(e).__name__, file=sys.stderr)
    try:
        raw = api('/repos/theolundqvist/frontier-games/contents/data/games.yaml', 'application/vnd.github.raw+json')
        catalog = api('/repos/theolundqvist/frontier-games/contents/data/catalog.yaml', 'application/vnd.github.raw+json')
        paths = {x['path'] for x in api('/repos/theolundqvist/frontier-games/git/trees/main?recursive=1').get('tree', [])}
        entries = frontier_data(raw, catalog, paths, previous)
        if not entries:
            errors += 1
        for g in entries:
            old = found.get(g['id'])
            if not old or old.get('recognition') == 'Frontier Games selection':
                found[g['id']] = g
            else:
                for k in ('imageUrl', 'imageSourceUrl', 'imageCredit', 'sourceUrl', 'engine', 'subgenre'):
                    if k not in old and k in g:
                        old[k] = g[k]
    except Exception as e:
        errors += 1
        print('Frontier source failed:', type(e).__name__, file=sys.stderr)
    return (list(found.values()), 'partial' if errors else 'success')

def parse_issue(issue):
    if not str(issue.get('title', '')).startswith('[Game] ') or issue.get('pull_request'):
        return None
    match = re.search('```json\\s*([\\s\\S]{1,12000}?)\\s*```', issue.get('body') or '')
    if not match:
        return None
    try:
        g = json.loads(match.group(1))
    except (ValueError, TypeError):
        return None
    if not isinstance(g, dict):
        return None
    g = {k: g[k] for k in ('title', 'creator', 'description', 'playUrl', 'sourceUrl', 'evidenceUrl', 'models', 'tools', 'genre', 'imageUrl') if k in g}
    g.update(issue=issue.get('number'), addedAt=now())
    return normalize(g) if strings(g.get('models')) else None

def import_issues(manual):
    """Import owner submissions or explicitly approved community issues."""
    known = {g.get('issue') for g in manual if g.get('issue')}
    keys = {key(g['playUrl']) for g in manual if https(g.get('playUrl'))}
    issues = []
    try:
        for page in range(1, 6):
            batch = api(f'/repos/{REPO}/issues?state=open&per_page=100&page={page}')
            issues.extend((i for i in batch if i.get('author_association') == 'OWNER'))
            if len(batch) < 100:
                break
    except Exception as e:
        print('Could not list owner issues:', type(e).__name__, file=sys.stderr)
    if os.environ.get('GITHUB_EVENT_NAME') == 'issues' and os.environ.get('GITHUB_EVENT_PATH'):
        event = read(Path(os.environ['GITHUB_EVENT_PATH']), {})
        if event.get('action') == 'labeled' and event.get('label', {}).get('name') == 'approved':
            issue = event.get('issue', {})
            if issue:
                issues.append(issue)
    for i in issues:
        if i.get('number') in known:
            continue
        g = parse_issue(i)
        if g and g['id'] not in keys:
            manual.append(g)
            keys.add(g['id'])
            known.add(g['issue'])
    return manual

def merge(manual, discovered, excluded):
    """Manual entries take precedence; distinct games can share a repository."""
    items = {}
    blocked = {key(u) for u in excluded if https(u)}
    for group, origin in ((manual, 'manual'), (discovered, 'discovered')):
        for raw in group:
            g = normalize(raw, origin)
            if not g or g['id'] in blocked:
                continue
            if g['id'] in items:
                for f in ('imageUrl', 'imageSourceUrl', 'imageCredit', 'repoUrl', 'stars', 'forks', 'language', 'githubUpdatedAt', 'license', 'sourceUrl'):
                    if f not in items[g['id']] and f in g:
                        items[g['id']][f] = g[f]
                continue
            items[g['id']] = g
    return sorted(items.values(), key=lambda g: (not g.get('featured'), -g.get('stars', -1), g['title'].lower()))

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--local', action='store_true', help='Build offline fixture without changing discovery timestamp')
    p.add_argument('--skip-discovery', action='store_true')
    args = p.parse_args()
    manual = read(DATA / 'manual.json', [])
    discovered = read(DATA / 'discovered.json', [])
    excluded = read(DATA / 'excluded.json', [])
    previous = read(CATALOG, {}) or {}
    updated = previous.get('updatedAt')
    status = previous.get('discoveryStatus', 'not-run')
    if not args.local:
        manual = import_issues(manual)
        write(DATA / 'manual.json', manual)
        if not args.skip_discovery:
            discovered, status = discover(discovered)
            write(DATA / 'discovered.json', discovered)
            updated = now()
    games = merge(manual, discovered, excluded)
    games = enrich(games, local=args.local, skip=args.skip_discovery)
    # Video showcases remain separate when a public play URL has not been verified.
    # Match by canonical play ID to keep existing metadata and avoid duplicates.
    video_groups = read(CATALOG.parent / 'video-picks.json', [])
    matches = {}
    for group in video_groups:
        for item in group.get('games', []):
            if https(item.get('playUrl')):
                matches.setdefault(key(item['playUrl']), []).append(item.get('videoUrl') or group['url'])
    for game in games:
        if game['id'] in matches:
            game['videoSources'] = list(dict.fromkeys(matches[game['id']]))

    write(CATALOG, {'updatedAt': updated, 'discoveryStatus': status, 'games': games})
    print(f'{len(games)} games; discovery: {status}')
if __name__ == '__main__':
    main()
