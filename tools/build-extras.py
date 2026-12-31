#!/usr/bin/env python3
"""Generates two pages from the posts themselves, so they never go stale:
  cheatsheet.html  every short command / query found in the posts, grouped by topic, searchable, copyable
  paths.html       learning paths: series and posts in a sensible order, with read progress

Run after build-index.py:  python3 tools/build-extras.py
The paths are defined in PATHS below (series names come from series.js; single posts by slug)."""
import html, json, os, re, sys

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SITE = 'https://nithincloudblog.pages.dev'
posts = json.load(open('posts.json', encoding='utf-8'))
by_slug = {p['s']: p for p in posts}
esc = lambda t: html.escape(t, quote=True)
css_v = re.search(r'style\.css\?v=(\d+)', open('index.html', encoding='utf-8').read()).group(1)

# ---------------------------------------------------------------- shared page shell
def shell(title, desc, path, body, script=''):
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} &mdash; Nithin Cloud Blog</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{SITE}/{path}">
<meta property="og:type" content="website"><meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{SITE}/{path}">
<meta property="og:image" content="{SITE}/og-default.jpg"><meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<meta name="theme-color" content="#0b0f1a">
<script src="/theme.js"></script>
<link rel="stylesheet" href="/style.css?v={css_v}">
</head>
<body class="home extra">
<header class="site">
  <div class="masthead">
    <div class="wrap bar">
      <a class="brand" href="/"><span class="brand-mark" aria-hidden="true">N</span><span class="brand-text">Nithin<strong>Cloud</strong>Blog</span></a>
      <nav class="site-nav" aria-label="Sections">
        <a href="/#posts">Articles</a>
        <a href="/#series">Series</a>
        <a href="/paths.html"{' aria-current="page"' if path == 'paths.html' else ''}>Paths</a>
        <a href="/cheatsheet.html"{' aria-current="page"' if path == 'cheatsheet.html' else ''}>Cheatsheet</a>
        <a href="/about.html"{' aria-current="page"' if path == 'about.html' else ''}>About</a>
      </nav>
      <form class="search-box" role="search" action="/index.html" method="get">
        <svg aria-hidden="true" viewBox="0 0 24 24" width="16" height="16"><circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" stroke-width="2"/><path d="M20 20l-4.2-4.2" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
        <label class="sr-only" for="q">Search articles</label>
        <input type="search" id="q" name="q" placeholder="Search articles&hellip;" autocomplete="off" spellcheck="false">
      </form>
      <button class="theme-toggle" type="button" aria-label="Toggle light and dark theme" aria-pressed="false"><svg class="i-sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg><svg class="i-moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg></button>
    </div>
  </div>
