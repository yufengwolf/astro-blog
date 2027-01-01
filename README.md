# 天体数据库

纯静态前端（零框架依赖、直接生成 HTML）的**天体数据库**：**287 个精档天体、12 类**（恒星 73 / 聚星系统 8 / 卫星 82 / 行星 32 / 星系 27 / 星云 16 / 黑洞 10 / 星团 11 / 矮行星 9 / 大尺度结构 13 / 小行星 5 / 彗星 1）的结构化数据（质量 / 半径 / 密度 / 温度 / 轨道 / 卫星 / 光谱型等），**外加 8,870 颗 HYG v3.7 肉眼亮星**：全表统一带推算参数与公式依据（带「估算」徽章，参与大小对比）。覆盖太阳系天体到恒星、星云、星系、黑洞；首页支持搜索、分类筛选、按任意数值排序与分页浏览（每页 48 张）；顶栏提供全站轻量搜索（按名称 / 分类 / 简介检索）；**点击卡片或搜索结果显示数据型大弹窗**（完整参数表、3D 嵌入、来源与「延伸阅读」），支持 `/?object=<id>` 直达/分享，不再生成 9,130 个独立详情页；另有独立 `/compare/` 对比页做多天体尺寸/参数对比。全站接入 yufeng 共享侧栏（`rail.css` / `rail.js`，`data-current="astro-blog"`），视觉与 qr-art / img-cropper / flow-analyzer 保持一致。

> **维护者看这里**：[维护指南.md](维护指南.md) —— 自助维护全流程（AI 录入 / 图片编排 / NASA 真图 / 数据校验 / 收尾构建），含端到端流程图与命令速查，每条都是可直接复制的命令。**任何代码改动都必须同步更新该指南与本文档**（见文末「文档维护约定」）。

---

## 一、它是什么

- **数据站为主、内容附属**：以 `docs/data/astro.json` 为唯一事实源，所有页面/CSV/贴图从它生成。
- **统一总览（v2.2）**：首页一张网格同时展示 287 精档 + 8,870 HYG 肉眼亮星（去重后 **9,130 卡片**），按**天文分类**（恒星按一维演化阶段分 9 类：主序星/亚巨星/巨星/超巨星/白矮星/中子星/沃尔夫-拉叶星/高光度蓝变星/变星 + 行星/卫星/星系等大类；颜色只在详情作副标）筛选，**默认按直径降序**（等价于从大尺度结构到小天体由大到小），无直径数据的目录星排末尾，工具栏用与对比页一致的下拉选择器切换分类与排序，名称搜索统一使用顶栏全站搜索，点击卡片打开详情弹窗。首页只预渲染首屏 48 张卡片，其余由 `data/cards.json`（元数据索引）+ `data/cards-chunk-XX.json`（HTML 分片，每片 300 张）前端按需注入，筛选/排序/分页均在内存完成（v2.10）。8,870 颗 HYG 星的物理量统一按同一套公式推算，带「估算」徽章与公式依据并参与对比（v2.11）；v2.12 起恒星分类收成一维演化阶段；v2.13 数据集页新增中国传统星表（二十八宿 / 石氏星经 / 星官 / 古天文参考星表）下载；v2.14 总览新增与分类同级的「星座（IAU 88）」「星宿（二十八宿）」两个筛选下拉，均默认全部并带「无归属」，可任意组合筛选；v2.15 中式口径升级为 A+B 双层——「古天区（三垣 + 二十八宿 = 31 区）」+「星官（318 座）」，另一个同级下拉「星官」可直接筛出北河、南河、南门、柱等附属星官成员，详情弹窗同时显示古天区与星官；v2.16 中文星名表由 1,190 亮星子集升级为上游全量 3,060 条（d3-celestial 3,056 + Stellarium 星名全表 3,230 按 HIP 合并），补齐增星与暗亮星成员，星官成员卡 1,571 → 2,776、古天区成员 1,442 → 2,633；v2.17 详情弹窗新增「星官与天区简介 / 星座简介」中英双语背景段（315 星官 + 31 古天区 + 88 星座共 434 段，本地豆包 API 生成后静态固化 `docs/data/sky-intros.json`，运行时不调 API）；v2.18 恒星卡图统一为豆包 AI 素材：27 张按光谱型 × 亮度档的 AI 星体圆盘（透明正圆）+ 16 张 AI 深空星空背景按亮度档 × id 稳定哈希排列组合（27 × 16 = 432 种），另保留 1,429 张亮星/黑洞专属 AI 整卡图，按分类叠加柔和辉光与细十字星芒，消除程序化画图的单调感。
- **可追溯**：每个对象带 `data_source` / `data_verified` / `image_source` / `image_locked`，可一条命令筛出"AI 吐的数据""未校验的数据""程序化占位图""真实照片"。
- **AI 编排录入**：只给一个名字，`add_object.py` 让豆包自动定位类型、抽数据、写库，并**自动出图 + 自动生成页面/构建**。
- **主界面整卡星空背景**：总览页所有类圆规则球体（恒星含 1,539 亮星、行星、卫星、矮行星、黑洞、聚星系统）铺满整卡背景（含标题/简介/参数），按类型分 6 组专属深空底图（同组内按 id 稳定施加 3 种细微色调差）；星云/星系/星团/大尺度结构/小行星/彗星与详情弹窗、对比页保持原样。球体仍用原透明贴图，无光晕；背景默认常显。详见[维护指南](维护指南.md)。
- **数据型详情弹窗（v2.6）**：9,130 张卡片与搜索结果不再跳转独立详情页，而是在当前页打开宽弹窗（移动端全屏）；内容由 `gen_pages.py` 继续复用同一套详情生成逻辑，输出 `site/data/details-manifest.json` 与按需分片（`details-objects.json`、`details-catalog-*.json`、`details-catalog-raw-*.json`）。支持 `/?object=<id>` 独立 URL、复制链接、浏览器前进后退、ESC/遮罩关闭、中英切换与明暗主题；旧 `/objects/<id>/`、`/catalog/<id>/` 由 `docs/_redirects` / 本地预览服务 302 到首页并自动打开对应弹窗。hero 只留 2 项单行速览，物理/轨道/其他特征三表在桌面双列、移动单列；空值行直接不渲染。详见[维护指南](维护指南.md)。
- **展示单位统一（v1.8）**：全站口径从"半径"改为"直径 = 2 × 半径"，主单位按量级自动切换 km / 光年，辅单位给地球/太阳直径倍数或 M⊕ / M☉；温度统一 K、有表面温度的固态天体括注 ℃；黑洞称"事件视界直径"。单位字符串由 `gen_pages.py` 唯一实现，对比页（`compare.js`）改读预生成 `*_text` 字段，消除两套口径。详见[维护指南](维护指南.md)。
- **详情弹窗 3D 可视化（v1.9 重构）**：每个天体详情弹窗在 hero 正下方、参数表之前**条件渲染**「3D 交互可视化」块——有 `viz-manifest.json` 覆盖才渲染、无则优雅降级（不占位置）。本仓库只做「消费者」：提供 iframe 窗口 + `go.html?body=<id>&embed=1` 地址，把天体 id 透传给外部仓库 `astro-solar-3d`（真实三维太阳系，210 天体支持 `?body=<id>` 直达外链），**绝不硬编码场景**；契约（哪些天体有 3D）来自外部仓库的 `links.json` 快照（`--sync` 刷新）。当前 142/287 有覆盖（49%）。size-of-space 待部署 CF Pages 后再接入。详见[维护指南](维护指南.md)。

