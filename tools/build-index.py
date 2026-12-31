#!/usr/bin/env python3
"""Regenerates posts.json (related posts, last-updated) and search.json (full-text search).
Run from the repo root after adding or editing a post:  python3 tools/build-index.py
"Last updated": add <meta name="updated" content="YYYY-MM-DD"> to a post you revise.
Reads the cards in index.html, so index.html stays the single source of truth."""
import glob, html, json, os, re
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
idx = open('index.html', encoding='utf-8').read()

def clean(t): return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', t))).strip()
def body_text(path):
    s = open(path, encoding='utf-8', errors='ignore').read()
    s = re.sub(r'(?is)<(script|style|noscript|svg|header class="post-nav".*?</header|nav)\b.*?</\1>', ' ', s)
    m = re.search(r'(?is)<body[^>]*>(.*)</body>', s)
    return clean(m.group(1) if m else s)

posts, search = [], {}
for card in re.findall(r'<li class="post"(.*?)<a class="more"', idx, re.S):
    topic = re.search(r'data-topic="([^"]*)"', card)
    href = re.search(r'<h3>\s*<a href="([^"]+)"', card).group(1)
    title = clean(re.search(r'<h3>\s*<a [^>]*>(.*?)</a>', card, re.S).group(1))
    tags = [clean(t) for t in re.findall(r'<li class="tag">(.*?)</li>', card, re.S)]
    d = re.search(r'datetime="([^"]+)"', card)
    slug = href.split('/')[0]
    pub = d.group(1)[:10] if d else ''
    up = ''
    if os.path.exists(href):
        m = re.search(r'<meta name="updated" content="(\d{4}-\d{2}-\d{2})"', open(href, encoding='utf-8', errors='ignore').read())
        up = m.group(1) if m else ''
    posts.append({'s': slug, 'u': href, 't': title, 'c': topic.group(1) if topic else '', 'g': tags, 'd': pub, 'up': up})
    text = body_text(href) if os.path.exists(href) else ''
    for extra in sorted(glob.glob(os.path.dirname(href) + '/*/*.html')):   # nested lab tasks join their hub
        text += ' ' + body_text(extra)
    search[slug] = text[:14000]

json.dump(posts, open('posts.json', 'w'), separators=(',', ':'), ensure_ascii=False)
json.dump(search, open('search.json', 'w'), separators=(',', ':'), ensure_ascii=False)
print(len(posts), 'posts;', sum(1 for p in posts if p['up']), 'with an updated date;',
      round(os.path.getsize('search.json') / 1024), 'KB search.json')
