/* Aurora Glass menu bar for post pages. One script, no per-page markup.
   Finds the site root from this script's own src, so it works from any folder depth. */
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
    '</div>';
  document.body.insertBefore(bar, document.body.firstChild);
})();
