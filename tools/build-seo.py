#!/usr/bin/env python3
"""Reach: sitemap.xml, feed.xml (RSS), robots.txt, per-post preview images (og/<slug>.jpg),
and a managed <!-- seo:start -->…<!-- seo:end --> block in every page's <head>
(description, canonical, Open Graph, Twitter card, JSON-LD incl. HowTo for how-to posts).
Safe to re-run:  python3 tools/build-seo.py        (needs ImageMagick `magick` for images; skipped if missing)
Run tools/build-index.py first if you added a post. Change SITE below if the address changes."""
import glob, html, json, os, re, shutil, subprocess, datetime, email.utils
from urllib.parse import quote
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

SITE = 'https://nithincloudblog.pages.dev'
NAME = 'Nithin Cloud Blog'
AUTHOR = 'Sunke Nithin'
FONT = '/System/Library/Fonts/SFNS.ttf'
esc = lambda t: html.escape(str(t), quote=True)
def clean(t): return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', t))).strip()
def trim(t, n):
    if len(t) <= n: return t
    return t[:n].rsplit(' ', 1)[0].rstrip(',;:.-') + '…'
def url_of(path): return SITE + '/' + quote(path)

idx = open('index.html', encoding='utf-8').read()
cards = []
for card in re.findall(r'<li class="post"(.*?)<a class="more"', idx, re.S):
    href = re.search(r'<h3>\s*<a href="([^"]+)"', card).group(1)
    ex = re.search(r'<p class="excerpt">(.*?)</p>', card, re.S)
    d = re.search(r'datetime="([^"]+)"', card)
    cards.append({
        'href': href, 'slug': href.split('/')[0],
        'title': clean(re.search(r'<h3>\s*<a [^>]*>(.*?)</a>', card, re.S).group(1)),
        'topic': (re.search(r'data-topic="([^"]*)"', card) or [None, ''])[1],
        'tags': [clean(t) for t in re.findall(r'<li class="tag">(.*?)</li>', card, re.S)],
        'excerpt': clean(ex.group(1)) if ex else '',
        'date': d.group(1)[:10] if d else '',
    })

def page_meta(path):
    s = open(path, encoding='utf-8', errors='ignore').read()
    g = lambda pat: (re.search(pat, s, re.S) or [None, ''])[1]
    return s, {
        'title': clean(g(r'<title>(.*?)</title>')),
        'desc': html.unescape(g(r'<meta name="description" content="([^"]*)"')),
        'updated': g(r'<meta name="updated" content="(\d{4}-\d{2}-\d{2})"'),
    }

def howto_steps(s):
    m = re.search(r'(?is)<body[^>]*>(.*)</body>', s); body = m.group(1) if m else s
    body = re.sub(r'(?is)<(script|style|svg|nav)\b.*?</\1>|<header class="post-nav".*?</header>', ' ', body)
    steps = []
    for h, seg in re.findall(r'(?is)<h2[^>]*>(.*?)</h2>(.*?)(?=<h2|\Z)', body):
        name = clean(h)
        if not name or re.search(r'(?i)^(in this post|overview|prereq|requirement|summary|conclusion|key takeaway|reference|related|what |why |contents|before you|background|lab setup|the lab)', name): continue
        p = re.search(r'(?is)<p[^>]*>(.*?)</p>', seg)
        steps.append({'@type': 'HowToStep', 'name': trim(name, 110), 'text': trim(clean(p.group(1)) if p else name, 300) or name})
    return steps[:20]
HOWTO = re.compile(r'(?i)\b(how to|step[- ]by[- ]step|steps? to|install|configure|set ?up|migrat|deploy|upgrade|mount|onboard|restore|recover|convert|enable|stop and start)')