---

## 二、目录结构

```text
.
├─ dev.py                # 本地一键预览：生成纯静态站点 + 启动服务，端口占用自动 +1
├─ 维护指南.md           # 自助维护全流程（命令速查 + 踩坑 + 流程图）
├─ viz-manifest.json     # 3D 覆盖契约（gen_viz_manifest.py 生成；消费外部 links.json 快照；go.html?body=<id> 透传；详情弹窗条件嵌入）
├─ requirements.txt      # 锁定 Markdown==3.11.4（仅用于把生成页正文转 HTML）
├─ articles/             # 科普内容源（合成进详情弹窗，不在 docs/ 内）
├─ scripts/
│  ├─ add_object.py      # 【AI 编排层】只给名字 → 自动分类/抽数据/写库 + 自动出图
│  ├─ query_doubao.py    # 【数据补全】直连本地豆包端点查天体物理参数（取最佳近似真值，不直接写库，供人工/脚本校验后落地）
│  ├─ sync_images.py     # 【图片编排】按类别路由 + 豆包AI优先/程序化兜底
│  ├─ query.py           # 来源/校验筛选器（人工校验用: --unverified/--data-source/--image-source/--missing）
│  ├─ migrate_provenance.py # 一次性回填 provenance 字段（已跑过, 日常不用）
│  ├─ migrate_schema.py  # schema 收敛：删 srcs + 口径变体收进 physical.variants（幂等，已跑过）
│  ├─ fetch_astro_data.py# 太阳系权威核查: status/--propose/--apply
│  ├─ nasa_image.py      # NASA 真实影像: <id> <url> 手动安装 / --search / --auto-batch
│  ├─ lint_data.py       # 数据 lint: 结构+派生量校验（不过则阻断）
│  ├─ gen_sky_intros.py  # 【弹窗背景简介】本地豆包 API 批量生成 315 星官 + 31 古天区 + 88 IAU 星座中英双语简介 → docs/data/sky-intros.json（静态固化，增量可续跑，--force/--limit）
│  ├─ gen_ai_star_pool.py # 【恒星 AI 素材池】本地豆包 API 按 9 光谱型 × 3 亮度档生成 27 张 AI 星体圆盘 + 13 张 AI 星空背景（与既有 3 张合成 16 张），幂等可续跑
│  ├─ gen_pages.py       # 纯静态站点生成器 v2.18（输出 4 个页面 + cards.json 索引与 cards-chunk-XX.json 分片 + 按需详情分片 JSON / data/sizecompare.json / i18n-data.js / search-index.json / sitemap.xml；--check 校验同步；物理参数分核心直显/进阶折叠；直径口径统一唯一实现；弹窗详情 3D 块按 viz-manifest 条件嵌入）
│  ├─ import_hyg.py      # 【目录级数据】HYG v3.7 → docs/data/catalog-hyg.json（mag≤6.5 + 唯一 HIP；--check 校验同步）
│  ├─ estimate_stellar.py # 【物理量推算】catalog-hyg.json → catalog-hyg-estimated.json（8870 全表）+ catalog-bright.json（1539 命名子集）；--check 校验同步
│  ├─ import_chinese_catalogs.py # 【中国传统星表】astro-catalog-db v4 → docs/data/xiu28.json / shi_star_catalog.json / stellarium_chinese_asterisms.json / nadc_caafrc.json；--check 校验同步
│  ├─ import_chinese_star_names.py # 【中文星名全量】astro-catalog-db v5（d3-celestial 3056 + Stellarium fab 3230）→ docs/data/asterism_zh.json（3060 条，含星官/天区/括注消歧与别名）；--check 校验同步
│  ├─ build_sky_groups.py # 【总览分组】→ docs/data/sky-groups.json（88 星座 + 31 古天区 + 315 星官，--check 校验同步）
│  ├─ chinese_sky_regions.py # 31 古天区 + 近南极 23 星官权威归属清单（维基《中西星名對照表》/《步天歌》口径，繁简内置）
│  ├─ import_moons.py    # 【卫星扩充】NASA NSSDC 卫星事实表 → astro.json（默认平均半径≥10km，跳过临时编号；--dry-run/--min-radius）
│  ├─ gen_catalog_images.py # 【目录级图片】9 张光谱型模板 → docs/assets/catalog/*.webp（需 .venv 的 numpy/Pillow）
│  ├─ gen_viz_manifest.py # 生成 viz-manifest.json（消费 scripts/solar3d_links.json 快照；go.html?body=<id>&embed=1 透传；--sync 刷新快照；size-of-space 待接入）
│  ├─ check_site_i18n.js # 【全站双语】jsdom 61 项回归（顶栏开关 / 语言持久化 / 可逆恢复 / 署名链接保留 / 弹窗详情片段 / 对比页）
│  ├─ check_i18n_coverage.js # 【全站双语】jsdom 3 页 + 太阳详情弹窗片段英文覆盖率 + 译表漂移检测（当前 100% / 漂移 0）
│  ├─ translate_fields.py # 【全站双语】把 astro.json 自由文本字段译成英文（增量 / 断点续跑，产出 i18n_fields.json）
│  ├─ star_types.py      # 恒星 9 光谱型定义 + 映射 + 色相偏移（中文光谱名「红矮星 / A 型主序星」按关键词兜底，2026-12-10 修）
│  ├─ gen_star_types_doubao.py # 每型 1 张豆包 AI 代表图（--sun 生成太阳底图）
│  ├─ build_star_images.py# 恒星套模板 + limb 圆拟合 + 色相微调
│  ├─ gen_bigscale_image.py   # 黑洞/星云/星系/星团/结构 程序化生成
│  ├─ venus_circle.py    # 金星特例：NASA 雷达图内切圆
│  ├─ cdp_shot.js        # 移动端真机布局验证（CDP 设备模拟）
│  ├─ serve_nocache.py   # 本地预览（带 Cache-Control:no-cache 头；模拟旧详情 URL 302 到首页弹窗）
│  ├─ test_fetch_astro.py# 解析器+合库回归测试
│  └─ insert_*.py        # 历史一次性批录入（insert_stars/insert_bigscale/insert_bigscale2，已不再日常使用）
└─ docs/                 # 源文件（构建时拷贝到 site/；HTML 页面全部由 gen_pages.py 生成到 site/）
   ├─ data/astro.json    # 天体数据库（唯一事实源）
   ├─ data/catalog-bright.json # 有名字亮星数据源（1539 颗）
   ├─ data/xiu28.json    # 二十八宿距星对照表（28 宿距星 HIP/去极度/断代；距星带站内 star_id）
   ├─ data/shi_star_catalog.json # 石氏星经主表（120 行）
   ├─ data/stellarium_chinese_asterisms.json # Stellarium 中国星官（318 官 + HIP 连线）
   ├─ data/nadc_caafrc.json # 中国古天文基础参考星表（15,537 星，J2000.0）
   ├─ data/nasa_images.json # NASA 真实影像登记表
   ├─ data/i18n_fields.json # 数据层自由文本英文译稿（411 条去重，按 id + 字段索引，可人工审阅）
   ├─ js/i18n.js         # 全站双语运行时：UI 词表 + 可逆 DOM 替换 + 语言按钮绑定
   ├─ js/site-shell.js   # 站点外壳交互：主题切换 / 顶栏高度 / 全站轻量搜索
   ├─ js/astro-explore.js# 首页交互（分类下拉筛选/排序）+ 全局表格横滚包裹（按列数分宽/窄表）
   ├─ js/compare.js      # 独立对比页 /compare/ 逻辑
   ├─ js/solar-embed.js  # 3D 嵌入块：全屏切换 + 移动端横屏提示 + 多来源切换按钮
   ├─ js/object-modal.js # 详情弹窗：懒加载分片 / 直达 URL / 历史 / 复制链接 / 焦点与关闭
   ├─ stylesheets/base.css   # 设计令牌 / 顶栏 / 搜索 / 页脚 / 基础排版 / 详情弹窗样式
   ├─ stylesheets/site.css   # 工具页组件样式 + .solar-embed 嵌入块样式 + 整卡星空背景（6 组专属底图）
   ├─ _headers           # Cloudflare Pages 响应头（全局 Cache-Control: no-cache）
   ├─ _redirects         # Cloudflare Pages 旧详情 URL 302 → /?object=<id>（本地预览同步模拟）
   ├─ assets/planets/*.webp  # 星球贴图（透明背景 600px，对比测量基准）
   ├─ assets/catalog/*.webp  # 目录级亮星共享贴图（按光谱型）
   ├─ assets/backgrounds/*.webp # AI 生成深空背景：sun-sky-02/03/04 + 6 组类别专属 sky-<group>.webp（恒星 3 张变体）
   └─ assets/*.webp          # 正文插图（对象页引用，全站图片统一 WebP）
```

