/*!
 * site-shell.js — 纯静态站点外壳交互（主题切换 / 顶栏高度变量 / 全站轻量搜索）
 * 无第三方依赖；与 i18n.js 通过 siteT() / site:langchange 协作。
 * 搜索索引由 gen_pages.py 生成到 site/search-index.json，首次输入时才懒加载。
 */
(function () {
  'use strict';

  var root = document.documentElement;
  var ROOT = typeof window.SITE_ROOT === 'string' ? window.SITE_ROOT : '';

  function t(key, fallback) {
    if (typeof window.siteT === 'function') {
      var v = window.siteT(key);
      if (v && v !== key) return v;
    }
    return fallback;
  }

  // ---------------------------------------------------------------- 顶栏高度（供搜索面板定位）
  function syncHeaderHeight() {
    var header = document.querySelector('.site-header');
    if (!header) return;
    root.style.setProperty('--site-header-h', header.getBoundingClientRect().height + 'px');
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', syncHeaderHeight);
  } else {
    syncHeaderHeight();
  }
  window.addEventListener('resize', syncHeaderHeight);
  window.addEventListener('load', syncHeaderHeight);

  // ---------------------------------------------------------------- 主题切换
  function theme() {
    return root.getAttribute('data-theme') === 'light' ? 'light' : 'dark';
  }
  function updateThemeAria() {
    var btn = document.getElementById('theme-toggle');
    if (!btn) return;
    var label = theme() === 'dark' ? t('paletteLight', '切换浅色模式')
                                   : t('paletteDark', '切换深色模式');
    btn.setAttribute('aria-label', label);
    btn.setAttribute('title', label);
  }
  function applyTheme(next) {
    var v = next === 'light' ? 'light' : 'dark';
    root.setAttribute('data-theme', v);
    try { localStorage.setItem('yf-theme', v); } catch (e) { /* ignore */ }
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', v === 'light' ? '#f6f7fb' : '#0a0b0f');
    updateThemeAria();
    window.dispatchEvent(new CustomEvent('themechange', { detail: { theme: v } }));
  }
  function initTheme() {
    var btn = document.getElementById('theme-toggle');
    if (!btn) return;
    if (btn.getAttribute('data-bound') !== '1') {
      btn.setAttribute('data-bound', '1');
      btn.addEventListener('click', function () {
        applyTheme(theme() === 'dark' ? 'light' : 'dark');
      });
    }
    // URL 参数优先（跨站接力），其次 localStorage
    try {
      var q = new URLSearchParams(location.search).get('theme');
      if (q === 'light' || q === 'dark') applyTheme(q);
      else updateThemeAria();
    } catch (e) { updateThemeAria(); }
  }

  // ---------------------------------------------------------------- 全站搜索
  var input, panel, indexPromise = null, indexData = null, activeQuery = '';

  function escHtml(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function escReg(s) {
    return String(s).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  }
  function markMatch(text, q) {
    var raw = String(text == null ? '' : text);
    if (!q) return escHtml(raw);
    var re = new RegExp('(' + escReg(q) + ')', 'gi');
    var out = '', last = 0, m;
    while ((m = re.exec(raw))) {
      if (!m[0]) { re.lastIndex++; continue; }
      out += escHtml(raw.slice(last, m.index)) + '<mark>' + escHtml(m[0]) + '</mark>';
      last = m.index + m[0].length;
    }
    return out + escHtml(raw.slice(last));
  }
  function isEn() {
    if (window.SITE_LANG === 'en') return true;
    return /^en/i.test(root.getAttribute('lang') || '');
  }
  function loadIndex() {
    if (indexData) return Promise.resolve(indexData);
    if (indexPromise) return indexPromise;
    indexPromise = fetch(ROOT + 'search-index.json')
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(function (data) {
        indexData = data && Array.isArray(data.items) ? data.items : [];
        return indexData;
      });
    return indexPromise;
  }
  function scoreItem(item, q) {
    var zh = (item[1] || '').toLowerCase();
    var en = (item[2] || '').toLowerCase();
    var catZh = (item[3] || '').toLowerCase();
    var catEn = (item[4] || '').toLowerCase();
    var descZh = (item[5] || '').toLowerCase();
    var descEn = (item[6] || '').toLowerCase();
    var best = 99;
    function check(name, cat, desc) {
      if (name === q) return 0;
      if (name.indexOf(q) === 0) return 1;
      if (name.indexOf(q) !== -1) return 2;
      if (cat.indexOf(q) !== -1) return 3;
      if (desc.indexOf(q) !== -1) return 4;
      return 99;
    }
    best = Math.min(best, check(zh, catZh, descZh), check(en, catEn, descEn));
    return best;
  }
  function renderResults() {
    if (!panel || !input) return;
    var rawQ = input.value.trim();
    activeQuery = rawQ;
    if (!rawQ) { panel.hidden = true; panel.innerHTML = ''; return; }
    panel.hidden = false;
    if (!indexData) {
      panel.innerHTML = '<div class="site-search-status">' + escHtml(t('searchLoading', '搜索中…')) + '</div>';
      return;
    }
    var q = rawQ.toLowerCase();
    var hits = [];
    for (var i = 0; i < indexData.length; i++) {
      var item = indexData[i];
      var sc = scoreItem(item, q);
      if (sc < 99) hits.push({ item: item, score: sc, idx: i });
    }
    hits.sort(function (a, b) {
      return a.score - b.score || a.idx - b.idx;
    });
    if (!hits.length) {
      panel.innerHTML = '<div class="site-search-status">' + escHtml(t('searchEmpty', '没有匹配结果')) + '</div>';
      return;
    }
    var L = isEn() ? 1 : 0;
    var html = hits.slice(0, 16).map(function (h) {
      var it = h.item;
      var name = L ? (it[2] || it[1] || '') : (it[1] || it[2] || '');
      var cat = L ? (it[4] || it[3] || '') : (it[3] || it[4] || '');
      var desc = L ? (it[6] || it[5] || '') : (it[5] || it[6] || '');
      return '<a class="site-search-item" href="' + escHtml(ROOT + it[0]) + '">' +
        '<span class="site-search-item-top">' +
          '<span class="site-search-item-name">' + markMatch(name, rawQ) + '</span>' +
          (cat ? '<span class="site-search-item-cat">' + escHtml(cat) + '</span>' : '') +
        '</span>' +
        (desc ? '<span class="site-search-item-desc">' + markMatch(desc, rawQ) + '</span>' : '') +
        '</a>';
    }).join('');
    panel.innerHTML = html;
  }
  function ensureIndexThenRender(qAtRequest) {
    renderResults();
    if (!input || !input.value.trim()) return;
    loadIndex().then(function () {
      if (input.value.trim() === qAtRequest) renderResults();
    }).catch(function () {
      if (!panel) return;
      panel.hidden = false;
      panel.innerHTML = '<div class="site-search-status">' + escHtml(t('searchError', '搜索索引加载失败')) + '</div>';
    });
  }
  function initSearch() {
    input = document.getElementById('site-search-input');
    panel = document.getElementById('site-search-results');
    if (!input || !panel) return;
    input.setAttribute('role', 'combobox');
    input.setAttribute('aria-autocomplete', 'list');
    input.setAttribute('aria-expanded', 'false');

    input.addEventListener('input', function () {
      var q = input.value.trim();
      if (!q) { renderResults(); input.setAttribute('aria-expanded', 'false'); return; }
      input.setAttribute('aria-expanded', 'true');
      renderResults();
      ensureIndexThenRender(q);
    });
    input.addEventListener('focus', function () {
      if (input.value.trim()) {
        panel.hidden = false;
        input.setAttribute('aria-expanded', 'true');
        renderResults();
      }
    });
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        panel.hidden = true;
        input.setAttribute('aria-expanded', 'false');
        input.blur();
      } else if (e.key === 'Enter') {
        var first = panel.querySelector('a.site-search-item');
        if (first) {
          e.preventDefault();
          location.href = first.getAttribute('href');
        }
      }
    });
    document.addEventListener('click', function (e) {
      if (e.target === input || panel.contains(e.target) || input.closest('.site-search').contains(e.target)) return;
      panel.hidden = true;
      input.setAttribute('aria-expanded', 'false');
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !panel.hidden) {
        panel.hidden = true;
        input.setAttribute('aria-expanded', 'false');
      }
    });
    // 语言切换后同步主题按钮 aria 与搜索结果
    if (typeof window.onSiteLang === 'function') {
      window.onSiteLang(function () {
        updateThemeAria();
        if (panel && !panel.hidden) renderResults();
      });
    }
  }

  function init() {
    syncHeaderHeight();
    initTheme();
    initSearch();
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
  // DOM 内 i18n boot 可能晚于本脚本；onSiteLang 注册放 init 内已足够
  // 若结果面板打开时索引尚未加载，不自动重试请求，保持用户输入驱动。
  window.__siteShell = { applyTheme: applyTheme };
})();
