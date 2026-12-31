/* Aurora Glass menu bar + series navigation for post pages.
   One script, no per-page markup. Finds the site root from its own src. */
(function () {
  var me = document.currentScript;
  if (!me || document.querySelector('.post-nav')) return;
  var root = me.getAttribute('src').replace(/post-nav\.js.*$/, '');

  var bar = document.createElement('header');
  bar.className = 'post-nav';
  bar.innerHTML =
    '<div class="pn-bar">' +
      '<a class="pn-brand" href="' + root + 'index.html"><span class="pn-mark" aria-hidden="true">N</span>' +
      '<span class="pn-name">Nithin<strong>Cloud</strong>Blog</span></a>' +
      '<nav class="pn-links" aria-label="Site">' +
        '<a href="' + root + 'index.html#posts">Articles</a>' +
        '<a href="' + root + 'index.html#series">Series</a>' +
        '<a href="' + root + 'index.html#about">About</a></nav>' +
      '<form class="pn-search" role="search" action="' + root + 'index.html" method="get">' +
        '<label class="pn-sr" for="pn-q">Search articles</label>' +
        '<input id="pn-q" name="q" type="search" placeholder="Search articles…" autocomplete="off">' +
      '</form>' +
      '<button class="theme-toggle" type="button" aria-label="Toggle light and dark theme" aria-pressed="false"><svg class="i-sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg><svg class="i-moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg></button>' +
    '</div>';
  document.body.insertBefore(bar, document.body.firstChild);
  var endBox = document.createElement('div');
  endBox.className = 'post-end';
  document.body.appendChild(endBox);

  /* ---------- series navigation ---------- */
  var path = location.pathname.split('/').filter(Boolean);
  var slug = decodeURIComponent(path[path.length - 2] || '');
  // nested lab pages (…/<series-folder>/<task>/<task>.html) belong to their hub post
  var rootSlug = '';
  var rs = root.replace(/\.\.\//g, '');            // '' when depth is ignored; derive from DOM depth instead
  var depth = (root.match(/\.\.\//g) || []).length; // 1 = top-level post, 2+ = nested
  if (depth >= 2) rootSlug = decodeURIComponent(path[path.length - 1 - depth] || '');

  function build() {
    var all = window.BLOG_SERIES || [], titles = window.BLOG_TITLES || {};
    var hits = [];
    all.forEach(function (s) {
      var i = s.slugs.indexOf(slug);
      if (i < 0 && rootSlug) i = s.slugs.indexOf(rootSlug);
      if (i >= 0) hits.push({ s: s, i: i });
    });
    if (!hits.length) return;
    var h = hits[0], s = h.s, n = s.slugs.length;
    var link = function (sl) { return root + sl + '/' + sl + '.html'; };
    var label = function (sl) { return titles[sl] || sl.replace(/-/g, ' '); };
    var prev = h.i > 0 ? s.slugs[h.i - 1] : null;
    var next = h.i < n - 1 ? s.slugs[h.i + 1] : null;
    var esc = function (t) { return String(t).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;'); };
    var all_href = root + 'index.html?series=' + encodeURIComponent(s.name) + '#posts';

    var nested = !!rootSlug && s.slugs.indexOf(slug) < 0;
    if (nested) { var hub = rootSlug; }
    var banner = document.createElement('aside');
    banner.className = 'series-banner';
    banner.setAttribute('aria-label', 'Series');
    banner.innerHTML =
      '<span class="sb-kicker">Series</span>' +
      '<a class="sb-name" href="' + all_href + '">' + esc(s.name) + '</a>' +
      (nested
        ? '<span class="sb-part">A task in this lab · <a href="' + link(hub) + '">back to the overview</a></span>'
        : '<span class="sb-part">Part ' + (h.i + 1) + ' of ' + n + '</span>' +
          '<span class="sb-dots" aria-hidden="true">' + s.slugs.map(function (_, k) {
            return '<i' + (k === h.i ? ' class="on"' : '') + '></i>'; }).join('') + '</span>');
    bar.appendChild(banner);

    if (nested) return;   // task pages: banner only, no prev/next between series posts
    var foot = document.createElement('nav');
    foot.className = 'series-foot';
    foot.setAttribute('aria-label', 'Series navigation: ' + s.name);
    foot.innerHTML =
      '<p class="sf-head">' + esc(s.name) + ' · Part ' + (h.i + 1) + ' of ' + n + '</p>' +
      '<div class="sf-row">' +
        (prev ? '<a class="sf-btn sf-prev" href="' + link(prev) + '"><small>← Previous</small><span>' + esc(label(prev)) + '</span></a>' : '<span></span>') +
        (next ? '<a class="sf-btn sf-next" href="' + link(next) + '"><small>Next →</small><span>' + esc(label(next)) + '</span></a>' : '<span class="sf-done">End of series ✓ <a href="' + all_href + '">See all parts</a></span>') +
      '</div>' +
      '<a class="sf-all" href="' + all_href + '">All ' + n + ' parts in this series</a>';
    endBox.insertBefore(foot, endBox.firstChild);
  }

  /* ---------- tags, updated date, contents, related posts ---------- */
  var esc2 = function (t) { return String(t).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;'); };
  var tagHref = function (t) { return root + 'index.html?tag=' + encodeURIComponent(t) + '#posts'; };

  // tags in the byline open the filtered list on the home page
  [].forEach.call(document.querySelectorAll('.tsn-post .meta .tag'), function (sp) {
    var a = document.createElement('a');
    a.className = sp.className; a.textContent = sp.textContent.trim();
    a.href = tagHref(a.textContent); a.title = 'More posts tagged ' + a.textContent;
    sp.parentNode.replaceChild(a, sp);
  });

  // contents list: a rail on wide screens, a floating button elsewhere
  function buildToc() {
    var scope = document.querySelector('.tsn-post') || document.querySelector('main') || document.body;
    var hs = [].filter.call(scope.querySelectorAll('h2'), function (h) {
      return !h.closest('.post-nav,.post-end,.toc,.series-banner') && h.textContent.trim() && !/^(in this post|contents|related)/i.test(h.textContent.trim());
    });
    if (hs.length < 4) return;
    var used = {};
    hs.forEach(function (h, i) {
      if (!h.id) {
        var id = h.textContent.trim().toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 48) || 'section-' + i;
        while (used[id] || document.getElementById(id)) id += '-' + i;
        h.id = id;
      }
      used[h.id] = true;
    });
    var box = document.createElement('aside');
    box.className = 'toc-rail';
    box.setAttribute('aria-label', 'Contents');
    box.innerHTML = '<button class="toc-fab" type="button" aria-expanded="false" aria-controls="toc-panel">' +
      '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16M4 12h10M4 18h14"/></svg><span>Contents</span></button>' +
      '<nav class="toc-panel" id="toc-panel"><p class="toc-title">On this page</p><ol>' +
      hs.map(function (h) {
        return '<li><a href="#' + esc2(h.id) + '">' + esc2([].map.call(h.childNodes, function (n) { return n.nodeType === 1 && n.classList.contains('h-link') ? '' : n.textContent; }).join(' ').replace(/\s+/g, ' ').trim()) + '</a></li>';
      }).join('') + '</ol></nav>';
    document.body.appendChild(box);
    var fab = box.querySelector('.toc-fab');
    fab.addEventListener('click', function () {
      var open = !box.classList.contains('is-open');
      box.classList.toggle('is-open', open); fab.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
    box.addEventListener('click', function (e) {
      if (e.target.closest('a') && window.innerWidth < 1680) { box.classList.remove('is-open'); fab.setAttribute('aria-expanded', 'false'); }
    });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') box.classList.remove('is-open'); });
    var links = [].slice.call(box.querySelectorAll('a'));
    function spy() {
      var cur = 0, line = 140;
      hs.forEach(function (h, i) { if (h.getBoundingClientRect().top <= line) cur = i; });
      links.forEach(function (a, i) {
        var on = i === cur; a.classList.toggle('is-current', on);
        if (on) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current');
      });
      var cl = links[cur], pn = box.querySelector('.toc-panel');
      if (cl && pn.scrollHeight > pn.clientHeight) { var r = cl.getBoundingClientRect(), pr = pn.getBoundingClientRect(); if (r.top < pr.top || r.bottom > pr.bottom) pn.scrollTop += r.top - pr.top - 60; }
    }
    var tick = false, lastY = window.pageYOffset;
    window.addEventListener('scroll', function () { if (!tick) { tick = true; requestAnimationFrame(function () { tick = false; spy();
      var y = window.pageYOffset; if (Math.abs(y - lastY) > 8) { box.classList.toggle('is-away', y > lastY && y > 400 && !box.classList.contains('is-open')); lastY = y; } }); } }, { passive: true });
    window.addEventListener('resize', spy);
    spy();
  }

  function buildMore(list) {
    var key = rootSlug || slug;
    var me = list.filter(function (p) { return p.s === key; })[0];
    if (!me) return;
    if (me.up) {
      var h1 = document.querySelector('h1');
      if (h1 && !document.querySelector('.updated')) {
        var u = document.createElement('p'); u.className = 'updated';
        var dt = new Date(me.up + 'T00:00:00');
        u.innerHTML = '<span aria-hidden="true">↻</span> Updated <time datetime="' + me.up + '">' +
          dt.toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }) + '</time>';
        h1.insertAdjacentElement('afterend', u);
      }
    }
    if (rootSlug) return;     // nested lab tasks: related belongs to the overview
    var inSeries = [];
    (window.BLOG_SERIES || []).forEach(function (s) { if (s.slugs.indexOf(key) >= 0) inSeries = s.slugs; });
    var scored = list.filter(function (p) { return p.s !== key && inSeries.indexOf(p.s) < 0; }).map(function (p) {
      var shared = p.g.filter(function (t) { return me.g.indexOf(t) >= 0; });
      return { p: p, shared: shared, score: shared.length * 3 + (p.c === me.c ? 2 : 0) };
    }).filter(function (x) { return x.score > 0; })
      .sort(function (a, b) { return b.score - a.score || (b.p.d > a.p.d ? 1 : -1); }).slice(0, 3);
    if (!scored.length) return;
    var sec = document.createElement('section');
    sec.className = 'related';
    sec.setAttribute('aria-label', 'Related posts');
    sec.innerHTML = '<h2 class="rel-head">Keep reading</h2><div class="rel-grid">' + scored.map(function (x) {
      var why = x.shared.length ? x.shared.slice(0, 3).join(' · ') : x.p.c;
      return '<a class="rel-card" href="' + root + x.p.u + '"><span class="rel-topic">' + esc2(x.p.c) + '</span>' +
        '<span class="rel-title">' + esc2(x.p.t) + '</span><span class="rel-why">' + esc2(why) + '</span></a>';
    }).join('') + '</div><p class="rel-all"><a href="' + tagHref((me.g[0] || '')) + '">More posts tagged ' + esc2(me.g[0] || '') + ' →</a></p>';
    endBox.appendChild(sec);
  }

  /* ---------- heading links: hover a heading, click # to copy a link to that section ---------- */
  (function () {
    var scope = document.querySelector('.tsn-post') || document.querySelector('main') || document.body;
    var used = {};
    [].forEach.call(document.querySelectorAll('[id]'), function (e) { used[e.id] = 1; });
    [].forEach.call(scope.querySelectorAll('h2, h3'), function (h) {
      if (h.closest('.post-nav,.post-end,.toc,.series-banner') || !h.textContent.trim()) return;
      if (!h.id) {
        var id = h.textContent.trim().toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 48) || 'section';
        var base = id, n = 2; while (used[id]) id = base + '-' + n++;
        h.id = id;
      }
      used[h.id] = 1;
      var a = document.createElement('a');
      a.className = 'h-link'; a.href = '#' + h.id; a.setAttribute('aria-label', 'Copy link to this section'); a.textContent = '#';
      a.addEventListener('click', function (e) {
        e.preventDefault();
        var url = location.origin + location.pathname + '#' + h.id;
        history.replaceState(null, '', '#' + h.id);
        h.scrollIntoView({ block: 'start' });
        var done = function () { a.classList.add('is-copied'); a.setAttribute('data-tip', 'Link copied'); setTimeout(function () { a.classList.remove('is-copied'); a.removeAttribute('data-tip'); }, 1500); };
        if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(url).then(done, function () {});
      });
      h.appendChild(a);
    });
  })();

  /* ---------- copy buttons (only where a post doesn't already have one) ---------- */
  [].forEach.call(document.querySelectorAll('pre'), function (pre) {
    if (pre.closest('.post-nav,.post-end')) return;
    if (pre.querySelector('.copy,.cp-btn') || (pre.parentNode && pre.parentNode.querySelector(':scope > .copy,:scope > .cp-btn'))) return;
    if ((pre.textContent || '').trim().length < 6) return;
    var wrap = document.createElement('div');
    wrap.className = 'cp-wrap';
    pre.parentNode.insertBefore(wrap, pre);
    wrap.appendChild(pre);
    var b = document.createElement('button');
    b.type = 'button'; b.className = 'cp-btn'; b.textContent = 'Copy'; b.setAttribute('aria-label', 'Copy code to clipboard');
    wrap.appendChild(b);
    b.addEventListener('click', function () {
      var txt = pre.innerText.replace(/\s+$/, '');
      var done = function (ok) { b.textContent = ok ? 'Copied ✓' : 'Press Ctrl+C'; setTimeout(function () { b.textContent = 'Copy'; }, 1600); };
      if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(txt).then(function () { done(true); }, function () { done(false); });
      else { var ta = document.createElement('textarea'); ta.value = txt; ta.style.cssText = 'position:fixed;opacity:0'; document.body.appendChild(ta); ta.select(); var ok = false; try { ok = document.execCommand('copy'); } catch (e) {} ta.remove(); done(ok); }
    });
  });

  /* ---------- reading progress (long posts only) ---------- */
  (function () {
    var tall = function () { return document.documentElement.scrollHeight > window.innerHeight * 2.5; };
    if (!tall()) return;
    var bar = document.createElement('div'); bar.className = 'read-progress'; bar.setAttribute('aria-hidden', 'true');
    document.body.appendChild(bar);
    var tick = false;
    function upd() {
      var max = document.documentElement.scrollHeight - window.innerHeight;
      bar.style.transform = 'scaleX(' + (max > 0 ? Math.min(1, window.pageYOffset / max) : 0) + ')';
    }
    window.addEventListener('scroll', function () { if (!tick) { tick = true; requestAnimationFrame(function () { tick = false; upd(); }); } }, { passive: true });
    window.addEventListener('resize', upd); upd();
  })();

  /* ---------- long output blocks collapse (Show all N lines) ---------- */
  [].forEach.call(document.querySelectorAll('pre'), function (pre) {
    if (pre.closest('.post-nav,.post-end')) return;
    var lines = (pre.textContent || '').replace(/\s+$/, '').split('\n').length;
    if (lines < 30) return;
    pre.classList.add('is-collapsed');
    var b = document.createElement('button');
    b.type = 'button'; b.className = 'cp-more'; b.textContent = 'Show all ' + lines + ' lines'; b.setAttribute('aria-expanded', 'false');
    pre.parentNode.insertBefore(b, pre.nextSibling);
    b.addEventListener('click', function () {
      var open = pre.classList.toggle('is-collapsed') === false;
      b.textContent = open ? 'Collapse' : 'Show all ' + lines + ' lines'; b.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  });

  /* ---------- remember what you have read (shown as dots on the home page's series tiles) ---------- */
  (function () {
    var key = rootSlug || slug, done = false;
    function mark() {
      if (done) return; done = true;
      try { var a = JSON.parse(localStorage.getItem('nbRead') || '[]'); if (a.indexOf(key) < 0) { a.push(key); localStorage.setItem('nbRead', JSON.stringify(a)); } } catch (e) {}
    }
    function check() {
      var max = document.documentElement.scrollHeight - window.innerHeight;
      if (max <= 0 || window.pageYOffset / max > 0.6) mark();
    }
    window.addEventListener('scroll', check, { passive: true });
    setTimeout(check, 4000);
  })();

  buildToc();
  fetch(root + 'posts.json').then(function (r) { return r.json(); }).then(buildMore).catch(function () {});

  if (window.BLOG_SERIES) { build(); return; }
  var sc = document.createElement('script');
  sc.src = root + 'series.js';
  sc.onload = build;
  document.head.appendChild(sc);
})();