> 构建产物统一在 `site/`（已 `.gitignore`）：`index.html` / `compare/index.html` / `data/index.html` / `404.html` / `search-index.json` / `sitemap.xml` / `js/i18n-data.js` / `data/astro_flat.csv` / `data/details-manifest.json` / `data/details-objects.json` / `data/details-catalog-*.json`，以及拷贝进站点的 js / stylesheets / assets / data / `_headers` / `_redirects` 静态文件。

---

## 三、完整工作流（新增一个天体）

```mermaid
flowchart TD
    U["add_object.py --name 名字"] --> P{"已收录?"}
    P -->|是| S["跳过"]
    P -->|否| L["豆包 :9090 默认<br/>本地 :8080 兜底<br/>分类+抽数据"]
    L --> W["写入 astro.json (幂等)<br/>+ provenance 字段"]
    W --> Y["自动 sync_images --ids"]
    Y --> R{"类别路由 (豆包优先)"}
    R -->|恒星/太阳| E["套豆包模板 (不审核)"]
    R -->|黑洞| F0["程序化 (不审核)"]
    R -->|星云/星系/星团/结构| F["豆包AI占位→回退程序化 (全幅)"]
    R -->|行星/卫星/矮行星/小行星/彗星| G["豆包AI生成→回退程序化 (裁圆)"]
    E --> V["自动 gen_pages.py 生成 site/"]
    F0 --> V
    F --> V
    G --> V
```

