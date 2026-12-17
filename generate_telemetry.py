#!/usr/bin/env python3
"""Generate GitHub profile telemetry from public GitHub API data.

No third-party stats services or personal access token are required. The optional
Actions GITHUB_TOKEN is used for the contribution calendar if it is available.
The script never collects private repository names or contents.
"""
from datetime import datetime, timezone
from html import escape
import argparse
import json
import os
from pathlib import Path
import urllib.error
import urllib.request

USERNAME = 'sina-rezghian'
API = 'https://api.github.com'
OUT = Path(__file__).with_name('profile-telemetry.svg')
LIME = '#d0f94b'
TEXT = '#f4f3ec'
MUTED = '#aab4ae'


def request(path, token=None, body=None):
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'Sina-Profile-Telemetry', 'X-GitHub-Api-Version': '2022-11-28'}
    if token:
        headers['Authorization'] = f'Bearer {token}'
    data = None
    if body is not None:
        headers['Content-Type'] = 'application/json'
        data = json.dumps(body).encode()
    req = urllib.request.Request(API + path, headers=headers, data=data)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def fetch_public_stats():
    # Use public endpoints anonymously. This keeps the scope limited to public data.
    profile = request(f'/users/{USERNAME}')
    repos = []
    for page in range(1, 21):
        batch = request(f'/users/{USERNAME}/repos?type=owner&per_page=100&page={page}')
        repos.extend(r for r in batch if not r.get('private') and r.get('owner', {}).get('login', '').lower() == USERNAME)
        if len(batch) < 100:
            break
    else:
        raise RuntimeError('Repository pagination exceeded safe limit; retaining previous telemetry.')
    return {'repos': int(profile['public_repos']), 'followers': int(profile['followers']), 'stars': sum(int(r.get('stargazers_count', 0)) for r in repos)}


def fetch_calendar(token):
    if not token:
        return None
    query = '''query ($login: String!) { user(login: $login) { contributionsCollection { contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } } } } }'''
    try:
        result = request('/graphql', token, {'query': query, 'variables': {'login': USERNAME}})
        if result.get('errors'):
            return None
        return result['data']['user']['contributionsCollection']['contributionCalendar']
    except (urllib.error.URLError, KeyError, TypeError, ValueError):
        return None


def text(x, y, value, size=20, color=TEXT, weight=400, font='sans'):
    return f'<text x="{x}" y="{y}" class="{font}" font-size="{size}" font-weight="{weight}" fill="{color}">{escape(str(value))}</text>'


def render(stats=None, calendar=None, stamp=None):
    height = 341 if calendar else 226
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="{height}" viewBox="0 0 1120 {height}" role="img" aria-labelledby="title desc">', '<title id="title">GitHub activity</title>', '<desc id="desc">Public GitHub statistics and, when available, the contribution calendar visible to the profile workflow.</desc>', '<style>.sans{font-family:Arial,Helvetica,sans-serif}.mono{font-family:Consolas,"Courier New",monospace}</style>', f'<rect x="1" y="1" width="1118" height="{height-2}" rx="18" fill="#101214" stroke="#3b453a"/>', text(35,42,'GITHUB / ACTIVITY',20,LIME,700,'mono')]
    if stats is None:
        parts += [text(35,100,'Awaiting first GitHub API refresh',30,TEXT,700), text(35,136,'No sample or estimated metrics are displayed.',21,MUTED),text(35,184,'The native GitHub contributions graph remains available below.',17,MUTED,400,'mono')]
    else:
        cells = [('PUBLIC REPOSITORIES', stats['repos']),('FOLLOWERS',stats['followers']),('PUBLIC REPOSITORY STARS',stats['stars'])]
        if calendar:
            cells += [('VISIBLE CONTRIBUTIONS / YEAR',calendar['totalContributions'])]
        w = (1050-16*(len(cells)-1))/len(cells)
        for i,(label,value) in enumerate(cells):
            x=35+i*(w+16)
            parts += [f'<rect x="{x}" y="65" width="{w}" height="94" rx="10" fill="#1a211b" stroke="#354333"/>',text(x+15,93,label,13 if calendar else 15,MUTED,700,'mono'),text(x+15,138,value,39,LIME,700,'mono')]
        if calendar:
            weeks=calendar.get('weeks', [])[-54:]
            cellw=16; gap=3
            # Rows are Sunday through Saturday, matching GitHub's calendar.
            colors=['#1b2419','#354a20','#637d2d','#9dbb3c','#d0f94b']
            parts.append(text(35,188,'VISIBLE CONTRIBUTION CALENDAR',15,MUTED,700,'mono'))
            for i,week in enumerate(weeks):
                for day in week.get('contributionDays',[]):
                    date=datetime.fromisoformat(day['date']).date()
                    row=(date.weekday()+1)%7
                    count=int(day['contributionCount'])
                    level=0 if count==0 else 1 if count<=2 else 2 if count<=5 else 3 if count<=10 else 4
                    parts.append(f'<rect x="{35+i*(cellw+gap)}" y="{202+row*(13+2)}" width="{cellw}" height="13" rx="3" fill="{colors[level]}"><title>{escape(day["date"])}: {count} contributions</title></rect>')
            parts.append(text(35,326,'Data visible to the workflow; private repository details are excluded.',14,MUTED,400,'mono'))
        else:
            parts.append(text(35,190,'Contribution history: see the native GitHub activity graph below.',17,MUTED,400,'mono'))
        parts.append(text(700,42,f'API data · {stamp}',16,MUTED,400,'mono'))
    parts.append('</svg>')
    return ''.join(parts)+'\n'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview',action='store_true',help='Create a clearly labeled awaiting-sync image without network requests')
    args=parser.parse_args()
    if args.preview:
        OUT.write_text(render(),encoding='utf-8'); return
    stats=fetch_public_stats()
    calendar=fetch_calendar(os.getenv('GITHUB_TOKEN'))
    stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d UTC')
    svg=render(stats,calendar,stamp)
    OUT.write_text(svg,encoding='utf-8')
    print('Updated public profile statistics; calendar ' + ('included' if calendar else 'not available to workflow token'))

if __name__=='__main__':
    main()
