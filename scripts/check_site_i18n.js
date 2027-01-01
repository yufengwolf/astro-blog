// 全站中英双语 jsdom 回归校验（常驻维护工具）
// 用法：仓库根目录执行 `node scripts/check_site_i18n.js`（需先运行 python scripts/gen_pages.py 生成 site/）
// 直接加载 site/ 构建产物并手动 eval i18n 运行时，覆盖：
//   顶栏按钮位置 / 语言持久化 / 中文↔英文可逆 / 导航 / 卡片名主次互换 /
//   分类徽章 / 英文简介 / 分类下拉 / 计数文案 / 详情页表头 / 对比页表格。
const fs = require('fs');
const path = require('path');
const { JSDOM } = require('jsdom');

const I18N_DATA = fs.readFileSync('site/js/i18n-data.js', 'utf8');
const I18N = fs.readFileSync('site/js/i18n.js', 'utf8');
const EXPLORE = fs.readFileSync('site/js/astro-explore.js', 'utf8');
const COMPARE = fs.readFileSync('site/js/compare.js', 'utf8');
const CARDS = JSON.parse(fs.readFileSync('site/data/cards.json', 'utf8'));
const SIZECOMPARE = fs.existsSync('site/data/sizecompare.json')
  ? JSON.parse(fs.readFileSync('site/data/sizecompare.json', 'utf8')) : null;
const CARD_HTML = {};
const CHUNK_FILES = {};
for (const f of fs.readdirSync('site/data')) {
  if (/^cards-chunk-\d+\.json$/.test(f)) {
    const d = JSON.parse(fs.readFileSync('site/data/' + f, 'utf8'));
    CHUNK_FILES[f] = d;
    Object.assign(CARD_HTML, d.html);
  }
}

const fail = [];
const ok = (cond, label, extra = '') => {
  console.log(`${cond ? 'PASS' : 'FAIL'}  ${label}${extra ? '  ' + extra : ''}`);
  if (!cond) fail.push(label);
};
const CJK = /[\u4e00-\u9fff]/;
// 总览天体数 = 精档 + 有名字亮星 − 去重。从唯一事实源动态读取，避免假 FAIL。
const ASTRO_COUNT = JSON.parse(
  fs.readFileSync('docs/data/astro.json', 'utf8')).objects.length;
const HYG_COUNT = JSON.parse(
  fs.readFileSync('docs/data/catalog-hyg.json', 'utf8')).stars.length;
const OBJ_COUNT = ASTRO_COUNT + HYG_COUNT - 27; // 27 颗 HYG 亮星与精档重复（gen_pages dedup）

function boot(htmlFile, extraScripts = []) {
  const html = fs.readFileSync(htmlFile, 'utf8');
  const dom = new JSDOM(html, { runScripts: 'outside-only', url: 'https://example.test/' });
  const { window } = dom;
  const errors = [];
  window.addEventListener('error', e => errors.push(String(e.error || e.message)));
  try {
    // jsdom 无 fetch：注入同步 then 的 cards.json 桩 + 预载 HTML 分片，
    // 使分页索引与真浏览器一致且断言可同步执行
    const syncThen = (v) => ({
      then: (fn) => { const r = fn(v); return r && typeof r.then === 'function' ? r : syncThen(r); },
      catch: () => {}
    });
    window.ASTRO_CARD_HTML = CARD_HTML;
    window.fetch = (url) => {
      const f = String(url).split('?')[0].split('/').pop();
      const payload = f === 'sizecompare.json' ? SIZECOMPARE : (CHUNK_FILES[f] || CARDS);
      return syncThen({ ok: true, json: () => syncThen(payload) });
    };
    window.eval(I18N_DATA);
    window.eval(I18N);
    window.eval(EXPLORE);
    extraScripts.forEach(s => window.eval(s));
    window.document.dispatchEvent(new window.Event('DOMContentLoaded'));
  } catch (e) {
    errors.push('EVAL: ' + e.stack);
  }
  return { window, doc: window.document, errors, $: s => window.document.querySelector(s), $$: s => [...window.document.querySelectorAll(s)] };
}

