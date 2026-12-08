#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
rail_hook.py — MkDocs 构建钩子：给每个页面注入 yufeng 共享侧栏（异步加载）

在 on_post_build 阶段遍历 site_dir 下所有 HTML，在 </head> 前插入：
  1. 关键布局内联 CSS（侧栏宽度 / body 留白 / 折叠态 / 移动端归零）
  2. rail.css preload + onload 转 stylesheet + rail.js 异步注入
  3. 站点头部标签栏注入：用三个标签替代 Material header 中的 logo <a>，
     标签包在 .md-header__tabs 容器内（等宽、全宽自适应），
     header 的站点名/标题由 rail-adapter.css 隐藏（不破坏 DOM），
     href 按页面深度自动计算。

与 img-cropper 仓库 42607b2 的异步加载方案一致。
钩子失败只告警、不中断构建。
"""
import os
import re

RAIL_BASE = "https://yufeng-8x3.pages.dev"
MARKER = "data-rail-critical"

SNIPPET = """    <!-- 共享侧栏：单一来源在 yufeng 仓库；异步加载，不阻塞首屏与 DOMContentLoaded -->
    <style data-rail-critical>
      :root { --rail-w: 244px; }
      body { padding-left: var(--rail-w); }
      body.rail-collapsed { --rail-w: 74px; }
      @media (max-width: 860px) { body { padding-left: 0; } }
    </style>
    <link rel="preload" as="style" href="https://yufeng-8x3.pages.dev/rail.css" onload="this.onload=null;this.rel='stylesheet'">
    <noscript><link rel="stylesheet" href="https://yufeng-8x3.pages.dev/rail.css"></noscript>
    <script data-rail-loader>
      (function () {
        var s = document.createElement("script");
        s.src = "https://yufeng-8x3.pages.dev/rail.js";
        s.setAttribute("data-current", "astro-blog");
        s.async = true;
        document.head.appendChild(s);
      })();
    </script>
"""

# 站点头部标签栏：三个标签，key/zh/en 三元组
HEADER_TABS = [
    ("navOverview",  "天体总览", "Object Explorer"),
    ("navCompare",   "天体对比", "Size Comparison"),
    ("navUniverse",  "宇宙层级", "Cosmic Hierarchy"),
]
# 宇宙层级真实产物目录是 universe-hierarchy/（不是 universe/）
UNIVERSE_DIR = "universe-hierarchy"


def _compute_tab_hrefs(rel_path: str) -> list:
    """根据页面相对路径计算三个标签的 href。
    rel_path 如 'index.html' / 'compare/index.html' / 'objects/sun/index.html'
    返回三个 href：首页 / 天体对比 / 宇宙层级
    """
    parts = rel_path.replace("\\", "/").split("/")
    # 去掉末尾的 index.html
    if parts and parts[-1] == "index.html":
        parts = parts[:-1]
    # 空串/'.' 视作首页
    if not parts or parts == [""]:
        parts = []
    depth = len(parts)  # 相对于 site_dir 的目录层数

    if depth == 0:
        return [".", "./compare/", "./%s/" % UNIVERSE_DIR]

    ups = "../" * depth

    if depth == 1:
        # 在 compare/ 或 universe-hierarchy/ 下
        if parts[0] == "compare":
            return ["../", ".", "../%s/" % UNIVERSE_DIR]
        elif parts[0] == UNIVERSE_DIR:
            return ["../", "../compare/", "."]
        else:
            return ["../", "../compare/", "../%s/" % UNIVERSE_DIR]

    # depth >= 2
    return [ups, ups + "compare/", ups + UNIVERSE_DIR + "/"]


def _get_active_tab_key(page_rel: str) -> str:
    """根据页面相对路径判断哪个标签应激活。"""
    if page_rel.startswith("compare"):
        return "navCompare"
    elif page_rel.startswith(UNIVERSE_DIR) or page_rel.startswith("universe"):
        return "navUniverse"
    return "navOverview"


def _inject_header_tabs(html: str, rel_path: str) -> str:
    """用三个标签替代 Material header 中的 logo <a>，
    标签包在 .md-header__tabs 容器内，成为 header <nav> 第一个元素。
    header 的站点名/页面标题（.md-header__title）由 rail-adapter.css 隐藏，
    不在此处删 DOM —— 避免非贪婪正则误伤嵌套节点、留下孤立文字。
    """
    hrefs = _compute_tab_hrefs(rel_path)
    active_key = _get_active_tab_key(rel_path)
    tab_parts = []
    for (key, zh, en), href in zip(HEADER_TABS, hrefs):
        cls = 'class="md-header__tabs-item'
        if key == active_key:
            cls += ' is-active"'
            aria = 'aria-current="page"'
        else:
            cls += '"'
            aria = ''
        tab_parts.append(
            '<a %s href="%s" data-tab-key="%s" '
            'data-en="%s" aria-label="%s" %s>%s</a>'
            % (cls, href, key, en, zh, aria, zh)
        )
    tabs_html = (
        '<div class="md-header__tabs" role="navigation" aria-label="站点导航">\n'
        + "\n".join(tab_parts)
        + "\n    </div>"
    )

    # 替换整个 logo <a> 元素（含其内部 svg），标签容器替代其位置
    pattern = re.compile(
        r'<a\s+[^>]*md-logo[^>]*>.*?</a>\s*',
        re.DOTALL
    )
    match = pattern.search(html)
    if not match:
        return html
    replace_start = match.start()
    replace_end = match.end()
    return html[:replace_start] + tabs_html + "\n    " + html[replace_end:]


def on_post_build(config):
    site_dir = config.get("site_dir")
    if not site_dir or not os.path.isdir(site_dir):
        print("[rail-hook] 跳过：site_dir 不存在")
        return

    count = snippet_count = 0
    for root, _, files in os.walk(site_dir):
        for name in files:
            if not name.endswith(".html"):
                continue
            path = os.path.join(root, name)
            try:
                with open(path, "r", encoding="utf-8") as f:
                    html = f.read()
                if "</head>" not in html:
                    continue

                # 计算页面相对路径（相对于 site_dir）
                rel = os.path.relpath(path, site_dir).replace("\\", "/")
                page_rel = re.sub(r"/index\.html$", "/", rel)
                if page_rel.endswith("/"):
                    page_rel = page_rel[:-1]
                if page_rel == "index":
                    page_rel = ""

                # 1. 始终替换 logo（即使二次构建也要重做）
                html = _inject_header_tabs(html, page_rel)
                count += 1

                # 2. 幂等地注入 SNIPPET（只一次）
                if MARKER not in html:
                    html = html.replace("</head>", SNIPPET + "  </head>", 1)
                    snippet_count += 1

                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write(html)
            except Exception as e:
                print("[rail-hook] 警告：注入 %s 失败：%s" % (name, e))

    print("[rail-hook] 已向 %d 个页面注入标签栏" % count)
    print("[rail-hook] 已向 %d 个页面注入共享侧栏（异步加载）" % snippet_count)
