/*!
 * object-modal.js — 天体总览卡片详情弹窗（原生 JS，无依赖）
 * 精档天体与亮星详情由 gen_pages.py 预渲染成 HTML 片段，按需从
 * data/details-manifest.json 与分片 JSON 懒加载；不再生成独立详情页。
 * 支持：?object=<id> 直达/刷新、历史前进后退、复制链接、ESC/遮罩关闭、
 * 中英切换、明暗主题、表格横滚包装、正文 3D 嵌入重新绑定。
 */
(function () {
  'use strict';

  // 仅总览页启用；对比页/数据页的搜索结果链接会正常跳转到 /?object=<id>
  if (!document.querySelector('.astro-grid')) return;

  var ROOT = typeof window.SITE_ROOT === 'string' ? window.SITE_ROOT : '';
  var VER = typeof window.SITE_ASSET_VERSION === 'string' ? window.SITE_ASSET_VERSION : '';
  function assetUrl(path) {
    return ROOT + path + (VER ? '?v=' + encodeURIComponent(VER) : '');
  }
  var root = document.documentElement;
  var baseTitle = document.title;
  var modal, body, scrollEl, titleEl, copyBtn, closeBtn, dialog;
  var currentId = null;
  var lastFocus = null;
  var copied = false;
  var copiedTimer = null;
  var manifestPromise = null;
  var chunkCache = {};
  var chunkPromises = {};

  function t(key, fallback) {
    if (typeof window.siteT === 'function') {
      var v = window.siteT(key);
      if (v && v !== key) return v;
    }
    return fallback;
  }

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function normalizeId(raw) {
    if (raw == null) return '';
    var s = String(raw);
    try { s = decodeURIComponent(s); } catch (e) { /* ignore */ }
    return s.replace(/\/+$/, '');
  }

  function urlFor(id) {
    var u = new URL(location.href);
    if (id) u.searchParams.set('object', id);
    else u.searchParams.delete('object');
    return u.pathname + u.search + u.hash;
  }

  function hideSearchPanel() {
    var panel = document.getElementById('site-search-results');
    var input = document.getElementById('site-search-input');
    if (panel) panel.hidden = true;
    if (input) {
      input.setAttribute('aria-expanded', 'false');
      input.blur();
    }
  }

  function syncChrome() {
    if (!modal) return;
    titleEl.textContent = t('modalTitle', '天体详情');
    copyBtn.textContent = copied ? t('modalCopied', '已复制') : t('modalCopyLink', '复制链接');
    copyBtn.setAttribute('aria-label', copied ? t('modalCopied', '已复制') : t('modalCopyLink', '复制链接'));
    closeBtn.setAttribute('aria-label', t('modalClose', '关闭'));
    closeBtn.setAttribute('title', t('modalClose', '关闭'));
  }

  function syncDocumentTitle() {
    if (!currentId || !body) {
      document.title = baseTitle;
      return;
    }
    var h1 = body.querySelector('.obj-hero h1');
    if (!h1) {
      document.title = baseTitle;
      return;
    }
    var clone = h1.cloneNode(true);
    var small = clone.querySelector('small');
    if (small) small.remove();
    var kind = clone.querySelector('.cat-kind');
    if (kind) kind.remove();
    var name = clone.textContent.replace(/\s+/g, ' ').trim();
    document.title = (name || baseTitle) + ' · 天体数据库';
  }

  function ensureModal() {
    if (modal) return;
    modal = document.createElement('div');
    modal.className = 'obj-modal';
    modal.id = 'object-modal';
    modal.hidden = true;
    modal.innerHTML =
      '<div class="obj-modal-backdrop" data-obj-modal-close></div>' +
      '<div class="obj-modal-dialog" role="dialog" aria-modal="true" aria-labelledby="obj-modal-title">' +
        '<div class="obj-modal-bar">' +
          '<div class="obj-modal-title" id="obj-modal-title"></div>' +
          '<div class="obj-modal-actions">' +
            '<button type="button" class="obj-modal-btn" id="obj-modal-copy"></button>' +
            '<button type="button" class="obj-modal-btn obj-modal-close" id="obj-modal-close">×</button>' +
          '</div>' +
        '</div>' +
        '<div class="obj-modal-scroll" id="obj-modal-scroll">' +
          '<div class="obj-modal-body md-typeset" id="obj-modal-body"></div>' +
        '</div>' +
      '</div>';
    document.body.appendChild(modal);
    body = modal.querySelector('#obj-modal-body');
    scrollEl = modal.querySelector('#obj-modal-scroll');
    titleEl = modal.querySelector('#obj-modal-title');
    copyBtn = modal.querySelector('#obj-modal-copy');
    closeBtn = modal.querySelector('#obj-modal-close');
    dialog = modal.querySelector('.obj-modal-dialog');

    closeBtn.addEventListener('click', function () { closeModal(false); });
    modal.querySelector('[data-obj-modal-close]').addEventListener('click', function () { closeModal(false); });
    copyBtn.addEventListener('click', copyLink);

    document.addEventListener('keydown', function (e) {
      if (!modal || modal.hidden) return;
      if (e.key === 'Escape') {
        e.preventDefault();
        closeModal(false);
        return;
      }
      if (e.key === 'Tab') {
        // 简单焦点循环：确保键盘焦点留在弹窗内
        var focusables = dialog.querySelectorAll('button, a[href], input, select, textarea, [tabindex]:not([tabindex="-1"])');
        if (!focusables.length) return;
        var first = focusables[0], last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    });
  }

  function loadManifest() {
    if (!manifestPromise) {
      manifestPromise = fetch(assetUrl('data/details-manifest.json'))
        .then(function (r) {
          if (!r.ok) throw new Error('HTTP ' + r.status);
          return r.json();
        })
        .catch(function (err) {
          manifestPromise = null;
          throw err;
        });
    }
    return manifestPromise;
  }

  function loadChunk(file) {
    if (chunkCache[file]) return Promise.resolve(chunkCache[file]);
    if (chunkPromises[file]) return chunkPromises[file];
    var p = fetch(assetUrl(file))
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(function (data) {
        var items = (data && data.items) || {};
        chunkCache[file] = items;
        return items;
      })
      .catch(function (err) {
        delete chunkPromises[file];
        throw err;
      });
    chunkPromises[file] = p;
    return p;
  }

  function loadDetail(id) {
    return loadManifest().then(function (man) {
      var file = man && man.files && man.files[id];
      if (!file) {
        var nf = new Error('not found');
        nf.code = 'notfound';
        throw nf;
      }
      return loadChunk(file).then(function (items) {
        var html = items[id];
        if (!html) {
          var nf = new Error('not found');
          nf.code = 'notfound';
          throw nf;
        }
        return html;
      });
    });
  }

  function setStatus(key, fallback, cls) {
    body.innerHTML = '<div class="obj-modal-status' + (cls ? ' ' + cls : '') + '">' +
      esc(t(key, fallback)) + '</div>';
  }

  function openModal(rawId, pushHistory) {
    var id = normalizeId(rawId);
    if (!id) return;
    ensureModal();
    var wasOpen = !modal.hidden;
    if (!wasOpen) {
      lastFocus = document.activeElement;
      modal.hidden = false;
      modal.setAttribute('aria-hidden', 'false');
      root.classList.add('obj-modal-open');
    }
    if (pushHistory) {
      try { history.pushState({ object: id }, '', urlFor(id)); } catch (e) { /* ignore */ }
    }
    currentId = id;
    copied = false;
    if (copiedTimer) { clearTimeout(copiedTimer); copiedTimer = null; }
    syncChrome();
    syncDocumentTitle();
    setStatus('modalLoading', '加载中…');
    if (scrollEl) scrollEl.scrollTop = 0;

    loadDetail(id).then(function (html) {
      if (currentId !== id) return;
      body.innerHTML = html;
      if (window.astroWrapTables) window.astroWrapTables(body);
      if (window.initSolarEmbeds) window.initSolarEmbeds();
      if (window.applyI18nTo) window.applyI18nTo(body);
      syncDocumentTitle();
      closeBtn.focus();
    }).catch(function (err) {
      if (currentId !== id) return;
      if (err && err.code === 'notfound') {
        setStatus('modalNotFound', '未找到该天体', 'obj-modal-error');
      } else {
        setStatus('modalLoadError', '详情加载失败，请重试', 'obj-modal-error');
      }
      syncDocumentTitle();
    });
  }

  function closeModal(fromPopState) {
    if (!modal || modal.hidden) return;
    modal.hidden = true;
    modal.setAttribute('aria-hidden', 'true');
    root.classList.remove('obj-modal-open');
    modal.classList.remove('is-open');
    currentId = null;
    if (body) body.innerHTML = '';
    document.title = baseTitle;
    if (lastFocus && typeof lastFocus.focus === 'function') {
      try { lastFocus.focus(); } catch (e) { /* ignore */ }
    }
    lastFocus = null;
    if (fromPopState) return;
    if (history.state && history.state.object) {
      history.back();
    } else {
      try { history.replaceState(null, '', urlFor(null)); } catch (e) { /* ignore */ }
    }
  }

  function copyLink() {
    if (!currentId) return;
    var text = location.href;
    function done() {
      copied = true;
      syncChrome();
      if (copiedTimer) clearTimeout(copiedTimer);
      copiedTimer = setTimeout(function () {
        copied = false;
        copiedTimer = null;
        syncChrome();
      }, 1600);
    }
    function fallback() {
      try {
        var ta = document.createElement('textarea');
        ta.value = text;
        ta.setAttribute('readonly', '');
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        var ok = document.execCommand('copy');
        document.body.removeChild(ta);
        if (ok) done();
      } catch (e) { /* ignore */ }
    }
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(done).catch(fallback);
    } else {
      fallback();
    }
  }

  function bindLinkInterception() {
    document.addEventListener('click', function (e) {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      var a = e.target && e.target.closest ? e.target.closest('a[href]') : null;
      if (!a) return;
      var href = a.getAttribute('href') || '';
      var url;
      try { url = new URL(href, location.href); } catch (err) { return; }
      if (url.origin !== location.origin) return;
      if (url.pathname !== location.pathname) return;
      var id = url.searchParams.get('object');
      if (!id) return;
      e.preventDefault();
      hideSearchPanel();
      openModal(id, true);
    });
  }

  function init() {
    ensureModal();
    syncChrome();
    bindLinkInterception();
    if (window.onSiteLang) {
      window.onSiteLang(function () {
        syncChrome();
        syncDocumentTitle();
      });
    }
    window.addEventListener('popstate', function () {
      var id = '';
      try { id = new URL(location.href).searchParams.get('object') || ''; } catch (e) { /* ignore */ }
      if (id) openModal(id, false);
      else closeModal(true);
    });
    var initial = '';
    try { initial = new URL(location.href).searchParams.get('object') || ''; } catch (e) { /* ignore */ }
    if (initial) openModal(initial, false);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
