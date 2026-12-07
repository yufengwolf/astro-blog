/*!
 * rail-adapter.js — 星野笔记 ↔ yufeng 共享侧栏桥接
 *
 * 职责：
 *   1. URL ?lang= / ?theme= 接力（跨站从共享侧栏点进来时还原语言/主题）
 *   2. Material 主题（body[data-md-color-scheme]）→ html[data-theme]（rail.js 读取）
 *   3. 把 Material 原生左侧导航的顶级项提取为顶部一行标签栏（避免与共享侧栏冲突）
 *
 * 顺序：必须在 i18n.js 之前加载（extra_javascript 里排最前），
 *       这样 ?lang= 写入 localStorage 后 i18n.js boot 才能读到。
 */
(function () {
  'use strict';

  /* ---- 1. URL 接力：只取白名单值，写入语言存储与 Material 主题 radio ---- */
  try {
    var q = new URLSearchParams(location.search);
    var qlang = q.get('lang');
    if (qlang === 'en' || qlang === 'zh') {
      localStorage.setItem('astro-site-lang', qlang);
    }
    var qtheme = q.get('theme');
    if (qtheme === 'light' || qtheme === 'dark') {
      var wantScheme = qtheme === 'light' ? 'default' : 'slate';
      document.body.setAttribute('data-md-color-scheme', wantScheme);
      // Material 通过 radio 切换主题，同步勾选状态（palette_0=slate, palette_1=default）
      var radio = document.getElementById(qtheme === 'light' ? '__palette_1' : '__palette_0');
      if (radio) radio.checked = true;
    }
  } catch (e) { /* 隐私模式忽略 */ }

  /* ---- 2. 主题桥接：Material 的 body[data-md-color-scheme] → html[data-theme] ---- */
  function syncTheme() {
    var scheme = document.body.getAttribute('data-md-color-scheme') || 'slate';
    var theme = scheme === 'default' ? 'light' : 'dark';
    if (document.documentElement.getAttribute('data-theme') !== theme) {
      document.documentElement.setAttribute('data-theme', theme);
    }
  }
  syncTheme();
  if (typeof MutationObserver !== 'undefined') {
    new MutationObserver(syncTheme).observe(document.body, {
      attributes: true, attributeFilter: ['data-md-color-scheme']
    });
  }

  /* ---- 3. 顶部标签栏：从 Material 原生导航提取顶级项 ---- */
  // 标签文案走 i18n.js 的 siteT(key)，语言切换时重渲染；href 用原生 DOM 的
  // 相对链接（MkDocs 已按每个页面的路径正确生成），不硬编码。
  // MkDocs nav 顺序固定：首页 / 对比 / 天体库 / 太阳系3D / 宇宙层级。
  // 不用 href 文本匹配——子页面 href 是 ../.. / ../ 这类相对深度，不可靠。
  var NAV_KEYS = ['navOverview', 'navCompare', 'navLibrary', 'navSolar', 'navUniverse'];
  var navItems = [];

  // Material 只把 active 标在子导航项上（如 objects/earth 的 active 在子 li），
  // 顶级标签需自己按 URL 路径前缀判定：取与当前路径匹配最长的那个 href。
  function resolveActive() {
    var here = location.pathname.replace(/\/$/, '') || '/';
    var best = -1, bestLen = -1;
    navItems.forEach(function (it, i) {
      var p;
      try { p = new URL(it.href, location.href).pathname.replace(/\/$/, '') || '/'; }
      catch (e) { return; }
      var match = (here === p) || (p !== '/' && here.indexOf(p + '/') === 0);
      if (match && p.length > bestLen) { best = i; bestLen = p.length; }
    });
    navItems.forEach(function (it, i) { it.active = (i === best); });
  }

  function labelFor(item) {
    if (window.siteT && item.key) {
      var v = window.siteT(item.key);
      if (v && v !== item.key) return v;
    }
    return item.zh || item.text;
  }

  function renderTopNav() {
    var bar = document.getElementById('astro-topnav');
    if (!bar || !navItems.length) return;
    resolveActive();
    bar.innerHTML = navItems.map(function (it) {
      return '<a href="' + it.href + '"' + (it.active ? ' class="is-active" aria-current="page"' : '') +
        '>' + labelFor(it) + '</a>';
    }).join('');
  }

  function buildTopNav() {
    if (document.getElementById('astro-topnav')) return;
    var list = document.querySelector('.md-nav--primary > ul.md-nav__list');
    if (!list) return;
    Array.prototype.forEach.call(list.children, function (li) {
      var a = li.querySelector(':scope > a.md-nav__link');
      if (!a) return;
      var key = NAV_KEYS[navItems.length];  // 按 DOM 顺序绑定，超出 5 项的忽略
      if (!key) return;
      var href = a.getAttribute('href') || '';
      navItems.push({
        href: href,
        key: key,
        zh: (a.textContent || '').replace(/\s+/g, ' ').trim(),
        text: (a.textContent || '').replace(/\s+/g, ' ').trim(),
        active: li.classList.contains('md-nav__item--active') ||
                a.classList.contains('md-nav__link--active')
      });
    });
    if (!navItems.length) return;

    var bar = document.createElement('nav');
    bar.id = 'astro-topnav';
    bar.className = 'astro-topnav';
    bar.setAttribute('aria-label', '站点导航');
    document.body.appendChild(bar);
    renderTopNav();
  }

  // i18n.js 切语言后重渲染标签栏文案
  document.addEventListener('site:langchange', renderTopNav);
  // 语言按钮首次 mount 可能晚于本脚本，load 后再渲染一次兜底
  window.addEventListener('load', renderTopNav);

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', buildTopNav);
  } else {
    buildTopNav();
  }
})();