// ---------------------------------------------------------------- 首页
console.log('--- 首页 index.html ---');
const A = boot('site/index.html');
ok(A.errors.length === 0, '首页无 JS 运行时错误', A.errors.join(' | ').slice(0, 240));
ok(A.window.SITE_LANG === 'zh', '默认语言为中文');
ok(A.doc.documentElement.getAttribute('data-lang') === 'zh', 'html[data-lang=zh]');

const langBtn = A.$('#site-lang-btn');
const themeBtn = A.$('#theme-toggle');
ok(!!langBtn, '顶栏语言按钮已渲染');
ok(!!langBtn && !!themeBtn && langBtn.nextElementSibling === themeBtn,
   '语言按钮紧邻明暗模式切换（在其前一位）');
ok(!A.$('.astro-hero'), '首页中间 hero 卡片已移除（顶栏左上角已显示站名）');
ok(!!A.$('#site-search-input'), '保留顶栏全站搜索');
ok(!A.$('#astro-search'), '首页不再保留中间搜索框');
ok(!!A.$('#astro-cat') && !A.$('.astro-chips .chip'), '分类筛选改为下拉选择而非平铺 chips');
// 首页改为分页后，卡片按当前页动态渲染：读取当前页首卡并对照 i18n-data 真值
function cardNodes() {
  const link = A.$('.astro-card-link');
  return {
    id: link.getAttribute('href').replace('?object=', ''),
    title: link.querySelector('.astro-card-title'),
    tag: link.querySelector('.astro-card-tagline'),
    badge: link.querySelector('.astro-badge')
  };
}
let c0 = cardNodes();
const pair = A.window.SITE_I18N_DATA.names[c0.id];
const zhName = pair[0], enName = pair[1];
const zhBadge = c0.badge.textContent.trim();
const enBadge = c0.badge.getAttribute('data-en');
ok(c0.title.textContent.trim() === zhName, '中文卡片只显示中文名');
ok(!c0.title.querySelector('.en'), '中文卡片无英文副名');
ok(!!zhBadge, '中文分类徽章');
ok(CJK.test(c0.tag.textContent), '中文简介为中文');
ok(A.$('#astro-cat option').textContent.trim() === `全部 ${OBJ_COUNT}`, '中文分类下拉首项');
const planetCount = A.$('#astro-cat option[value="planet"]').getAttribute('data-count');
const catSel = A.$('#astro-cat');
catSel.value = 'planet';
catSel.dispatchEvent(new A.window.Event('change'));
ok(A.$('#astro-count').textContent.trim() === `显示 ${planetCount} / ${OBJ_COUNT} 个天体`, '按分类筛选生效',
   A.$('#astro-count').textContent);
ok(A.$$('.astro-card').filter(c => !c.hidden).length === Number(planetCount), '筛选后仅显示对应分类卡片');
catSel.value = 'all';
catSel.dispatchEvent(new A.window.Event('change'));
c0 = cardNodes(); // 重渲染后重新取节点

// 星座 / 31 古天区 / 星官筛选（与分类同一级，AND 组合，均有「无归属」）
const SG = JSON.parse(fs.readFileSync('site/data/sky-groups.json', 'utf8'));
const conSel = A.$('#astro-con'), xiuSel = A.$('#astro-xiu'), astSel = A.$('#astro-xingguan');
ok(SG.constellations.length === 88 && SG.regions.length === 31 && SG.asterisms.length === 315
   && SG.near_south_pole.asterisms.length === 23,
   '分组表 88 星座 / 31 古天区 / 315 星官 / 近南极 23');
ok(conSel && conSel.options.length === 90 && A.$('#astro-con option[value="__none__"]'),
   '星座下拉 88 座 + 全部 + 无归属');
ok(xiuSel && xiuSel.options.length === 33 && A.$('#astro-xiu option[value="__none__"]'),
   '古天区下拉 31 区 + 全部 + 无归属');