**最简用法**：

```bash
python scripts/add_object.py --name "南河三"     # 只给名字，自动分类/抽数据/写库/出图/生成页面/构建
python scripts/add_object.py --name "参宿四" --dry-run  # 先看草稿不落盘、不出图
python scripts/add_object.py --batch names.txt  # 批量录入：names.txt 每行一个名字，豆包两发一致性对拍
python scripts/add_object.py --batch names.txt --dry-run  # 先预览将写入的对象，不落盘
python scripts/add_object.py --recheck --category all    # AI 复校：全量重新抽数，争议字段置空、空缺补填
python scripts/add_object.py --recheck --category star   # 只复校恒星（也支持 planet / 具体名 --name / 名单 --batch）
python scripts/add_object.py --recheck --dry-run         # 先预览将置空/填充的字段，不落盘
```
> 默认一条命令搞定「数据→出图→生成站点」；`--no-sync` 关闭出图、`--no-pages` 关闭页面生成（关闭后需手动 `python scripts/gen_pages.py` 才能在网页看到）。批量模式三阶段解耦（并发抽数→写盘一次→统一出图+build），豆包 `:9090` 两发对拍筛掉随机幻觉；**两发不一致时逐字段合并——一致字段保留、争议字段置 null 不误填**。复校模式（`--recheck`）对已有对象重新抽数做数据清洗：相同字段级规则（争议置空、空缺补填），可按 `--category/--name/--batch` 筛选，官方 API 来源（`data_source=official_api`）默认跳过、`--force` 强制，整批可反复重跑（幂等）。

写入后如需把程序化占位换成 NASA 真图（尤其行星/卫星）：

```bash
python scripts/nasa_image.py <id> <NASA图片URL>   # 你给地址 → 下载+校验标题+自适应裁图+锁定
python scripts/nasa_image.py 智神星 ai             # 豆包图不满意/失败时，按名重试豆包出图(默认重试3次)
python scripts/nasa_image.py 共工星 ai --retries 5  # 改重试次数；--no-pages 可不自动重建站点
```

收尾校验与构建（每次维护必跑）：

```bash
python scripts/lint_data.py && python scripts/gen_pages.py && python scripts/gen_pages.py --check
node scripts/check_site_i18n.js      # 全站双语回归（读 site/ 产物）
node scripts/check_i18n_coverage.js  # 3 页 + 太阳弹窗片段英文覆盖率 + 译表漂移（读 site/ 产物）
```

---

## 四、快速开始（本地）

```bash
pip install -r requirements.txt
python dev.py                 # 一条命令：生成纯静态站点 → 启动预览，默认 http://localhost:8001/
python dev.py --port 3000     # 指定起始端口；被占用自动 +1，不用手动改
python dev.py --no-build      # 只启动已有的 site/（秒开，跳过构建）
```

> `dev.py` 自动处理：端口占用探测 + 自动换端口、`CODEBUDDY_SAFE_DELETE_ENABLED=0`（沙箱清理 `site/` 需要）、no-cache 响应头（避免改 JS/CSS 看到旧版）、启动后自动打开浏览器（`--no-open` 可关）。Ctrl+C 停止。
> 手动分步等价于：`python scripts/gen_pages.py` → `python scripts/serve_nocache.py 8001 site`（后者仍可单独用）。`gen_pages.py` 会清空并重建 `site/`，构建期间预览会短暂 404；纯静态站点（4 页 + 1,826 个详情分片）生成通常几秒钟完成。

---

## 五、数据源与许可

### 5.1 精档天体（287 个，`docs/data/astro.json`）

