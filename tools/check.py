#!/usr/bin/env python3
"""Pre-publish checks.  python3 tools/check.py   (exit 1 on any error; warnings don't fail)
 - every index card has a page, and every post page has a card
 - folder name == file name; title/topic/date/tags well-formed; tags 2-4, no duplicates, none equal the topic
 - cards are newest-first
 - every page has the theme script, glass stylesheet and menu script at the right depth
 - series.js: every slug exists, no post in two series, every slug has a title
 - no broken internal links, images or in-page anchors
 - generated files (posts.json, search.json, sitemap.xml, feed.xml, og images, SEO block) are up to date
Install as a git hook:  sh tools/install-hooks.sh"""
import glob, html, json, os, re, sys
from urllib.parse import unquote, urlparse
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SITE = 'https://nithincloudblog.pages.dev'
ONE_TAG_OK = {'cloud-computing', 'what-is-cloud-computing'}      # slugs allowed to have a single tag (checked by prefix below)
# Known problems you have decided to live with for now: (page, link) -> shown as a warning instead of blocking.
KNOWN_BROKEN = {('azure-sql-to-sqlserver-dacpac-change-tracking/azure-sql-to-sqlserver-dacpac-change-tracking.html', 'ct-migration.zip')}
errors, warns = [], []
err = lambda m: errors.append(m)
warn = lambda m: warns.append(m)
clean = lambda t: re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', t))).strip()

idx = open('index.html', encoding='utf-8').read()
cards = []
for c in re.findall(r'<li class="post"(.*?)<a class="more"', idx, re.S):
    href = re.search(r'<h3>\s*<a href="([^"]+)"', c)
    if not href: err('index.html: a card has no title link'); continue
    d = re.search(r'datetime="([^"]*)"', c)
    cards.append({'href': href.group(1), 'slug': href.group(1).split('/')[0],
        'topic': (re.search(r'data-topic="([^"]*)"', c) or [0, ''])[1],
        'cat': [clean(x) for x in re.findall(r'<li class="cat">(.*?)</li>', c, re.S)],
        'tags': [clean(x) for x in re.findall(r'<li class="tag">(.*?)</li>', c, re.S)],
        'date': d.group(1) if d else '', 'title': clean((re.search(r'<h3>\s*<a [^>]*>(.*?)</a>', c, re.S) or [0, ''])[1])})
slugs = [c['slug'] for c in cards]
for s in {x for x in slugs if slugs.count(x) > 1}: err(f'index.html: duplicate card for {s}')

# --- cards <-> pages
for c in cards:
    p = c['href']; w = f"[{c['slug']}]"
    if not os.path.exists(p): err(f'{w} card links to a page that does not exist: {p}'); continue
    if os.path.basename(p) != c['slug'] + '.html': err(f'{w} file name differs from folder name: {p}')
    if not c['title']: err(f'{w} empty title')
    if not re.match(r'^\d{4}-\d{2}-\d{2}$', c['date']): err(f'{w} bad or missing date "{c["date"]}"')
    if not c['topic']: err(f'{w} no data-topic')
    elif c['cat'] and c['cat'][0] != c['topic']: err(f'{w} data-topic "{c["topic"]}" != topic chip "{c["cat"][0]}"')
    n = len(c['tags'])
    if n < 2 or n > 4:
        (warn if (n == 1 and c['slug'] in ONE_TAG_OK) else err)(f'{w} has {n} tag(s); use 2 to 4: {c["tags"]}')
    if len(set(c['tags'])) != n: err(f'{w} duplicate tags {c["tags"]}')
    if c['topic'] in c['tags']: err(f'{w} a tag repeats the topic "{c["topic"]}"')
dates = [c['date'] for c in cards]
for a, b, c in zip(cards, cards[1:], dates[1:]):
    if a['date'] < c: err(f'cards not newest-first: {a["slug"]} ({a["date"]}) sits above {b["slug"]} ({c})'); break
pages = {f for f in glob.glob('*/*.html')}
for p in sorted(pages - {c['href'] for c in cards}): err(f'{p} is a post page with no card in index.html')

# --- shared assets in every post page (top-level and nested)
allpages = sorted(glob.glob('*/*.html') + glob.glob('*/*/*.html'))
for p in allpages:
    s = open(p, encoding='utf-8', errors='ignore').read()
    rel = '../' * p.count('/')
    for need in ('theme.js', 'post-glass.css', 'post-nav.js'):
        if f'{rel}{need}' not in s: err(f'{p}: missing {rel}{need}')
    if not re.search(r'<title>[^<]+</title>', s): err(f'{p}: no <title>')
    if '<!-- seo:start -->' not in s: warn(f'{p}: no SEO block (run tools/build-seo.py)')