ok(['紫微垣', '太微垣', '天市垣'].every(k => Number(A.$(`#astro-xiu option[value="${k}"]`)?.getAttribute('data-count')) > 0),
   '三垣均有成员星');
const astOptCount = SG.asterisms.filter(a => CARDS.cards.some(c => c.xingguan === a.id)).length;
ok(astSel && astSel.options.length === astOptCount + 2 && A.$('#astro-xingguan option[value="__none__"]'),
   '星官下拉（有成员星官 + 全部 + 无归属）', `${astSel?.options.length} / ${astOptCount + 2}`);
const scoCount = A.$('#astro-con option[value="Sco"]').getAttribute('data-count');
conSel.value = 'Sco';
conSel.dispatchEvent(new A.window.Event('change'));
ok(A.$('#astro-count').textContent.trim() === `显示 ${scoCount} / ${OBJ_COUNT} 个天体`,
   '按星座筛选生效', A.$('#astro-count').textContent);
ok(A.$$('.astro-card').every(c => c.getAttribute('data-constellation') === 'Sco'),
   '星座筛选结果全部属于天蝎座');
conSel.value = 'all';
conSel.dispatchEvent(new A.window.Event('change'));
const shenCount = A.$('#astro-xiu option[value="参"]').getAttribute('data-count');
xiuSel.value = '参';
xiuSel.dispatchEvent(new A.window.Event('change'));
ok(A.$('#astro-count').textContent.trim() === `显示 ${shenCount} / ${OBJ_COUNT} 个天体`,
   '按星宿筛选生效（参宿）', A.$('#astro-count').textContent);
ok(A.$$('.astro-card').every(c => c.getAttribute('data-xiu') === '参'),
   '星宿筛选结果全部属于参宿');
const bothCount = CARDS.cards.filter(c => c.con === 'Sco' && c.xiu === '参').length;
conSel.value = 'Sco';
conSel.dispatchEvent(new A.window.Event('change'));
ok(A.$('#astro-count').textContent.trim() === `显示 ${bothCount} / ${OBJ_COUNT} 个天体`,
   '星座 × 星宿组合筛选生效', A.$('#astro-count').textContent);
xiuSel.value = 'all';
xiuSel.dispatchEvent(new A.window.Event('change'));
const noneCon = A.$('#astro-con option[value="__none__"]').getAttribute('data-count');
conSel.value = '__none__';
xiuSel.value = 'all';
conSel.dispatchEvent(new A.window.Event('change'));
ok(A.$('#astro-count').textContent.trim() === `显示 ${noneCon} / ${OBJ_COUNT} 个天体`,
   '星座「无归属」生效', A.$('#astro-count').textContent);