- **数值数据**：太阳系天体整理自 NASA NSSDC Planetary/Satellite Fact Sheets、NASA/JPL SBDB API（美国政府作品，公共领域）；恒星/星系/星云/黑洞等经 `add_object.py`（AI 编排层）录入——`--name` 模式把名字发给豆包/本地模型，**由 LLM 凭训练记忆给出知名天体的最佳近似真值**（`llm_doubao` / `llm_local` 来源，**不查权威 API、无对拍闸，建议人工校验**）；`--facts` 可喂检索文本、`--json` 可直接录入权威值。
- **星球影像**：行星/卫星多为 NASA 真实影像（公共领域，详情弹窗署名可溯源 PIA 编号，`image_source=nasa`）；恒星为豆包 AI 模板（`doubao_template`）；黑洞为程序化示意图（`programmatic`）；星云/星系/星团/结构及行星/矮行星/卫星/小行星/彗星默认由**豆包 AI 生成**（`doubao`，失败回退程序化 `programmatic`）。网页署名面向访客只显示短文案：「AI 生成」/「程序化示意图」。
- **一句话简介**为本站原创。
- **2MRS 星座名星系团（8 个，2026-12-08 入库）**：来自 `2MRS Galaxy Group Catalog`（Lambert et al. 2020，仓库 `TrystanScottLambert/2MRS_GroupCatalog_Dash` Table 1），只保留有星座通俗名的 8 个（英仙座/后发座/武仙座/蛇夫座/天炉座/波江座/长蛇座/巨蟹座）；纯「阿贝尔XXX / MKW / DC」编号直译名 32 个因无记忆点已移除。半径用 `R200` 维里半径、质量用 `M200` 维里质量（动力学推算）、距离用共动距离；`data_source=catalog_2mrs`、`data_verified=true`，note 明确标注「推算量、非直接实测、用于数量级对比」。图片为星系团专用程序化模板（`reports/gen_cluster_template_images.py`），`image_locked=false` 留待 NASA 真图替换。一次性导入脚本留痕在 `reports/import_2mrs_clusters.py`，不属于日常工作流脚本。
- **OpenNGC 特点星系（9 个，2026-12-08 入库）**：针状/向日葵/烟花/银币/纺锤/伞状/茧/眼睛/巴纳德星系——只取有画面感中文昵称者，纯编号英译名（Fornax A / Perseus A / Leo I 等）不收。半径由 OpenNGC `MajAx` 角直径 × Cosmicflows-4 距离换算（必须用 `d(Mpc) × 3.2616 × θ(rad)`；2026-12-08 修正了把秒差距误当光年、直径低估 3.26 倍的错误，留痕 `reports/fix_opengnc_diameter.py`），明确标注「角径×距离估算、非直接实测」；质量无权威值留空。`data_source=catalog_opengnc`，图片按哈勃型程序化生成。一次性脚本 `reports/tighten_catalog_names.py` 留痕。
- 每个天体详情弹窗标注来源标识与核对日期；数据错误欢迎到 GitHub Issues 反馈。

### 5.2 HYG 肉眼亮星全表（8,870 颗，`docs/data/catalog-hyg-estimated.json`；命名子集 1,539 颗在 `catalog-bright.json`）

- **数据源**：HYG Database v3.7（astronexus/HYG-Database，**CC BY-SA 4.0**），原始 TSV 存于 3D 仓 `astro-solar-3d/data/raw/hyg_v37.csv.gz`。
- **导入**：`python scripts/import_hyg.py --check` 校验全表（8,870 颗 mag ≤ 6.5 星）；`python scripts/estimate_stellar.py` 对**全表 8,870 颗统一推算**温度/半径/质量，输出 `catalog-hyg-estimated.json`，并从中筛出有专名或拜耳编号的 1,539 颗输出 `catalog-bright.json`（v2.11，两层估算口径完全一致）。
- **字段**：星表实测值（视星等 / 绝对星等 / 距离 / 光谱型 / 光度 / 色指数 / 赤经赤纬 / 星座）+ `estimate` 推算块：
  - 温度 ← B−V 色指数经 Ballesteros(2012) 公式（`confidence: medium`）
  - 热光度 ← V 波段绝对星等经 Flower(1996) 热改正 BC_V 换算（`medium`）；HYG 的 `lum` 只是 V 波段，不能直接当热光度
  - 半径 ← 热光度 + 温度经斯特藩-玻尔兹曼定律（`medium`）
  - 质量 ← 光谱型查主序典型质量表（`low`）；光度级 I/II/III 或光度超主序 5 倍者判为巨星/超巨星，**不出质量值**
  - 物理护栏：HYG 用 `100000 pc` 表示距离未知，这类星不出距离/绝对星等/光度/半径；`M_V ≤ −10` 或 `R > 3000 R☉` 同样视为不可靠不出值（避免 4000 R☉ 的假超巨星）
  - 每个推算值带 `method` 与 `confidence`，展示层有「估算」徽章 + 依据列表（2026-12-07 用户拍板：允许估算，但必须标注依据）
  - **统一单位字段**：`estimate` 块在 `value + unit`（R☉ / M☉ / K）之外另产出 `radius_km` / `diameter_km` / `mass_kg` / `temp_c`，与精档 `astro.json` 同口径；总览卡片的 `data-radius` / `data-mass` / `data-temp`、`data/sizecompare.json` 与目录星弹窗「推算参数」表都优先读这些字段（旧数据按常数兜底），实现两套数据源同标准排序与展示