# --- series.js
js = open('series.js', encoding='utf-8').read()
seen = {}
for name, body in re.findall(r"name: '([^']+)'.*?slugs: \[(.*?)\]", js, re.S):
    for sl in re.findall(r"'([^']+)'", body):
        if sl not in slugs: err(f'series.js: "{name}" lists {sl}, which has no card')
        if sl in seen: err(f'series.js: {sl} is in both "{seen[sl]}" and "{name}"')
        seen[sl] = name
for sl in re.findall(r"'([^']+)'", (re.search(r'BLOG_START\s*=\s*\[(.*?)\]', js, re.S) or [0, ''])[1]):
    if sl not in slugs: err(f'series.js: BLOG_START lists {sl}, which has no card')
titles = set(re.findall(r"""^\s*['"]([^'"]+)['"]\s*:""", js[js.find('BLOG_TITLES'):], re.M))
for sl in seen:
    if sl not in titles: err(f'series.js: no BLOG_TITLES entry for {sl}')

def runtime_heading_ids(path):
    # post-nav.js gives every h2/h3 without an id one made from its text: mirror that rule here
    txt = open(path, encoding='utf-8', errors='ignore').read()
    out = set()
    for m in re.finditer(r'(?is)<h[23]\b[^>]*>(.*?)</h[23]>', txt):
        t = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', m.group(1)))).strip().lower()
        out.add((re.sub(r'^-|-$', '', re.sub(r'[^a-z0-9]+', '-', t))[:48]) or 'section')
    return out

# --- links, images, anchors
def ids_of(s): return set(re.findall(r'\sid=["\']([^"\']+)["\']', s))
cache = {}
def page_ids(p):
    if p not in cache: cache[p] = ids_of(open(p, encoding='utf-8', errors='ignore').read())
    return cache[p]
for p in ['index.html', '404.html', 'cheatsheet.html', 'paths.html', 'about.html'] + allpages:
    s = open(p, encoding='utf-8', errors='ignore').read()
    s_nocode = re.sub(r'(?is)<(script|style|pre|code)\b.*?</\1>|<!--.*?-->', ' ', s)
    for attr, url in re.findall(r'\s(href|src)=["\']([^"\']+)["\']', s_nocode):
        if re.match(r'(https?:|mailto:|tel:|javascript:|data:|//)', url) and not url.startswith(SITE): continue
        if url.startswith(SITE): url = url[len(SITE):] or '/'
        if url.startswith('{') or '${' in url or url == '#': continue
        u = urlparse(url); path = unquote(u.path)
        if not path: tgt = p
        elif path.startswith('/'): tgt = path.lstrip('/') or 'index.html'
        else: tgt = os.path.normpath(os.path.join(os.path.dirname(p), path))
        if os.path.isdir(tgt): tgt = os.path.join(tgt, 'index.html')
        if not os.path.exists(tgt):
            (warn if (p, url) in KNOWN_BROKEN else err)(f'{p}: broken {attr} → {url}'); continue
        if u.fragment and tgt.endswith('.html') and attr == 'href' and u.fragment not in page_ids(tgt) and u.fragment not in runtime_heading_ids(tgt):
            # headings get ids at runtime on some pages; only flag when the target page is static-id based
            warn(f'{p}: anchor #{u.fragment} not found in {tgt}')

# --- generated files up to date
try:
    posts = json.load(open('posts.json')); search = json.load(open('search.json'))
    if [x['s'] for x in posts] != slugs: err('posts.json is out of date → run: python3 tools/build-index.py')
    for c, x in zip(cards, posts):
        if c['tags'] != x['g']: err(f'posts.json tags differ for {c["slug"]} → run: python3 tools/build-index.py'); break
    if set(search) != set(slugs): err('search.json is out of date → run: python3 tools/build-index.py')
except Exception as e: err(f'posts.json/search.json unreadable ({e}) → run: python3 tools/build-index.py')
sm = open('sitemap.xml').read() if os.path.exists('sitemap.xml') else ''
for c in cards:
    if SITE + '/' + c['href'].replace(' ', '%20') not in sm: err(f'sitemap.xml is missing {c["slug"]} → run: python3 tools/build-seo.py'); break
    if not os.path.exists(f'og/{c["slug"]}.jpg') and os.path.exists('tools/og-bg.jpg'): warn(f'og/{c["slug"]}.jpg missing (run tools/build-seo.py)')

for w in warns: print('warn ', w)
for e in errors: print('ERROR', e)
print(f'\n{len(cards)} cards, {len(allpages)} post pages checked: {len(errors)} error(s), {len(warns)} warning(s)')
sys.exit(1 if errors else 0)
