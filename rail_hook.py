#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
rail_hook.py — MkDocs 构建钩子：给每个页面注入 yufeng 共享侧栏（异步加载）

在 on_post_build 阶段遍历 site_dir 下所有 HTML，在 </head> 前插入：
  1. 关键布局内联 CSS（侧栏宽度 / body 留白 / 折叠态 / 移动端归零）——防远程 CSS 到达后布局跳动
  2. rail.css preload + onload 转 stylesheet —— 不阻塞首屏渲染
  3. rail.js 动态 async 注入 —— 不阻塞 DOMContentLoaded
  4. rail-adapter.css / rail-adapter.js —— 顶部标签栏、主题/语言桥接（随站点其他 extra 资源由 mkdocs 注入）

与 img-cropper 仓库 42607b2 的异步加载方案一致。
钩子失败只告警、不中断构建。
"""
import os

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
                html = html.replace("</head>", SNIPPET + "  </head>", 1)
                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write(html)
                count += 1
            except Exception as e:
                print("[rail-hook] 警告：注入 %s 失败：%s" % (name, e))

    print("[rail-hook] 已向 %d 个页面注入共享侧栏（异步加载）" % count)