</header>
{body}
<footer class="site"><div class="wrap"><p>&copy; 2026 Sunke Nithin &middot; Built as plain HTML, hosted on Cloudflare Pages.</p></div></footer>
{script}
</body>
</html>
'''

# ---------------------------------------------------------------- cheatsheet
OUTPUT_WORDS = re.compile(r'rows? selected|ORA-\d|successfully|copyright|connected to|^total |complete\.|error:|no rows|elapsed|PL/SQL procedure|^\s*-{3,}|^\s*={3,}|\bPID\b|^Name\s{2,}|^NAME\s', re.I | re.M)
CMD_START = re.compile(r'^(\$ |# |sudo |su |cd |ls |cat |echo |export |sqlplus|rman|lsnrctl|srvctl|crsctl|asmcmd|dgmgrl|ggsci|adrci|opatch|expdp|impdp|az |kubectl|docker|podman|minikube|systemctl|service |chmod|chown|mkdir|cp |mv |rm |tar |unzip|wget|curl|yum|dnf|rpm|ssh|scp|git|vagrant|terraform|mongo|db\.|use |show |select |alter |create |drop |grant |startup|shutdown|backup|restore|recover|list |report |crosscheck|delete |configure |register |connect|sql>|rman>|gglsci>|dgmgrl>|set |get-|new-|add-|install-|import-|\./|/\w|[a-z]+ -)', re.I)

def slugify(t):
    return re.sub(r'^-|-$', '', re.sub(r'[^a-z0-9]+', '-', t.lower()))[:48] or 'section'

def good_block(t):
    lines = [l.rstrip() for l in t.split('\n') if l.strip()]
    if not lines or len(lines) > 4 or len(t) > 220 or len(t) < 7: return False
    if OUTPUT_WORDS.search(t): return False
    if any(re.search(r'\S {3,}\S', l) for l in lines): return False          # columns => output
    if any(re.fullmatch(r'[\w.-]+\.(zip|rpm|tar|gz|log|sh|dbf|ctl|trc)', l.strip()) for l in lines): return False   # a file listing
    first = next((l for l in lines if not l.lstrip().startswith(('--', '//'))), lines[0])
    return bool(CMD_START.match(first.strip()))

def build_cheatsheet():
    seen, groups, total = set(), {}, 0
    for p in posts:                                # newest first
        path = p['u']
        try: s = open(path, encoding='utf-8', errors='ignore').read()
        except OSError: continue
        heads = []
        for hm in re.finditer(r'(?is)<h([23])\b([^>]*)>(.*?)</h\1>', s):
            idm = re.search(r'id="([^"]+)"', hm.group(2))
            heads.append((hm.start(), re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', hm.group(3)))).strip(), idm.group(1) if idm else ''))
        n = 0
        for m in re.finditer(r'(?is)<pre\b([^>]*)>(.*?)</pre>', s):
            if 'diagram' in m.group(1): continue
            t = html.unescape(re.sub(r'<[^>]+>', '', m.group(2))).strip('\n')
            if not good_block(t): continue
            key = re.sub(r'\s+', ' ', t.lower())
            if key in seen: continue
            seen.add(key)
            h = [x for x in heads if x[0] < m.start()]
            label, hid = (re.sub(r'^[\d.]+\s*', '', h[-1][1]), h[-1][2] or slugify(re.sub(r'\s+', ' ', h[-1][1]))) if h else ('', '')
            groups.setdefault(p['c'], []).append((t, label, hid, p))
            n += 1; total += 1
            if n >= 6: break
    order = sorted(groups, key=lambda c: -len(groups[c]))
    out = ['<main class="wrap extra-wrap">',
           '<div class="extra-head"><h1 class="extra-title">Command cheatsheet</h1>',
           f'<p class="extra-lead">{total} short commands and queries collected from the posts, grouped by topic. Each one links to the section it came from, so you can see the context before running it.</p>',
           '<label class="sr-only" for="cs-q">Filter commands</label><input type="search" id="cs-q" class="cs-filter" placeholder="Filter commands, e.g. rman, kubectl, asm&hellip;" autocomplete="off" spellcheck="false">',
           '<p class="cs-status" id="cs-status" aria-live="polite"></p>',
           '<nav class="cs-jump" aria-label="Topics">' + ''.join(f'<a href="#t-{slugify(c)}">{esc(c)} <span>{len(groups[c])}</span></a>' for c in order) + '</nav></div>']
    for c in order:
        out.append(f'<section class="cs-group" id="t-{slugify(c)}"><h2 class="section">{esc(c)} <span class="n">{len(groups[c])}</span></h2><ul class="cs-list">')
        for t, label, hid, p in groups[c]:
            href = '/' + p['u'] + ('#' + hid if hid else '')
            out.append(f'<li class="cs-item"><div class="cs-meta"><span class="cs-label">{esc(label or p["t"])}</span>'
                       f'<a href="{esc(href)}">{esc(p["t"])}</a></div>'
                       f'<div class="cs-code"><pre><code>{esc(t)}</code></pre><button type="button" class="cs-copy" aria-label="Copy command">Copy</button></div></li>')
        out.append('</ul></section>')
    out.append('</main>')
    script = '''<script>