conSel.value = 'all';
xiuSel.value = 'all';
conSel.dispatchEvent(new A.window.Event('change'));
// 星官筛选（A+B 双层）：北河（井宿）、柱 (角宿) / 柱 (毕宿) 同名消歧、三垣区
const beiheOpt = [...astSel.options].find(o => o.textContent.includes('北河 '));
ok(!!beiheOpt, '星官下拉含「北河」');
if (beiheOpt) {
  astSel.value = beiheOpt.value;
  astSel.dispatchEvent(new A.window.Event('change'));
  const beiheCount = beiheOpt.getAttribute('data-count');
  ok(A.$('#astro-count').textContent.trim() === `显示 ${beiheCount} / ${OBJ_COUNT} 个天体`,
     '按星官「北河」筛选生效', A.$('#astro-count').textContent);
  ok(A.$$('.astro-card').every(c => c.getAttribute('data-xingguan') === beiheOpt.value),
     '星官筛选结果 data-xingguan 一致');
  ok(A.$$('.astro-card').some(c => c.getAttribute('data-id') === 'castor')
     && A.$$('.astro-card').some(c => c.getAttribute('data-id') === 'pollux'),
     '北河二 / 北河三（精档 castor / pollux）命中星官「北河」');
  astSel.value = 'all';
  astSel.dispatchEvent(new A.window.Event('change'));
}
const zhuOpts = [...astSel.options].filter(o => /· 柱 \(/.test(o.textContent));
ok(zhuOpts.length === 2, '同名「柱」星官双条目带天区限定', zhuOpts.map(o => o.textContent).join(' | '));
const ziweiCount = A.$('#astro-xiu option[value="紫微垣"]').getAttribute('data-count');
xiuSel.value = '紫微垣';
xiuSel.dispatchEvent(new A.window.Event('change'));
ok(A.$('#astro-count').textContent.trim() === `显示 ${ziweiCount} / ${OBJ_COUNT} 个天体`,
   '按古天区「紫微垣」筛选生效', A.$('#astro-count').textContent);
xiuSel.value = 'all';
xiuSel.dispatchEvent(new A.window.Event('change'));
c0 = cardNodes();

// 切到英文
langBtn.dispatchEvent(new A.window.Event('click'));
ok(A.window.SITE_LANG === 'en', '点击按钮切换为英文');
ok(A.doc.documentElement.getAttribute('data-lang') === 'en', 'html[data-lang=en]');
ok(A.doc.documentElement.getAttribute('lang') === 'en', 'html[lang=en]');
ok(A.window.localStorage.getItem('astro-site-lang') === 'en', '语言写入 localStorage');
ok(A.$('.site-brand-name').textContent.trim() === 'Celestial Database', '顶栏站点名转英文');
ok(A.doc.body.textContent.includes('Object Explorer'), '侧栏导航转英文');
ok(c0.title.textContent.trim() === enName, '英文模式卡片只显示英文名');
ok(!CJK.test(c0.title.textContent), '英文模式卡片名不含中文');
ok(c0.badge.textContent === enBadge, '英文分类徽章');
ok(!CJK.test(c0.tag.textContent), '英文简介不含中文', c0.tag.textContent.slice(0, 60));
ok(A.$('#astro-cat option').textContent.trim() === `All ${OBJ_COUNT}`, '英文分类下拉首项');
ok(A.$('#astro-con option[value="all"]').textContent.trim() === `All ${OBJ_COUNT}`
   && A.$('#astro-con option[value="Sco"]').textContent.includes('Scorpius')
   && A.$('#astro-con option[value="__none__"]').textContent.includes('Unassigned'),
   '英文星座下拉（含无归属）', A.$('#astro-con option[value="Sco"]').textContent);
ok(A.$('#astro-xiu option[value="参"]').textContent.includes('Three Stars')
   && A.$('#astro-xiu option[value="__none__"]').textContent.includes('Unassigned'),
   '英文古天区下拉（含无归属）', A.$('#astro-xiu option[value="参"]').textContent);
const beiheAst = SG.asterisms.find(a => a.display === '北河');
ok(beiheAst && !CJK.test(A.$('#astro-xingguan option[value="' + beiheAst.id + '"]').textContent)
   && A.$('#astro-xingguan option[value="__none__"]').textContent.includes('Unassigned'),
   '英文星官下拉（含无归属）', beiheAst && A.$('#astro-xingguan option[value="' + beiheAst.id + '"]').textContent);
ok(A.$('#site-search-input').getAttribute('placeholder') === 'Search objects, categories or descriptions…',
   '顶栏搜索框占位符转英文');
ok(/Showing \d+ of \d+ objects/.test(A.$('#astro-count').textContent), '计数文案转英文',
   A.$('#astro-count').textContent);
ok(/HYG v3\.7/.test(A.$('.md-copyright').textContent), '页脚统一来源声明');
const CAST_FRAG = JSON.parse(fs.readFileSync('site/data/details-objects.json', 'utf8')).items.castor;
ok(CAST_FRAG.includes('data-en="Chinese Region">古天区</th><td data-en="Well">井宿')
   && CAST_FRAG.includes('data-en="Chinese Asterism">星官</th><td data-en="North River">北河'),
   '详情弹窗显示古天区 + 星官（中英双语）');
const INTROS = JSON.parse(fs.readFileSync('docs/data/sky-intros.json', 'utf8'));
ok(CAST_FRAG.includes('class="obj-intro-block"')
   && CAST_FRAG.includes(INTROS.asterisms[beiheAst.id].zh),
   '精档弹窗含中国星官背景简介');
const CAT_MF = JSON.parse(fs.readFileSync('site/data/details-manifest.json', 'utf8')).files;
const SANSHI_FRAG = JSON.parse(fs.readFileSync('site/' + CAT_MF['hip_44390'], 'utf8')).items.hip_44390;
ok(SANSHI_FRAG.includes('class="obj-intro-block"') && SANSHI_FRAG.includes('三师一属紫微垣'),
   '目录星弹窗含星官归属句 + 背景简介');
const I = boot('site/index.html');
const ih = I.doc.createElement('div');
ih.className = 'md-typeset';
ih.innerHTML = CAST_FRAG;
I.doc.body.appendChild(ih);
I.window.setSiteLang('en');
const introPs = [...ih.querySelectorAll('.obj-intro-block p')];
ok(introPs.length >= 2 && introPs.every(p => !CJK.test(p.textContent)),
   '英文模式背景简介无中文残留', introPs.map(p => p.textContent.slice(0, 40)).join(' | '));

// 切回中文：可逆性
langBtn.dispatchEvent(new A.window.Event('click'));
ok(A.window.SITE_LANG === 'zh', '再次点击切回中文');
ok(A.$('#astro-cat option').textContent.trim() === `全部 ${OBJ_COUNT}`, '分类下拉恢复中文');
c0 = cardNodes();
ok(c0.title.textContent.trim() === zhName, '卡片名恢复中文');
ok(!c0.title.querySelector('.en'), '卡片名恢复后无副名');
ok(c0.badge.textContent === zhBadge, '徽章恢复中文');
ok(CJK.test(c0.tag.textContent), '简介恢复中文');
ok(/显示 \d+ \/ \d+ 个天体/.test(A.$('#astro-count').textContent), '计数恢复中文');

// 重新加载时读取持久化偏好
const B = boot('site/index.html');
B.window.localStorage.setItem('astro-site-lang', 'en');
B.window.setSiteLang('en');
ok(B.window.SITE_LANG === 'en' && B.$('#astro-cat option').textContent.trim() === `All ${OBJ_COUNT}`,
   'setSiteLang 可程序化切换');

// ---------------------------------------------------------------- 详情弹窗片段
console.log('--- 详情弹窗片段 objects/sun ---');
try {
  const details = JSON.parse(fs.readFileSync('site/data/details-objects.json', 'utf8')).items;
  const manifest = JSON.parse(fs.readFileSync('site/data/details-manifest.json', 'utf8'));
  ok(!!details.sun, '太阳详情片段存在');
  ok(manifest.files && manifest.files.sun === 'data/details-objects.json',
     '详情清单指向精档分片');
  ok(!fs.existsSync('site/objects/sun/index.html'), '不再生成独立详情页');
  const searchIdx = JSON.parse(fs.readFileSync('site/search-index.json', 'utf8'));
  ok(searchIdx.items.some(it => it[0] === '?object=sun'), '搜索索引指向弹窗链接');
  const E = boot('site/index.html');
  ok(E.errors.length === 0, '弹窗宿主页无 JS 运行时错误', E.errors.join(' | ').slice(0, 240));
  const host = E.doc.createElement('div');
  host.className = 'md-typeset';
  host.innerHTML = details.sun;
  E.doc.body.appendChild(host);
  E.window.applyI18nTo(host);
  ok(host.querySelector('.obj-hero h1').firstChild.textContent.trim() === '太阳', '详情弹窗中文主名');
  E.window.setSiteLang('en');
  ok(host.querySelector('.obj-hero h1').firstChild.textContent.trim() === 'Sun', '详情弹窗英文主名');
  ok(host.querySelector('.obj-hero h1 small').textContent.trim() === '太阳',
     '详情弹窗小字换为中文名');
  const heads = [...host.querySelectorAll('.obj-data-block h2')].map(h => h.textContent.trim());
  ok(heads.includes('Physical Properties'), '详情弹窗段落标题转英文', heads.join(' / '));
  const ths = [...host.querySelectorAll('.obj-data-block th')].map(h => h.textContent.trim());
  ok(ths.includes('Mass') && ths.includes('Parameter'), '详情弹窗表头转英文', ths.slice(0, 6).join(' / '));
  ok(!CJK.test(host.querySelector('.obj-tagline').textContent), '详情弹窗简介转英文');
  // 影像署名由 data-en-html 整块替换：必须保留 <a> 来源链接，且中英可逆
  const credit = host.querySelector('.astro-img-credit');
  ok(!!credit && !!credit.querySelector('a'), '英文模式影像署名保留来源链接');
  ok(!!credit && !CJK.test(credit.textContent), '英文模式影像署名不含中文',
     credit && credit.textContent.slice(0, 80));
  E.window.setSiteLang('zh');
  ok(host.querySelector('.obj-hero h1').firstChild.textContent.trim() === '太阳', '详情弹窗可逆恢复');
  ok(!!credit && !!credit.querySelector('a') && CJK.test(credit.textContent),
     '切回中文影像署名与来源链接恢复');
} catch (err) {
  ok(false, '详情弹窗片段测试执行', String(err));
}

// ---------------------------------------------------------------- 对比页
console.log('--- 对比页 compare ---');
const cmp = 'site/compare/index.html';
if (fs.existsSync(cmp)) {
  const D = boot(cmp, [COMPARE]);
  ok(D.errors.length === 0, '对比页无 JS 运行时错误', D.errors.join(' | ').slice(0, 240));
  ok(D.$('#sizecmp-a option') && CJK.test(D.$('#sizecmp-a option').textContent), '对比页下拉为中文名');
  D.window.setSiteLang('en');
  ok(D.$('h1') && /Size Comparison/.test(D.$('h1').textContent), '对比页标题转英文');
  const opt = D.$('#sizecmp-a option');
  ok(opt && !CJK.test(opt.textContent), '对比页下拉转英文名', opt && opt.textContent);
  const catOpt = D.$('#sizecmp-cat-a option');
  ok(catOpt && catOpt.textContent === 'All types', '分类下拉转英文', catOpt && catOpt.textContent);
  const cmpTh = [...D.$$('.sizecmp-table th')].map(h => h.textContent.trim());
  ok(cmpTh.includes('Parameter'), '对比表表头转英文', cmpTh.slice(0, 5).join(' / '));
  ok(/Drawn at true diameter ratio/.test(D.$('#sizecmp-viz-note').textContent),
     '对比说明转英文', D.$('#sizecmp-viz-note').textContent.slice(0, 70));
  D.window.setSiteLang('zh');
  ok(CJK.test(D.$('#sizecmp-a option').textContent), '对比页可逆恢复');
} else {
  ok(false, '对比页构建产物存在');
}

// ---------------------------------------------------------------- 恒星 AI 素材池
console.log('--- AI 素材池 ---');
const aiDisks = fs.readdirSync('site/assets/catalog/ai').filter(f => f.endsWith('.webp'));
const starBgs = fs.readdirSync('site/assets/backgrounds').filter(f => /^sky-star(-[b-p])?\.webp$/.test(f));
ok(aiDisks.length === 27, '27 张豆包 AI 星体圆盘', aiDisks.length);
ok(starBgs.length === 16, '16 张豆包 AI 星空背景', starBgs.length);
const chunkHtml = fs.readdirSync('site/data').filter(f => /^cards-chunk-\d+\.json$/.test(f))
  .map(f => fs.readFileSync('site/data/' + f, 'utf8')).join('');
ok(!/assets\/catalog\/(blue|white|yellow_white|yellow|orange|red_giant|red_dwarf|white_dwarf|neutron)\.webp/.test(chunkHtml),
   '全站卡片星体图已切换为 AI 圆盘池');

console.log(fail.length ? `\nFAILED: ${fail.length}\n - ${fail.join('\n - ')}` : '\nALL PASS');
process.exit(fail.length ? 1 : 0);
