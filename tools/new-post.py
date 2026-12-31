#!/usr/bin/env python3
"""Publish a new post from a finished HTML file in one step.

  python3 tools/new-post.py ~/Downloads/my-post.html --topic Linux --tags "Storage,Troubleshooting" \\
        [--title "…"] [--slug my-post] [--date 2026-12-31] [--excerpt "…"] \\
        [--series "Proxmox VE" [--after some-slug]] [--dry-run]

It creates <slug>/<slug>.html (and copies an images/ folder next to the source), adds the shared
theme/stylesheet/menu links, writes the index card (newest first), updates series.js when --series is
given, then regenerates posts.json/search.json, the SEO tags, sitemap, feed and preview image,
and runs tools/check.py.  It does NOT commit or push."""
import argparse, collections, datetime, html, os, re, shutil, subprocess, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); os.chdir(ROOT)
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('source'); ap.add_argument('--topic', required=True); ap.add_argument('--tags', required=True, help='2 to 4, comma separated')
ap.add_argument('--title'); ap.add_argument('--slug'); ap.add_argument('--date'); ap.add_argument('--excerpt')
ap.add_argument('--series'); ap.add_argument('--after'); ap.add_argument('--dry-run', action='store_true')
a = ap.parse_args()
die = lambda m: sys.exit('error: ' + m)
clean = lambda t: re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', t))).strip()

src = os.path.expanduser(a.source)
if not os.path.isfile(src): die(f'{src} not found')
raw = open(src, encoding='utf-8', errors='surrogateescape').read()
idx = open('index.html', encoding='utf-8').read()

topics = collections.Counter(re.findall(r'data-topic="([^"]*)"', idx))
if a.topic not in topics: die(f'unknown topic "{a.topic}". Existing: {", ".join(sorted(topics))}')
tags = [t.strip() for t in a.tags.split(',') if t.strip()]
if not 2 <= len(tags) <= 4: die('use 2 to 4 tags')
if len(set(tags)) != len(tags) or a.topic in tags: die('tags must be unique and must not repeat the topic')
known = set(clean(t) for t in re.findall(r'<li class="tag">(.*?)</li>', idx, re.S))
new_tags = [t for t in tags if t not in known]
if new_tags: print('note: new tag(s) not used before:', ', '.join(new_tags))

title = a.title or clean((re.search(r'<title>(.*?)</title>', raw, re.S) or re.search(r'<h1[^>]*>(.*?)</h1>', raw, re.S) or [0, ''])[1])
if not title: die('could not find a title; pass --title')
slug = a.slug or re.sub(r'[^a-z0-9]+', '-', os.path.splitext(os.path.basename(src))[0].lower()).strip('-')
if os.path.exists(slug): die(f'folder "{slug}" already exists')
date = a.date or datetime.date.today().isoformat()
datetime.date.fromisoformat(date)
body = re.sub(r'(?is)<(script|style|svg)\b.*?</\1>', ' ', (re.search(r'(?is)<body[^>]*>(.*)</body>', raw) or [0, raw])[1])
text = clean(body)
mins = max(1, round(len(text.split()) / 200))
desc = html.unescape((re.search(r'<meta name="description" content="([^"]*)"', raw) or [0, ''])[1])
excerpt = a.excerpt or desc or (clean(re.search(r'(?is)<p[^>]*>(.*?)</p>', body).group(1)) if re.search(r'(?is)<p[^>]*>', body) else '')
if len(excerpt) > 420: excerpt = excerpt[:420].rsplit(' ', 1)[0] + '…'
thumbs = collections.defaultdict(collections.Counter)
for t, code in re.findall(r'data-topic="([^"]*)">\s*<a class="thumb"[^>]*>\s*<span class="thumb-code">([^<]*)', idx): thumbs[t][code] += 1
thumb = thumbs[a.topic].most_common(1)[0][0]
when = datetime.date.fromisoformat(date)
label = f'{when.day} {when.strftime("%B %Y")}'
href = f'{slug}/{slug}.html'
E = lambda t: html.escape(t, quote=False)
chips = f'          <li class="cat">{a.topic}</li>\n' + ''.join(f'          <li class="tag">{t}</li>\n' for t in tags)
card = f'''      <li class="post" data-topic="{a.topic}">
        <a class="thumb" href="{href}" tabindex="-1" aria-hidden="true">
          <span class="thumb-code">{thumb}</span>
        </a>

        <div class="post-body">
          <p class="byline">Sunke Nithin <span>wrote</span></p>

          <h3>
            <a href="{href}">
              {E(title)}
            </a>
          </h3>

          <p class="meta">
            <time datetime="{date}">{label}</time>
            <span class="dot">&bull;</span>
            <span>~{mins} min</span>
          </p>

          <p class="excerpt">{E(excerpt)}</p>

          <ul class="chips">
{chips}        </ul>

          <a class="more" href="{href}">Continue reading <span aria-hidden="true">&#8618;</span></a>
        </div>
      </li>

'''
# shared assets (versions copied from an existing post so caches stay consistent)
ref = open('azure-files/azure-files.html', encoding='utf-8').read()
v_css = re.search(r'post-glass\.css\?v=(\d+)', ref).group(1); v_js = re.search(r'post-nav\.js\?v=(\d+)', ref).group(1)
assets = f'<script src="../theme.js"></script>\n<link rel="stylesheet" href="../post-glass.css?v={v_css}">\n<script src="../post-nav.js?v={v_js}" defer></script>\n'
page = raw
if 'post-glass.css' not in page:
    if '</head>' not in page: die('source has no </head>')
    page = page.replace('</head>', assets + '</head>', 1)

