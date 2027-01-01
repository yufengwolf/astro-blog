/**
 * astro-explore.js — 天体总览页交互（原生 JS，无依赖）
 * 首屏预渲染第一页卡片，随后按需加载 data/cards.json（全量元数据索引）与
 * data/cards-chunk-XX.json（HTML 分片），只把当前页所需分片注入 DOM，
 * 避免上万条卡片撑爆首屏或一次性下载全量 HTML。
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

  // ---- 天体总览页：分类筛选 / 排序 / 分页（搜索统一由顶栏全站搜索承担）----
  var grid = document.querySelector(".astro-grid");
  if (!grid) return;

  var ROOT = typeof window.SITE_ROOT === "string" ? window.SITE_ROOT : "";
  var VER = typeof window.SITE_ASSET_VERSION === "string" ? window.SITE_ASSET_VERSION : "";
  function assetUrl(path) {
    return ROOT + path + (VER ? "?v=" + encodeURIComponent(VER) : "");
  }
  function t(key, fallback) {
    return (window.siteT && window.siteT(key)) || fallback;
  }

  var catSel = document.getElementById('astro-cat');
  var conSel = document.getElementById('astro-con');
  var xiuSel = document.getElementById('astro-xiu');
  var xingguanSel = document.getElementById('astro-xingguan');
  var sortSel = document.getElementById('astro-sort');
  var countEl = document.getElementById('astro-count');
  var emptyEl = document.getElementById('astro-empty');
  var pagerEl = document.getElementById('astro-pager');
  var state = { cat: 'all', con: 'all', xiu: 'all', xingguan: 'all', sort: 'radius', page: 1, pageSize: 48 };
  var cards = [];       // data/cards.json 全量卡片元数据（含 chunk 号，不含 HTML）
  var htmlCache = window.ASTRO_CARD_HTML || {}; // 已加载分片的 id → HTML
  var pendingChunks = {};
  var renderSeq = 0;    // 避免异步分片返回覆盖更新的筛选/翻页结果
  var useIndex = false; // cards.json 是否加载完成并接管渲染

  // 四个筛选下拉（分类 × 星座 × 古天区 × 星官，AND 组合）：文案随语言切换重建，计数保留在 data-count。
  var picks = [];
  function initPick(sel, field, labelFn) {
    if (!sel) return;
    picks.push({
      sel: sel, field: field, labelFn: labelFn,
      defs: Array.prototype.slice.call(sel.options).map(function (op) {
        return { value: op.value, count: op.getAttribute('data-count') || '' };
      })
    });
  }
  initPick(catSel, 'cat', function (k) { return window.siteCat ? window.siteCat(k) : k; });
  initPick(conSel, 'con', function (k) { return window.siteCon ? window.siteCon(k) : k; });
  initPick(xiuSel, 'xiu', function (k) { return window.siteXiu ? window.siteXiu(k) : k; });
  initPick(xingguanSel, 'xingguan', function (k) { return window.siteAsterism ? window.siteAsterism(k) : k; });
  function fillCatOptions() {
    picks.forEach(function (p) {
      p.sel.innerHTML = '';
      p.defs.forEach(function (d) {
        var op = document.createElement('option');
        op.value = d.value;
        if (d.count) op.setAttribute('data-count', d.count);
        var label = d.value === 'all' ? t('all', '全部') : p.labelFn(d.value);
        op.textContent = d.count ? label + ' ' + d.count : label;
        p.sel.appendChild(op);
      });
      p.sel.value = state[p.field];
    });
  }
  function matchFilter(stateVal, cardVal) {
    if (stateVal === 'all') return true;
    if (stateVal === '__none__') return !cardVal;
    return stateVal === cardVal;
  }

  function numVal(v) {
    if (v === null || v === undefined || v === '') return null;
    var n = parseFloat(v);
    return isNaN(n) ? null : n;
  }
  function num(el, key) {
    return numVal(el.getAttribute('data-' + key));
  }
  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function sortedCards() {
    var shown = cards.filter(function (c) {
      return matchFilter(state.cat, c.cat)
          && matchFilter(state.con, c.con)
          && matchFilter(state.xiu, c.xiu)
          && matchFilter(state.xingguan, c.xingguan);
    });
    if (state.sort === 'name') {
      shown.sort(function (a, b) {
        return (a.name || '').localeCompare(b.name || '', 'zh');
      });
    } else {
      shown.sort(function (a, b) {
        var va = numVal(a[state.sort]);
        var vb = numVal(b[state.sort]);
        if (va === null && vb === null) return 0;
        if (va === null) return 1;   // 无数据的排最后
        if (vb === null) return -1;
        return vb - va;              // 降序：大的在前
      });
    }
    return shown;
  }

  function renderPager(totalPages) {
    if (!pagerEl) return;
    if (!useIndex || totalPages <= 1) {
      pagerEl.hidden = true;
      pagerEl.innerHTML = '';
      return;
    }
    pagerEl.hidden = false;
    var info = t('pageInfo', '第 {page} / {pages} 页')
      .replace('{page}', state.page).replace('{pages}', totalPages);
    var parts = [];
    parts.push('<button type="button" class="astro-pager-btn" data-page="' + (state.page - 1) + '"'
      + (state.page <= 1 ? ' disabled' : '') + '>' + esc(t('prev', '上一页')) + '</button>');

    // 页码窗口：当前页居中，最多 5 个连续页码 + 首尾页
    var pages = [];
    var lo = Math.max(1, state.page - 2);
    var hi = Math.min(totalPages, state.page + 2);
    if (hi - lo < 4) {
      if (lo === 1) hi = Math.min(totalPages, lo + 4);
      else lo = Math.max(1, hi - 4);
    }
    if (lo > 1) {
      pages.push(1);
      if (lo > 2) parts.push('<span class="astro-pager-gap">…</span>');
    }
    for (var p = lo; p <= hi; p++) pages.push(p);
    if (hi < totalPages) {
      if (hi < totalPages - 1) parts.push('<span class="astro-pager-gap">…</span>');
      pages.push(totalPages);
    }
    pages.forEach(function (p) {
      parts.push('<button type="button" class="astro-pager-btn' + (p === state.page ? ' is-current' : '') + '"'
        + ' data-page="' + p + '"' + (p === state.page ? ' aria-current="page"' : '')
        + ' aria-label="' + esc(t('pageInfo', '第 {page} / {pages} 页')
          .replace('{page}', p).replace('{pages}', totalPages)) + '">' + p + '</button>');
    });
    parts.push('<button type="button" class="astro-pager-btn" data-page="' + (state.page + 1) + '"'
      + (state.page >= totalPages ? ' disabled' : '') + '>' + esc(t('next', '下一页')) + '</button>');
    parts.push('<span class="astro-pager-info">' + esc(info) + '</span>');
    pagerEl.innerHTML = parts.join('');
  }

  function loadChunk(ci) {
    if (pendingChunks[ci]) return pendingChunks[ci];
    var name = ci < 10 ? '0' + ci : String(ci);
    pendingChunks[ci] = fetch(assetUrl('data/cards-chunk-' + name + '.json'))
      .then(function (r) { if (!r.ok) throw new Error('cards-chunk-' + name + ' ' + r.status); return r.json(); })
      .then(function (d) {
        if (d && d.html) {
          Object.keys(d.html).forEach(function (id) { htmlCache[id] = d.html[id]; });
        }
      });
    return pendingChunks[ci];
  }

  function setCount(shownCount, total) {
    if (!countEl) return;
    var tpl = t('objectCount', '显示 {shown} / {total} 个天体');
    countEl.textContent = tpl.replace('{shown}', shownCount).replace('{total}', total);
  }

  function paint(slice, pages, shownCount) {
    grid.innerHTML = slice.map(function (c) { return htmlCache[c.id] || ''; }).join('');
    if (emptyEl) emptyEl.hidden = shownCount > 0;
    renderPager(pages);
    setCount(shownCount, cards.length);
    if (window.applyI18nTo) window.applyI18nTo(grid);
  }

  function apply() {
    if (useIndex) {
      var shown = sortedCards();
      var pages = Math.max(1, Math.ceil(shown.length / state.pageSize));
      if (state.page > pages) state.page = pages;
      var start = (state.page - 1) * state.pageSize;
      var slice = shown.slice(start, start + state.pageSize);
      var seq = ++renderSeq;
      setCount(shown.length, cards.length);
      var missing = [];
      slice.forEach(function (c) {
        if (!htmlCache[c.id] && missing.indexOf(c.chunk) < 0) missing.push(c.chunk);
      });
      if (!missing.length) { paint(slice, pages, shown.length); return; }
      Promise.all(missing.map(loadChunk)).then(function () {
        if (seq === renderSeq) paint(slice, pages, shown.length);
      }).catch(function (err) {
        console.warn('[astro-explore] 卡片分片加载失败', err);
        if (seq === renderSeq) paint(slice, pages, shown.length);
      });
      return;
    }

    // cards.json 尚未到达：仅按首屏预渲染卡片筛选，不显示分页
    var domCards = Array.prototype.slice.call(grid.querySelectorAll('.astro-card'));
    var shownDom = domCards.filter(function (c) {
      return matchFilter(state.cat, c.getAttribute('data-category'))
          && matchFilter(state.con, c.getAttribute('data-constellation'))
          && matchFilter(state.xiu, c.getAttribute('data-xiu'));
    });
    shownDom.sort(function (a, b) {
      if (state.sort === 'name') {
        return (a.getAttribute('data-name') || '').localeCompare(b.getAttribute('data-name') || '', 'zh');
      }
      var va = num(a, state.sort), vb = num(b, state.sort);
      if (va === null && vb === null) return 0;
      if (va === null) return 1;
      if (vb === null) return -1;
      return vb - va;
    });
    var inShown = {};
    shownDom.forEach(function (c) { inShown[c.getAttribute('data-name')] = true; });
    domCards.forEach(function (c) { c.hidden = !inShown[c.getAttribute('data-name')]; });
    if (emptyEl) emptyEl.hidden = shownDom.length > 0;
    renderPager(1);
    setCount(shownDom.length, domCards.length);
  }

  function goPage(p) {
    state.page = p;
    apply();
    var top = grid.getBoundingClientRect().top + window.scrollY - 96;
    window.scrollTo({ top: Math.max(0, top), behavior: 'smooth' });
  }

  if (pagerEl) {
    pagerEl.addEventListener('click', function (e) {
      var btn = e.target.closest('button[data-page]');
      if (!btn || btn.disabled) return;
      var p = parseInt(btn.getAttribute('data-page'), 10);
      if (!isNaN(p) && p >= 1) goPage(p);
    });
  }

  // 顶栏切换语言后重建分类选项并重算计数/分页文案（i18n.js 派发 site:langchange）
  if (window.onSiteLang) window.onSiteLang(function () { fillCatOptions(); apply(); });

  picks.forEach(function (p) {
    p.sel.addEventListener('change', function () {
      state[p.field] = p.sel.value; state.page = 1; apply();
    });
  });
  if (sortSel) sortSel.addEventListener('change', function () {
    state.sort = sortSel.value; state.page = 1; apply();
  });

  fillCatOptions();
  apply();

  // 加载全量卡片索引后接管渲染（失败或无 fetch 环境则保留首屏预渲染卡片，不白屏）
  if (typeof fetch !== 'function') return;
  fetch(assetUrl('data/cards.json'))
    .then(function (r) { if (!r.ok) throw new Error('cards.json ' + r.status); return r.json(); })
    .then(function (data) {
      if (!data || !Array.isArray(data.cards) || !data.cards.length) return;
      cards = data.cards;
      if (data.pageSize) state.pageSize = data.pageSize;
      useIndex = true;
      apply();
    })
    .catch(function (err) {
      console.warn('[astro-explore] cards.json 加载失败，保留首屏卡片', err);
    });
})();
