/**
 * astro-explore.js — 天体总览页交互（原生 JS，无依赖）
 * 只对服务端预渲染的卡片 DOM 做筛选/排序/搜索，不请求任何数据接口。
 * 另含一段全局增强（每页注入，先于页面逻辑执行）：
 *   Markdown 表格包进横向滚动容器（移动端多列表格必需，附首列固定）
 */
(function () {
  "use strict";

  // ---- 全局增强 1：表格横向滚动包裹 ----
  // 生成页渲染的 Markdown 表格是裸 <table>（自身无法 overflow），移动端
  // 10 列总表会被挤压变形。包一层 .table-scroll（overflow-x:auto + 首列 sticky）。
  // 按列数加 --wide：只有 3 列及以上的宽表才需要 min-width:40rem 触发横滚；
  // 详情页的两列参数表不该被 40rem 撑宽（否则桌面/手机都会横溢），
  // 交由 CSS 让它 100% 贴合容器、长文本折行。
  function wrapTables(root) {
    (root || document).querySelectorAll(".md-typeset table").forEach(function (t) {
      if (t.parentElement && t.parentElement.classList.contains("table-scroll")) return;
      var head = t.tHead;
      var cols = head && head.rows.length ? head.rows[0].cells.length
               : (t.rows.length ? t.rows[0].cells.length : 0);
      var wrap = document.createElement("div");
      wrap.className = "table-scroll" + (cols >= 3 ? " table-scroll--wide" : "");
      t.parentNode.insertBefore(wrap, t);
      wrap.appendChild(t);
      var check = function () {
        wrap.classList.toggle("is-scrollable", wrap.scrollWidth > wrap.clientWidth + 1);
      };
      check();
      wrap.addEventListener("scroll", check, { passive: true });
      window.addEventListener("resize", check);
      // 页面资源全部加载完成后重算一次，避免字体/图片影响宽度判断
      window.addEventListener("load", check);
    });
  }
  wrapTables(document);
  window.astroWrapTables = wrapTables;

  // ---- 天体总览页：分类筛选 / 排序（搜索统一由顶栏全站搜索承担）----
  var grid = document.querySelector(".astro-grid");
  if (!grid) return;

  var cards = Array.prototype.slice.call(grid.querySelectorAll('.astro-card'));
  var catSel = document.getElementById('astro-cat');
  var sortSel = document.getElementById('astro-sort');
  var countEl = document.getElementById('astro-count');
  var emptyEl = document.getElementById('astro-empty');
  var state = { cat: 'all', sort: 'radius' };

  // 分类选项的显示文案随全站语言切换重建，计数保留在 data-count。
  var catDefs = [];
  if (catSel) {
    catDefs = Array.prototype.slice.call(catSel.options).map(function (op) {
      return { value: op.value, count: op.getAttribute('data-count') || '' };
    });
  }
  function catLabel(key, count) {
    var label = key === 'all'
      ? (window.siteT ? window.siteT('all') : '全部')
      : (window.siteCat ? window.siteCat(key) : key);
    return count ? label + ' ' + count : label;
  }
  function fillCatOptions() {
    if (!catSel) return;
    catSel.innerHTML = '';
    catDefs.forEach(function (d) {
      var op = document.createElement('option');
      op.value = d.value;
      if (d.count) op.setAttribute('data-count', d.count);
      op.textContent = catLabel(d.value, d.count);
      catSel.appendChild(op);
    });
    catSel.value = state.cat;
  }

  function num(el, key) {
    var v = el.getAttribute('data-' + key);
    if (v === null || v === '') return null;
    var n = parseFloat(v);
    return isNaN(n) ? null : n;
  }

  function apply() {
    var shown = cards.filter(function (c) {
      return state.cat === 'all' || c.getAttribute('data-category') === state.cat;
    });

    if (state.sort === 'name') {
      shown.sort(function (a, b) {
        return (a.getAttribute('data-name') || '').localeCompare(b.getAttribute('data-name') || '', 'zh');
      });
    } else {
      shown.sort(function (a, b) {
        var va = num(a, state.sort);
        var vb = num(b, state.sort);
        if (va === null && vb === null) return 0;
        if (va === null) return 1;   // 无数据的排最后
        if (vb === null) return -1;
        return vb - va;              // 降序：大的在前
      });
    }

    var inShown = {};
    shown.forEach(function (c) { inShown[c.getAttribute('data-name')] = true; });
    shown.forEach(function (c) { grid.appendChild(c); c.hidden = false; });
    cards.forEach(function (c) {
      if (!inShown[c.getAttribute('data-name')]) c.hidden = true;
    });

    if (countEl) {
      var tpl = window.siteT ? window.siteT('objectCount') : '显示 {shown} / {total} 个天体';
      countEl.textContent = tpl.replace('{shown}', shown.length).replace('{total}', cards.length);
    }
    if (emptyEl) emptyEl.hidden = shown.length > 0;
  }

  // 顶栏切换语言后重建分类选项并重算计数文案（i18n.js 派发 site:langchange）
  if (window.onSiteLang) window.onSiteLang(function () { fillCatOptions(); apply(); });

  if (catSel) catSel.addEventListener('change', function () { state.cat = catSel.value; apply(); });
  if (sortSel) sortSel.addEventListener('change', function () { state.sort = sortSel.value; apply(); });

  fillCatOptions();
  apply();
})();