# where the card goes: newest first
pos = None
for m in re.finditer(r'      <li class="post" data-topic', idx):
    d = re.search(r'datetime="([^"]+)"', idx[m.start():m.start() + 1500])
    if d and d.group(1)[:10] <= date: pos = m.start(); break
if pos is None: pos = idx.index('</ul>', idx.index('<ul class="posts">'))
# series
js = open('series.js', encoding='utf-8').read()
newjs = js
if a.series:
    m = re.search(r"(name: '" + re.escape(a.series) + r"'.*?slugs: \[)(.*?)(\])", js, re.S)
    if not m: die('no such series. Existing: ' + ', '.join(re.findall(r"name: '([^']+)'", js)))
    items = re.findall(r"'([^']+)'", m.group(2))
    if a.after:
        if a.after not in items: die(f'{a.after} is not in that series')
        items.insert(items.index(a.after) + 1, slug)
    else: items.append(slug)
    newjs = js[:m.start(2)] + ', '.join(f"'{i}'" for i in items) + js[m.end(2):]
    newjs = newjs.replace('\n};', f',\n "{slug}": {__import__("json").dumps(title, ensure_ascii=False)}\n}};') if newjs.rstrip().endswith('};') else newjs

print(f'  slug     {slug}\n  title    {title}\n  topic    {a.topic}   tags {tags}\n  date     {date}   ~{mins} min   thumb {thumb}\n  series   {a.series or "-"}\n  excerpt  {excerpt[:90]}…')
if a.dry_run: sys.exit('dry run: nothing written')

os.makedirs(slug)
open(f'{slug}/{slug}.html', 'w', encoding='utf-8', errors='surrogateescape').write(page)
imgdir = os.path.join(os.path.dirname(src), 'images')
if os.path.isdir(imgdir) and re.search(r'(src|href)="images/', raw): shutil.copytree(imgdir, f'{slug}/images')
open('index.html', 'w', encoding='utf-8').write(idx[:pos] + card + idx[pos:])
if newjs != js: open('series.js', 'w', encoding='utf-8').write(newjs)
for cmd in (['tools/build-index.py'], ['tools/build-extras.py'], ['tools/build-seo.py']):
    r = subprocess.run([sys.executable, *cmd], capture_output=True, text=True); print(r.stdout.strip() or r.stderr.strip())
r = subprocess.run([sys.executable, 'tools/check.py'], capture_output=True, text=True); print('\n'.join(r.stdout.strip().splitlines()[-6:]))
print(f'\nDone. Preview: http://localhost:8080/{href}\nThen:  git add -A {slug} index.html series.js posts.json search.json sitemap.xml feed.xml og && git commit && git push')
