#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
rail_hook.py — MkDocs 构建钩子：给每个页面注入 yufeng 共享侧栏（异步加载）

在 on_post_build 阶段遍历 site_dir 下所有 HTML，在 </head> 前插入：
  1. 关键布局内联 CSS（侧栏宽度 / body 留白 / 折叠态 / 移动端归零）
  2. rail.css preload + onload 转 stylesheet + rail.js 异步注入
  3. 站点头部标签栏注入：在 Material header 的 <nav> 内 logo 与汉堡按钮之间
     插入"天体总览 / 天体对比 / 宇宙层级"三个标签，与 logo 同行，href 按页面深度自动计算。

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


def _compute_tab_hrefs(rel_path: str) -> list:
    """根据页面相对路径计算三个标签的 href。
    rel_path 如 'index.html' / 'compare/index.html' / 'objects/sun/index.html'
    返回三个 href：首页 / 天体对比 / 宇宙层级
    """
    parts = rel_path.replace("\\", "/").split("/")
    # 去掉末尾的 index.html
    if parts and parts[-1] == "index.html":
        parts = parts[:-1]
    depth = len(parts)  # 相对于 site_dir 的目录层数

    if depth == 0:
        return [".", "./compare/", "./universe/"]

    ups = "../" * depth

    if depth == 1:
        # 在 compare/ 或 universe/ 下
        if parts[0] == "compare":
            return ["../", ".", "../universe/"]
        else:
            return ["../", "../compare/", "."]

    # depth >= 2
    return [ups, ups + "compare/", ups + "universe/"]


def _get_active_tab_key(page_rel: str) -> str:
    """根据页面相对路径判断哪个标签应激活。"""
    if page_rel.startswith("compare"):
        return "navCompare"
    elif page_rel.startswith("universe"):
        return "navUniverse"
    return "navOverview"


def _inject_header_tabs(html: str, rel_path: str) -> str:
    """在 Material header 的 <nav class="md-header__inner"> 内，
    logo </a> 之后、汉堡 <label> 之前插入三个标签。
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
    tabs_html = "\n".join(tab_parts)

    # 在 </a>（logo 结束）和 <label（汉堡开始）之间插入
    pattern = re.compile(
        r'(<a\s+[^>]*md-logo[^>]*>.*?</a>\s*)'
        r'(<label\s+[^>]*for="__drawer"[^>]*>)',
        re.DOTALL
    )
    match = pattern.search(html)
    if not match:
        return html
    insert_pos = match.start(2)  # 在汉堡 label 之前插入
    return html[:insert_pos] + tabs_html + "\n    " + html[insert_pos:]


def on_post_build(config):
    site_dir = config.get("site_dir")
    if not site_dir or not os.path.isdir(site_dir):
        print("[rail-hook] 跳过：site_dir 不存在")
        return

    count = 0
    for root, _, files in os.walk(site_dir):
        for name in files:
            if not name.endswith(".html"):
                continue
            path = os.path.join(root, name)
            try:
                with open(path, "r", encoding="utf-8") as f:
                    html = f.read()
                if MARKER in html:
                    continue  # 幂等：已注入过
                if "</head>" not in html:
                    continue

                # 计算页面相对路径（相对于 site_dir）
                rel = os.path.relpath(path, site_dir).replace("\\", "/")
                # 去掉 .html 后缀得到路径部分
                page_rel = re.sub(r"/index\.html$", "/", rel)
                if page_rel.endswith("/"):
                    page_rel = page_rel[:-1]
                if page_rel == "index":
                    page_rel = ""

                html = html.replace("</head>", SNIPPET + "  </head>", 1)
                # 注入站点头部标签栏
                html = _inject_header_tabs(html, page_rel)

                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write(html)
                count += 1
            except Exception as e:
                print("[rail-hook] 警告：注入 %s 失败：%s" % (name, e))

    print("[rail-hook] 已向 %d 个页面注入共享侧栏（异步加载）" % count)