- **去重**：1,539 颗中 27 颗与精档重合（天狼星、织女星等），**统一总览以精档为准**（`gen_pages.py` 按 name_en / HIP 去重），重复项不再出现在总览卡片中。
- **统一天文分类（`scripts/star_classes.py`，v2.12 一维）**：恒星按**演化阶段**分 9 类——主序星 / 亚巨星 / 巨星 / 超巨星 / 白矮星 / 中子星 / 沃尔夫-拉叶星 / 高光度蓝变星 / 变星（+ 恒星兜底）；**颜色不再进筛选键**，只在弹窗详情「类型」行作副标（如「光谱型 A4:p → 亚巨星，颜色：白色」）。精档按 `subtype` 文本映射；亮星按 `spect` 的光度级（Ia/Ib/Iab→超巨星、II/III→巨星、IV→亚巨星、V→主序）映射，**没写光度级时改用推算半径定阶段**（<3 / 3–8 / 8–60 / ≥60 R☉，阈值由显式光度级样本校准），修掉「A4:p 被当白色主序星」这类误标。总览分类下拉、卡片徽章、对比页筛选共用同一套 key；`i18n.js` CATS、`compare.js` CAT_COLOR、`site.css` 徽章四处同步。
- **对比页**：精档 269 + HYG 目录星 8,633（有可推算半径、去重后）全部可参与直径/体积/质量对比，共 **8,902 条**；对比数据独立为 `data/sizecompare.json` 懒加载，对比页本体仅 7.7 KB；估算天体带「估算」角标，缺失的密度/重力/逃逸速度留空不编造。
- **示意图**：`python scripts/gen_catalog_images.py` 从 9 张光谱型模板裁成统一圆盘，9 张共享图服务全部 8,870 颗 HYG 星。
- **规模**：287 精档 + 8,870 HYG 星 − 27 去重 = **总览 9,130 卡片**（8,902 条进对比库，228 条缺半径只供查询）；`site/` 生成 4 个 HTML 页面（总览 / 对比 / 数据集 / 404）+ 9,157 个详情弹窗片段 + 31 个卡片 HTML 分片 + 搜索索引 / sitemap，本地全量生成约 20 秒。

### 5.3 中国传统星表（v2.13 导入，`docs/data/xiu28.json` 等 4 份）

- **数据源**：NADC 国家天文科学数据中心 + Stellarium `skycultures/chinese`，由 `astro-catalog-db` v4 抓取、经 `python scripts/import_chinese_catalogs.py` 导入 `docs/data/`（`--check` 校验同步）：
  - `xiu28.json`：二十八宿距星对照表 28 行（宿名 / 拼音 / 英文 / 四象 / 距星 HIP·拜耳名·去极度 / 距星古名 / 125 CE 与 -355 BCE 两套断代证认），距星带站内恒星 `star_id`（`hip_<HIP>`）与显示名，**28/28 命中 HYG**；来源 NADC 石氏星经（DOI 10.12149/101593，CC BY 4.0）+ Stellarium。
  - `shi_star_catalog.json`：石氏星经主表 120 行（宿、星官、距星、去极度、入宿度、HIP），119/120 命中站内恒星。
  - `stellarium_chinese_asterisms.json`：318 星官（中英文名 + 拼音 + HIP 连线），CC BY-SA。
  - `nadc_caafrc.json`：中国古天文基础参考星表 15,537 星（HIP / RA / Dec / Vmag / pmRA / pmDE / Plx / RV，J2000.0，Vmag < 7；NADC DOI 10.12149/100877，CC BY 4.0）。
- **许可与署名**：NADC 数据 CC BY 4.0（何勃亮 / 国家天文科学数据中心）；Stellarium 文字与连线 CC BY-SA。四份文件随 `docs/data/` 复制到 `site/data/`，数据集页 `/data/` 提供下载。
- **与星表对应**：只按 HIP 精确匹配（`hip_<HIP>`，与 `import_hyg.py` 同口径），不做名称模糊匹配；无匹配写 `null`。二十八宿距星「胃宿一（HIP 12719，35 Ari）」原缺中文名，v2.13 在 `proper_zh.json` 的 `hip` 表补 `"12719": "胃宿一"`，28 宿距星中文名现全齐。
- **觜宿口径（v2.14 定案）**：采用通行中文星名（λ Ori HIP 26207 = 觜宿一、φ1 Ori HIP 26176 = 觜宿二、φ2 Ori HIP 26366 = 觜宿三）；NADC 石氏星经以西南星 φ1 Ori (HIP 26176) 为距星，两套宿序号不一致，`xiu28.json` 的觜宿 `notes` 与数据集页均保留另一说法备注。

### 5.4 总览星座 / 古天区 / 星官筛选（v2.16，`docs/data/sky-groups.json`）

- 三层概念严格分开：**古天区（31 区 = 三垣 + 二十八宿）→ 星官（星组）→ 单颗恒星**；星官不等于宿，三垣不塞进宿。
- `scripts/build_sky_groups.py` + `scripts/chinese_sky_regions.py` 生成 88 星座 + 31 古天区 + 315 星官（另有近南极 23 星官单列 `near_south_pole`，明代后期补入，不计入 31 区）；归属清单依维基《中西星名對照表》（《步天歌》283 星官、《仪象考成》星数、香港太空馆英译）。星官成员 = Stellarium `skycultures/chinese` 318 星官连线顶点 ∪ 全量中文星名（`import_chinese_star_names.py` 由底库 v5 的 d3-celestial 3,056 条与 Stellarium `star_names.zh_CN.fab` 3,230 条合并为 3,060 条 `asterism_zh.json`），按 HIP 精确补员并用星官分组/宿括注消歧，同名星官带天区限定显示（「柱 (角宿)」「柱 (毕宿)」）。上游权威源缺项（如「三师二」）与暗于 HYG V=6.5 的成员不补造。
- 卡片元数据 `cards.json` 带 `con` / `xiu`（古天区 key，兼容旧字段）/ `xingguan`（星官 ID），HTML 带 `data-constellation` / `data-xiu` / `data-xingguan`；精档与目录星详情弹窗均显示「古天区」「星官」两行。
- 工具栏四个同级下拉「分类 / 星座 / 古天区 / 星官」+ 排序，默认全部、AND 组合、各自带「无归属」。88 星座均有卡（无归属 115）；31 古天区均有卡（成员 2633，无归属 6497），较 v2.15 的 1442 提升 83%；304 个星官有卡（成员 2776，无归属 6354），较 v2.15 的 1571 提升 77%。星系、星云、大尺度结构不入任何古天区。
- 中英双语：`i18n-data.js` 的 `cons` / `xiu` / `asterisms` 词表 + `i18n.js` 的 `siteCon()` / `siteXiu()` / `siteAsterism()`，语言切换时下拉选项与计数文案同步重建。