(function () {
  var q = document.getElementById('cs-q'), st = document.getElementById('cs-status');
  var items = [].slice.call(document.querySelectorAll('.cs-item')), groups = [].slice.call(document.querySelectorAll('.cs-group'));
  function run() {
    var w = q.value.toLowerCase().split(/\\s+/).filter(Boolean), shown = 0;
    items.forEach(function (li) {
      var t = li.textContent.toLowerCase(), ok = w.every(function (x) { return t.indexOf(x) > -1; });
      li.hidden = !ok; if (ok) shown++;
    });
    groups.forEach(function (g) { g.hidden = !g.querySelector('.cs-item:not([hidden])'); });
    st.textContent = w.length ? (shown ? shown + ' match' + (shown > 1 ? 'es' : '') : 'No commands match \\u201c' + q.value + '\\u201d') : '';
  }
  q.addEventListener('input', run);
  var p = new URLSearchParams(location.search).get('q'); if (p) { q.value = p; run(); }
  document.addEventListener('keydown', function (e) { if (e.key === '/' && !/INPUT|TEXTAREA/.test((document.activeElement || {}).tagName)) { e.preventDefault(); q.focus(); } });
  document.addEventListener('click', function (e) {
    var b = e.target.closest('.cs-copy'); if (!b) return;
    var code = b.parentNode.querySelector('code'), txt = code.textContent;
    function done(ok) { b.textContent = ok ? 'Copied' : 'Press Ctrl+C'; b.classList.toggle('is-copied', ok); setTimeout(function () { b.textContent = 'Copy'; b.classList.remove('is-copied'); }, 1600); }
    if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(txt).then(function () { done(true); }, function () { sel(); });
    else sel();
    function sel() { var r = document.createRange(); r.selectNodeContents(code); var s = getSelection(); s.removeAllRanges(); s.addRange(r); done(false); }
  });
})();
</script>'''
    open('cheatsheet.html', 'w', encoding='utf-8').write(shell('Command cheatsheet', f'{total} short commands and queries from the posts &mdash; Oracle, RMAN, Data Guard, Azure, Kubernetes, MongoDB &mdash; searchable and copyable.'.replace('&mdash;', '-'), 'cheatsheet.html', '\n'.join(out), script))
    return total, len(order)

# ---------------------------------------------------------------- learning paths
series = {}
for m in re.finditer(r"name: '([^']+)', blurb: '([^']*)',\s*slugs: \[(.*?)\]", open('series.js', encoding='utf-8').read(), re.S):
    series[m.group(1)] = (m.group(2), re.findall(r"'([^']+)'", m.group(3)))

# each step is a series name, or ('post', slug, why)
PATHS = [
    ('Run an Oracle database with a safety net', 'Oracle DBA', 'For someone who can already install a database and wants to keep it available and recoverable.',
     [('post', 'oracle-linux7-installation', 'A clean Linux base to build on'),
      ('post', 'rman-commands', 'The backup and recovery commands you will use most'),
      'Data Guard 19c lab', 'RAC & ASM lab', 'GoldenGate 21c and 23ai', 'Non-CDB to PDB']),
    ('Build a homelab from bare metal', 'Homelab', 'From an empty server to virtual machines, your own certificates and remote access you can trust.',
     ['Proxmox VE', 'VMware vSphere', 'Homelab CA with Vault', 'Cloudflare Zero Trust homelab', 'Open-source PAM']),
    ('Windows and Azure, step by step', 'Cloud', 'Build a domain, then move to Azure: subscriptions, networking, DNS and storage, ending with databases.',
     ['Windows Server admin lab', 'Azure hands-on labs', 'Azure SQL migrations']),
    ('From containers to Kubernetes', 'Containers', 'Run Oracle in Docker first, then learn how Kubernetes schedules and heals the same workloads.',
     ['Docker on Oracle Linux', 'Kubernetes basics']),
    ('MongoDB from install to replica set', 'MongoDB', 'One long series, in order: install, model your data, secure it and replicate it.',
     ['MongoDB from scratch']),
]

def build_paths():
    out = ['<main class="wrap extra-wrap">', '<div class="extra-head"><h1 class="extra-title">Learning paths</h1>',
           '<p class="extra-lead">The posts are written one at a time, but most of them belong to a bigger build. Each path puts the series in an order that works if you are starting fresh. Tick-marks show what you have already read on this device.</p></div>',
           '<div class="paths">']
    n_steps = 0
    for i, (title, tag, lead, steps) in enumerate(PATHS, 1):
        total = []
        items = []
        for st in steps:
            if isinstance(st, tuple):
                p = by_slug.get(st[1]);
                if not p: sys.exit('paths: unknown post ' + st[1])
                items.append(('post', p['t'], st[2], [st[1]], p['u']))
                total.append(st[1])
            else:
                if st not in series: sys.exit('paths: unknown series ' + st)
                blurb, slugs = series[st]
                slugs = [s for s in slugs if s in by_slug]
                items.append(('series', st, blurb, slugs, None)); total += slugs
        n_steps += len(items)
        out.append(f'<section class="path" data-slugs="{esc(" ".join(total))}" id="path-{i}"><header class="path-head"><span class="path-tag">{esc(tag)}</span>'
                   f'<h2>{esc(title)}</h2><p>{esc(lead)}</p><p class="path-prog" aria-live="polite"><span class="pp-bar"><i></i></span><span class="pp-txt"></span></p></header><ol class="path-steps">')
        for kind, name, blurb, slugs, url in items:
            if kind == 'post':
                out.append(f'<li class="step-item" data-slugs="{esc(" ".join(slugs))}"><div class="si-main"><a class="si-title" href="/{esc(url)}">{esc(name)}</a><p>{esc(blurb)}</p></div><span class="si-count">1 post</span></li>')
            else:
                lis = ''.join(f'<li data-slug="{esc(s)}"><a href="/{esc(by_slug[s]["u"])}">{esc(by_slug[s]["t"])}</a></li>' for s in slugs)
                out.append(f'<li class="step-item" data-slugs="{esc(" ".join(slugs))}"><details><summary><span class="si-main"><span class="si-title">{esc(name)}</span><span class="si-blurb">{esc(blurb)}</span></span>'
                           f'<span class="si-count">{len(slugs)} parts</span></summary><ol class="si-posts">{lis}</ol></details></li>')
        out.append('</ol></section>')
    out.append('</div></main>')
    script = '''<script>
