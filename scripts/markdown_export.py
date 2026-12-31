"""Generate safe, useful Markdown documents alongside the HTML game pages."""
import re
from common import https
from i18n import locale_url, tr, localized_description
from technology import game_technologies, TECHNOLOGIES

def md(value):
    return re.sub(r'([\\`*_{}\[\]()#+.!|<>])', r'\\\1', str(value or "").replace("\n", " "))

def md_link(text, url):
    return f"[{md(text)}](<{url.replace('>', '%3E').replace('<', '%3C')}>)" if https(url) else md(text)

def game_markdown(game, lang="en"):
    url = locale_url(lang, "game/" + game["slug"] + "/")
    lines = [f"# {md(game['title'])}", "", md(localized_description(game, lang)), "",
        f"- {tr('Details', lang)}: {md_link(url, url)}",
        f"- {tr('Game website', lang)}: {md_link(game['playUrl'], game['playUrl'])}",
        f"- {tr('Creator', lang)}: {md(game['creator'])}",
        f"- {tr('AI model', lang)}: {md(', '.join(game['models']) or tr('Unspecified', lang))}",
        f"- {tr('Genre', lang)}: {md(tr(game['genre'], lang))}",
        f"- {tr('AI credit', lang)}: {md_link(game['evidenceUrl'], game['evidenceUrl'])}"]
    for label, field in (("Source code","sourceUrl"),("Related repository","repoUrl"),("Preview","imageUrl"),("Detected on game page","technologyEvidenceUrl"),("Repository link found on","sourceDiscoveryUrl"),("Preview source","imageSourceUrl")):
        if game.get(field):
            lines.append(f"- {tr(label, lang)}: {md_link(game[field],game[field])}")
    for label, field in (("Engine","engine"),("AI tools","tools"),("License","license"),("Repository language","language"),("GitHub stars","stars"),("GitHub forks","forks"),("Repository updated","githubUpdatedAt"),("Stats refreshed","statsUpdatedAt"),("Collection","recognition"),("Preview credit","imageCredit")):
        if field in game and game[field] is not None:
            value=game[field]
            lines.append(f"- {tr(label, lang)}: {md(', '.join(value) if isinstance(value,list) else str(value))}")
    if game_technologies(game):
        lines.extend(["",f"## {tr('Technologies',lang)}"])
        lines.extend(f"- {md_link(name, TECHNOLOGIES[name][0])}" for name in game_technologies(game))
    if game.get("detectedTechnologies"):
        lines.append(f"- {tr('Detected on game page',lang)}: {md(', '.join(game['detectedTechnologies']))}")
    if game.get("videoSources"):
        lines.extend(["", f"## {tr('Video picks',lang)}"])
        lines.extend(f"- {md_link(url,url)}" for url in game["videoSources"])
    if lang != "en" and game.get("description"):
        lines.extend(["",f"## {tr('Original description', lang)}",md(game["description"])])
    lines.extend(["",tr("GitHub counts refer to the linked repository, which may contain multiple games. Model claims are attributed to the cited sources, not independently benchmarked.",lang)])
    return "\n".join(lines) + "\n"

def showcase_markdown(groups, lang):
    lines = ["# " + tr("Video showcases",lang),"",tr("Games and prototypes from curated videos. Some were not publicly released; only verified play links enter the playable catalog.",lang)]
    for group in groups:
        lines.extend(["","## " + md_link(group["title"],group["url"])])
        for item in group["games"]:
            lines.extend(["","### " + md(item["title"]),f"- {tr('Creator',lang)}: {md(item['creator'])}",f"- {tr('AI model',lang)}: {md(item.get('model',tr('Model unspecified',lang)))}",f"- {tr('View attribution',lang)}: {md_link(item['evidenceUrl'],item['evidenceUrl'])}"])
            for field,label in (("playUrl","▶ Play game"),("repoUrl","Related repository"),("videoUrl","Watch video")):
                if item.get(field):
                    lines.append(f"- {tr(label,lang)}: {md_link(item[field],item[field])}")
            if not item.get("playUrl"):
                lines.append("- "+tr("No verified play link",lang))
    return "\n".join(lines)+"\n"