---

## 六、部署到 Cloudflare Pages

1. 代码推送到 GitHub 仓库
2. Cloudflare Pages → Connect to Git，选中仓库
3. 构建设置：Framework preset `None`（纯静态）；Build command `pip install -r requirements.txt && python scripts/gen_pages.py`；output `site`
4. 保存后每次 push 自动构建上线

> 所有 HTML 页面、详情分片与 `search-index.json` / `sitemap.xml` / `js/i18n-data.js` / `data/astro_flat.csv` 都生成在 `site/`，`site/` 已列入 `.gitignore`、**不入库**，由上面的构建命令在 CF 端现场生成。本地预览/构建前也必须先跑 `python scripts/gen_pages.py`（`--check` 仅校验、不生成）。

> **太阳系 3D 页面不在本仓库**：它们是另一个 Cloudflare Pages 站点，以 iframe 形式嵌进来，详见下一章。

---

## 七、太阳系 3D 交互站（外站 iframe）

**3D 工程不在本仓库**——它是独立仓库 + 独立 Cloudflare Pages 站点。本站不为它单设导航页；3D 入口只落在**天体详情弹窗的 3D 可视化块**上（就近展示，无需专门入口）。

| 项 | 值 |
|---|---|
| 3D 工程仓库 | https://github.com/yufengwolf/astro-solar-3d |
| 3D 线上站点 | https://astro-solar-3d.pages.dev |
| 部署方式 | CF Pages 连 GitHub；`npm ci && npm run build`，输出 `dist`，环境变量 `NODE_VERSION=20` |

**URL 说明**（CF Pages 会把 `/xxx.html` 308 重定向到 `/xxx`，所以统一用无扩展名写法）：

- 3D 站根路径 `https://astro-solar-3d.pages.dev/` 是导航主页（卡片，列出全部系统）
- 各系统：`/overview`（太阳系总览）、`/earth-moon`、`/mars`、`/jupiter`、`/saturn`、`/uranus`、`/neptune`、`/pluto`

**改哪里**：

- 改 3D 内容（天体、轨道、贴图）→ 去 3D 仓库改并 push，CF 自动部署，**本站无需任何改动**
- 改嵌入样式 / 全屏 / 横屏提示 → 本仓库的 `docs/js/solar-embed.js` 与 `site.css` 的 `.solar-embed`

**为什么不放本站目录**：产物约 20MB / 57 个文件。塞进本仓库会让每次 push 都带上这些静态文件，
并连带触发本站全量重建。拆开后两边构建彻底解耦，各自独立缓存。

**全屏实现**：按钮在本站页面上，调的是本站元素的 `requestFullscreen()`（同源，无需授权）；
iframe 上的 `allow="fullscreen"` 只是兜底。移动端全屏会尝试锁定横屏，仍竖屏则显示旋转提示；
iOS Safari 不支持元素全屏时回退为新标签打开独立页。

### 7.1 详情弹窗 3D 可视化块（P3：viz-manifest 契约）

P3 给**每个天体详情弹窗**加了一个条件渲染的「3D 交互可视化」块（hero 正下方、参数表之前），**按天体就近展示它的 3D**。

**架构原则（用户拍板）**：本仓库只做「消费者」——
- 提供**窗口（iframe）** + **地址（`go.html?body=<id>&embed=1`）**；
- **绝不硬编码**「某天体 → 某场景 HTML」。具体渲染成什么（地球单独 / 地月系统 / 太阳专属视角……）完全由外部仓库 `astro-solar-3d` 决定。
- `viz-manifest.json` 就是这份「契约表格」：本仓库只声明「哪些天体有 3D、透传哪个 id」，外部仓库按 id 填充内容。

- **契约来源 `viz-manifest.json`**（仓库根）：由 `scripts/gen_viz_manifest.py` **消费**外部仓库发布的 `links.json` 快照（仓库内 `scripts/solar3d_links.json`，`--sync` 可从线上刷新）机械派生。即「哪些天体有 3D」这张表由外部仓库填充，本仓库只读它；`gen_pages` 生成详情分片前读 `viz-manifest.json`，无条目就不渲染（优雅降级）。
- **外链格式**（astro-solar-3d 规定）：万能入口 `go.html?body=<ID>` 只给 id，外部仓库自动落到正确页面（太阳系/卫星系/银河系…）；追加 `&embed=1` 隐藏导航/菜单只留天体特写（适合 iframe）；详情弹窗块还附「打开完整交互版 ↗」链接（去掉 `embed=1` 的新标签地址）。
- **当前唯一外部 3D 源**：`astro-solar-3d`（Cloudflare Pages `astro-solar-3d.pages.dev`，我方自有，真实三维太阳系），其 `links.json` 含 **210** 个天体（行星/卫星/冥王星/深空恒星星云），支持 `?body=<id>` 直达外链。详情分片匹配我库 287 天体后，当前 **142 个**（49%）有 3D 覆盖。
- **size-of-space 暂未接入**：用户尚未把它部署到 CF Pages（fork 带 `deploy.yml` 但未开 Pages），待部署后再作为第二个来源加回 `gen_viz_manifest.py`。

