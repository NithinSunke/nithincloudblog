/* Sets <html data-theme> before first paint (saved choice, else system setting)
   and wires every .theme-toggle button, including ones injected later. */
(function () {
  var root = document.documentElement, KEY = 'theme';
  function saved() { try { var t = localStorage.getItem(KEY); return t === 'light' || t === 'dark' ? t : null; } catch (e) { return null; } }
  function system() { return window.matchMedia && matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'; }
  function apply(t) {
    root.setAttribute('data-theme', t);
    var m = document.querySelector('meta[name="theme-color"]');
    if (m) m.setAttribute('content', t === 'light' ? '#f2f4fb' : '#0b0f1a');
    [].forEach.call(document.querySelectorAll('.theme-toggle'), function (b) {
      b.setAttribute('aria-pressed', t === 'light' ? 'true' : 'false');
      b.setAttribute('title', t === 'light' ? 'Switch to dark theme' : 'Switch to light theme');
    });
  }
  apply(saved() || system());
  document.addEventListener('DOMContentLoaded', function () { apply(root.getAttribute('data-theme')); });
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('.theme-toggle');
    if (!b) return;
    var next = root.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
    try { localStorage.setItem(KEY, next); } catch (err) {}
    apply(next);
  });
  // follow the system setting live, but only while the visitor hasn't chosen
  if (window.matchMedia) {
    var mq = matchMedia('(prefers-color-scheme: light)');
    var onChange = function () { if (!saved()) apply(system()); };
    if (mq.addEventListener) mq.addEventListener('change', onChange);
  }

  // phones: a shorter placeholder so the search box isn't cut off
  document.addEventListener('DOMContentLoaded', function () {
    if (!window.matchMedia || !matchMedia('(max-width: 640px)').matches) return;
    [].forEach.call(document.querySelectorAll('input[type="search"][placeholder]'), function (i) { i.setAttribute('placeholder', 'Search'); });
  });
  window.addEventListener('load', function () {
    if (!window.matchMedia || !matchMedia('(max-width: 640px)').matches) return;
    [].forEach.call(document.querySelectorAll('input[type="search"][placeholder]'), function (i) { i.setAttribute('placeholder', 'Search'); });
  });
})();
