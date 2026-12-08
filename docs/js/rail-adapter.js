/*!
 * rail-adapter.js — 星野笔记 ↔ yufeng 共享侧栏桥接
 *
 * 职责：
 *   1. URL ?lang= / ?theme= 接力（跨站从共享侧栏点进来时还原语言/主题）
 *   2. Material 主题（body[data-md-color-scheme]）→ html[data-theme]（rail.js 读取）
 *   3. 站点头部标签栏已由 rail_hook.py 在构建期注入到 Material header 的 <nav> 内，
 *      本脚本不再创建独立 #astro-topnav 浮层，仅做主题桥接。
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
})();