> 改 3D 覆盖度：外部仓库新增天体后，运行 `python scripts/gen_viz_manifest.py --sync` 刷新 `solar3d_links.json` 快照（或手动复制其部署产物的 `links.json`），再重跑 `gen_viz_manifest.py` + `gen_pages` 即可，无需改代码。仅当**我库 id 与外部 id 命名不一致**时才需在 `gen_viz_manifest.py` 的 `ALIASES` 里加一条（如 `sgr_a_star→sagA`、`cyg_x1→cygx1`）。

---

## 八、全站中英双语（顶栏切换）

站点所有页面共用**一个语言状态**：顶栏 **中 / EN** 按钮由模板内置在明暗模式切换**左侧**（与 yufeng / qr-art 等仓库同一套控件），选择写入 `localStorage['astro-site-lang']`（并同步 `yf-lang`），刷新与跨页面均保持；`<html data-lang>` / `<html lang>` 同步切换。URL 上的 `?lang=` / `?theme=`（共享侧栏跨站接力）在 `<head>` 内联脚本中优先读取，避免首屏闪烁。

| 层 | 事实源 | 职责 |
|---|---|---|
| 数据 | `astro.json` 的 `name_en` / `tagline_en`（213/213，`lint_data.py` 强制必填） | `gen_pages.py` 产出 `site/js/i18n-data.js`，按 **id** 索引名称 / 分类 / 简介的中英双份 |
| 数据译稿 | `docs/data/i18n_fields.json`（411 条去重「中文原文 → 英文」，按 **id + 字段** 索引） | 覆盖 `subtype` / `note` / `atmosphere` / `spectral_type` / `constellation` / `image_credit` / `members` / `host_star`，以及数据集页来源清单与待补充；`gen_pages.py` 拼成 `i18n-data.js` 的 `fields` 表，运行时按**整串精确**替换（不做名称匹配） |
| 词表 | `docs/js/i18n.js` 的 `UI` + `CATS` | 站点名、导航、表头、字段、按钮、提示、单位的中英对照 |
| 运行时 | `docs/js/i18n.js` | 可逆文本节点替换（WeakMap 存原文）、`BLOCKS` 静态块译表、`PATTERNS` / `CELL_SUB` 有界替换、`data-en` / `data-en-html` 精确属性、名称主次互换、`site:langchange` 事件、顶栏按钮绑定、译表漂移检测 |
| 业务脚本 | `astro-explore.js` / `compare.js` / `solar-embed.js` / `object-modal.js` | 动态生成的计数 / 对比表 / 全屏按钮 / 弹窗 chrome 改用 `siteT()`，并监听语言变更重渲染；弹窗详情片段注入后调用 `window.applyI18nTo(root)` |

**边界**：仅 `articles/` 科普长文正文仍保留中文（内容本地化，不做界面 i18n）；数据层自由文本已由 `i18n_fields.json` 全量翻译，实测 3 个核心页面 + 太阳详情弹窗片段英文模式中文残留 **0**。`data-en` 用于纯文本整块替换；**含 `<a>` 链接的块必须改用 `data-en-html`**（`textContent` 赋值会抹掉链接）。新增 UI 文案同步 `i18n.js` 的 `UI`；改任一 CSS/JS 必须递增 `scripts/gen_pages.py` 的 `ASSET_VERSION`（模板据此生成 `?v=` 查询串）。

```mermaid
flowchart LR
    FE["i18n_fields.json<br/>411 条自由文本译稿"] --> GP
    AS["astro.json<br/>name_en / tagline_en (202)"] --> GP["gen_pages.py"]
    GP --> ID["site/js/i18n-data.js<br/>names / cats / taglines / fields"]
    ID --> RT["i18n.js<br/>UI 词表 + 可逆 DOM 替换"]
    RT --> HDR["顶栏 中/EN 按钮<br/>localStorage 持久化"]
    HDR -. site:langchange .-> RT
    RT -. 事件 .-> BIZ["三个业务 JS<br/>重渲染动态文案"]
    BIZ --> PG["全站页面与详情弹窗<br/>首页 / 对比 / 数据 / 3D"]
    RT --> PG
    CV["check_i18n_coverage.js<br/>3 页 + 弹窗片段覆盖率 100% / 漂移 0"] -.校验.-> PG
```

验证：`node scripts/check_site_i18n.js`（jsdom 实跑 61 项：顶栏位置、语言持久化、中文↔英文可逆、名称互换、徽章、简介、表头、影像署名链接保留、详情弹窗片段、对比页表格）+ `node scripts/check_i18n_coverage.js`（3 页 + 太阳详情弹窗片段英文覆盖率 ≥99%、译表漂移 0），必须先运行 `python scripts/gen_pages.py` 生成 `site/`。

## 九、文档维护约定

**硬规则**：本站任何脚本或工作流变更（新增/修改/删除脚本、增删命令参数、改图片路由、改数据字段、改 LLM 路由），都**必须在同一轮改动中同步更新 [维护指南.md](维护指南.md) 与本文档**（对应章节 + 流程图），并随代码一起提交。**不依赖任何人提醒。** 详细清单见维护指南第十一章。
