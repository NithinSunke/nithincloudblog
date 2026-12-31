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
    document.body.appendChild(foot);
  }

  if (window.BLOG_SERIES) { build(); return; }
  var sc = document.createElement('script');
  sc.src = root + 'series.js';
  sc.onload = build;
  document.head.appendChild(sc);
})();