def og_image(card, force=False):
    out = f"og/{card['slug']}.jpg"
    if os.path.exists(out) and not force: return out
    if not shutil.which('magick') or not os.path.exists('tools/og-bg.jpg'): return 'og-default.jpg'
    os.makedirs('og', exist_ok=True)
    t = card['title'].replace('%', '%%')
    label = ' · '.join([x for x in [card['topic']] + card['tags'][:2] if x]).replace('%', '%%')
    subprocess.run(['magick', 'tools/og-bg.jpg', '-font', FONT, '-fill', '#c4b5fd', '-pointsize', '30', '-gravity', 'northwest',
        '-annotate', '+90+80', label.upper(),
        '(', '-size', '1020x330', '-background', 'none', '-fill', 'white', '-font', FONT, '-pointsize', '66', '-gravity', 'northwest', 'caption:' + t, ')',
        '-gravity', 'northwest', '-geometry', '+90+140', '-composite',
        '-fill', '#aab1c8', '-pointsize', '30', '-gravity', 'southwest', '-annotate', '+90+60', 'NithinCloudBlog',
        '-quality', '70', out], check=True, capture_output=True)
    return out

def block(kind, path, m, card=None, image='og-default.jpg'):
    url = url_of(path) if path != 'index.html' else SITE + '/'
    img = SITE + '/' + image
    desc = trim(m['desc'] or (card and card['excerpt']) or '', 200)
    title = m['title'] or NAME
    L = ['<!-- seo:start -->']
    if not m['desc'] and desc: L.append(f'<meta name="description" content="{esc(trim(desc, 160))}">')
    L += [f'<link rel="canonical" href="{esc(url)}">',
          f'<link rel="alternate" type="application/rss+xml" title="{esc(NAME)}" href="{SITE}/feed.xml">',
          f'<meta property="og:site_name" content="{esc(NAME)}">',
          f'<meta property="og:type" content="{"article" if kind == "post" else "website"}">',
          f'<meta property="og:title" content="{esc(title)}">',
          f'<meta property="og:description" content="{esc(trim(desc, 200))}">',
          f'<meta property="og:url" content="{esc(url)}">',
          f'<meta property="og:image" content="{esc(img)}">',
          '<meta property="og:image:width" content="1200">', '<meta property="og:image:height" content="630">',
          '<meta name="twitter:card" content="summary_large_image">',
          f'<meta name="twitter:title" content="{esc(title)}">',
          f'<meta name="twitter:description" content="{esc(trim(desc, 200))}">',
          f'<meta name="twitter:image" content="{esc(img)}">']
    ld = []
    if kind == 'post' and card:
        L += [f'<meta property="article:published_time" content="{card["date"]}">', f'<meta property="article:author" content="{esc(AUTHOR)}">']
        if card['topic']: L.append(f'<meta property="article:section" content="{esc(card["topic"])}">')
        L += [f'<meta property="article:tag" content="{esc(t)}">' for t in card['tags']]
        ld.append({'@context': 'https://schema.org', '@type': 'BlogPosting', 'headline': trim(title, 110), 'description': trim(desc, 200),
            'datePublished': card['date'], 'dateModified': m['updated'] or card['date'], 'image': img, 'url': url,
            'mainEntityOfPage': url, 'inLanguage': 'en', 'keywords': ', '.join(card['tags']), 'articleSection': card['topic'],
            'author': {'@type': 'Person', 'name': AUTHOR}, 'publisher': {'@type': 'Organization', 'name': NAME, 'url': SITE + '/'}})
        if m.get('steps'):
            ld.append({'@context': 'https://schema.org', '@type': 'HowTo', 'name': trim(title, 110), 'description': trim(desc, 200),
                'image': img, 'step': m['steps']})
    elif kind == 'home':
        ld.append({'@context': 'https://schema.org', '@type': 'WebSite', 'name': NAME, 'url': SITE + '/', 'description': desc,
            'inLanguage': 'en', 'author': {'@type': 'Person', 'name': AUTHOR},
            'potentialAction': {'@type': 'SearchAction', 'target': SITE + '/index.html?q={search_term_string}', 'query-input': 'required name=search_term_string'}})
    for o in ld: L.append('<script type="application/ld+json">' + json.dumps(o, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/') + '</script>')
    L.append('<!-- seo:end -->')
    return '\n'.join(L) + '\n'

def inject(path, blk):
    s = open(path, encoding='utf-8', errors='surrogateescape').read()
    s = re.sub(r'<!-- seo:start -->.*?<!-- seo:end -->\n?', '', s, flags=re.S)
    head_end = s.index('</head>')
    head = s[:head_end]
    head = re.sub(r'[ \t]*<meta (?:property="(?:og|article):[^"]*"|name="twitter:[^"]*")[^>]*>\n?', '', head)
    head = re.sub(r'[ \t]*<link rel="canonical"[^>]*>\n?', '', head)
    open(path, 'w', encoding='utf-8', errors='surrogateescape').write(head + blk + s[head_end:])

sitemap, today = [(SITE + '/', max(c['date'] for c in cards))], datetime.date.today().isoformat()
made = howto = 0
for c in cards:
    if not os.path.exists(c['href']): continue
    s, m = page_meta(c['href'])
    m['steps'] = howto_steps(s) if HOWTO.search(c['title']) else []
    if len(m['steps']) < 3: m['steps'] = []
    howto += bool(m['steps'])
    inject(c['href'], block('post', c['href'], m, c, og_image(c)))
    sitemap.append((url_of(c['href']), m['updated'] or c['date'])); made += 1
    # nested lab tasks: own canonical/description, shared card image
    for extra in sorted(glob.glob(os.path.dirname(c['href']) + '/*/*.html')):
        s2, m2 = page_meta(extra)
        if not m2['desc']:
            body = re.sub(r'(?is)<(script|style|nav|header)\b.*?</\1>', ' ', s2)
            m2['desc'] = trim(clean(re.search(r'(?is)<p[^>]*>(.*?)</p>', body).group(1)) if re.search(r'(?is)<p[^>]*>', body) else c['excerpt'], 160)
        m2['steps'] = []
        card2 = dict(c, title=m2['title'] or c['title'], excerpt=m2['desc'])
        inject(extra, block('post', extra, m2, card2, 'og-default.jpg'))
        sitemap.append((url_of(extra), m2['updated'] or c['date']))

hm = {'title': NAME, 'desc': re.search(r'<meta name="description" content="([^"]*)"', idx).group(1), 'updated': ''}
inject('index.html', block('home', 'index.html', hm, None, 'og-default.jpg'))

for extra in ('paths.html', 'cheatsheet.html', 'about.html'):
    if os.path.exists(extra): sitemap.append((SITE + '/' + extra, today))
with open('sitemap.xml', 'w', encoding='utf-8') as f:
    f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
    for u, d in sitemap: f.write(f'  <url><loc>{esc(u)}</loc>' + (f'<lastmod>{d}</lastmod>' if d else '') + '</url>\n')
    f.write('</urlset>\n')

def rfc(d): return email.utils.format_datetime(datetime.datetime.fromisoformat(d + 'T08:00:00+00:00'))
latest = sorted(cards, key=lambda c: c['date'], reverse=True)[:30]
with open('feed.xml', 'w', encoding='utf-8') as f:
    f.write('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n<channel>\n')
    f.write(f'<title>{esc(NAME)}</title>\n<link>{SITE}/</link>\n<description>{esc(hm["desc"])}</description>\n<language>en</language>\n')
    f.write(f'<lastBuildDate>{rfc(latest[0]["date"])}</lastBuildDate>\n<atom:link href="{SITE}/feed.xml" rel="self" type="application/rss+xml"/>\n')
    for c in latest:
        u = url_of(c['href'])
        f.write(f'<item><title>{esc(c["title"])}</title><link>{esc(u)}</link><guid isPermaLink="true">{esc(u)}</guid><pubDate>{rfc(c["date"])}</pubDate>'
                f'<description>{esc(c["excerpt"])}</description>' + ''.join(f'<category>{esc(t)}</category>' for t in [c['topic']] + c['tags']) + '</item>\n')
    f.write('</channel>\n</rss>\n')

open('robots.txt', 'w').write(f'User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n')
print(f'{made} posts tagged, {howto} with HowTo data, {len(sitemap)} URLs in sitemap, {len(latest)} in feed')