(function () {
  var read = {}; try { JSON.parse(localStorage.getItem('nbRead') || '[]').forEach(function (s) { read[s] = 1; }); } catch (e) {}
  [].forEach.call(document.querySelectorAll('[data-slug]'), function (li) { if (read[li.dataset.slug]) li.classList.add('is-read'); });
  [].forEach.call(document.querySelectorAll('.step-item'), function (li) {
    var s = li.dataset.slugs.split(' '), d = s.filter(function (x) { return read[x]; }).length;
    if (d === s.length) li.classList.add('is-done');
    var c = li.querySelector('.si-count'); if (d && c) c.textContent += ' \\u00b7 ' + d + ' read';
  });
  [].forEach.call(document.querySelectorAll('.path'), function (p) {
    var s = p.dataset.slugs.split(' '), d = s.filter(function (x) { return read[x]; }).length;
    p.querySelector('.pp-bar i').style.width = Math.round(100 * d / s.length) + '%';
    p.querySelector('.pp-txt').textContent = d + ' of ' + s.length + ' posts read';
  });
  var first = document.querySelector('.step-item:not(.is-done) details'); if (first && location.hash === '') first.open = false;
})();
</script>'''
    open('paths.html', 'w', encoding='utf-8').write(shell('Learning paths', 'Five ordered routes through the series: Oracle DBA, homelab, Windows and Azure, containers to Kubernetes, MongoDB.', 'paths.html', '\n'.join(out), script))
    return len(PATHS), n_steps


# ---------------------------------------------------------------- about
# Edit the text here; the numbers, topics and series are filled in from the posts.
BIO = [
    "I&rsquo;m Sunke Nithin. I write up cloud, database and network builds in enough detail that you could repeat them &mdash; including the parts that went wrong.",
    "Most posts start as notes from my own lab: a database that had to be recovered, a server that had to be built twice, a network that would not route. I clean the notes up, keep the real commands, and say what I would do differently.",
]
HOW = [
    ("Hands-on first", "Every walkthrough is something I built, so the commands and screenshots come from a working setup, not from documentation."),
    ("Failures included", "Where something broke, the post says what the error was and what fixed it."),
    ("Versions matter", "Posts name the product versions they were written against. Check the date on the page: older posts may need small changes on newer releases."),
]
GITHUB = 'https://github.com/NithinSunke/nithincloudblog'

def build_about():
    import collections
    cats = collections.Counter(p['c'] for p in posts)
    years = sorted({p['d'][:4] for p in posts if p.get('d')})
    out = ['<main class="wrap extra-wrap">', '<div class="extra-head"><h1 class="extra-title">About this blog</h1>']
    out += [f'<p class="extra-lead">{b}</p>' for b in BIO]
    out.append('</div>')
    out.append(f'<dl class="about-stats"><div><dt>Posts</dt><dd>{len(posts)}</dd></div><div><dt>Topics</dt><dd>{len(cats)}</dd></div>'
               f'<div><dt>Series</dt><dd>{len(series)}</dd></div><div><dt>Written</dt><dd>{years[0]}&ndash;{years[-1]}</dd></div></dl>')
    out.append('<section class="about-sec"><h2 class="section">How the posts are written</h2><ul class="about-how">'
               + ''.join(f'<li><strong>{esc(t)}</strong><span>{d}</span></li>' for t, d in HOW) + '</ul></section>')
    out.append('<section class="about-sec"><h2 class="section">What I write about</h2><ul class="cs-jump about-topics">'
               + ''.join(f'<li><a href="/index.html?q={esc(c.replace(" ", "%20").replace("&", "%26"))}">{esc(c)} <span>{n}</span></a></li>' for c, n in cats.most_common()) + '</ul></section>')
    out.append('<section class="about-sec"><h2 class="section">Where to start</h2><p class="extra-lead">New here? The <a href="/paths.html">learning paths</a> put the series in order, and the <a href="/cheatsheet.html">command cheatsheet</a> is the quick way back to a command you half remember.</p></section>')
    out.append(f'<section class="about-sec"><h2 class="section">Follow and contribute</h2><p class="extra-lead">New posts appear in the <a href="/feed.xml">RSS feed</a>. The whole site is plain HTML in a <a href="{GITHUB}" rel="noopener">public GitHub repository</a>; if you spot a mistake in a post, an issue there is the best way to report it.</p></section>')
    out.append('</main>')
    open('about.html', 'w', encoding='utf-8').write(shell('About', 'Who writes Nithin Cloud Blog, how the posts are written, and where to start.', 'about.html', '\n'.join(out)))

if __name__ == '__main__':
    t, c = build_cheatsheet()
    a, b = build_paths()
    build_about()
    print(f'cheatsheet: {t} commands in {c} topics; paths: {a} paths, {b} steps')
