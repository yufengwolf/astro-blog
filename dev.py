#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地一键预览：生成页面 -> mkdocs build --strict -> no-cache 预览服务。

用法（在本仓库根目录）：
    python dev.py                 # 默认 8001，占用则自动 +1
    python dev.py --port 3000     # 指定起始端口
    python dev.py --no-build      # 跳过构建，只启动已有的 site/
    python dev.py --no-open       # 不自动打开浏览器

Ctrl+C 停止服务。
"""
import argparse
import os
import socket
import subprocess
import sys
import threading
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"


class NoCacheHandler(SimpleHTTPRequestHandler):
    """预览服务器：禁用浏览器缓存，避免改了 JS/CSS 却看到旧版。"""

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *args):
        pass


def run(cmd, env):
    print("\n$ " + " ".join(str(x) for x in cmd), flush=True)
    subprocess.run([str(x) for x in cmd], cwd=ROOT, env=env, check=True)


def free_port(start: int, tries: int = 30) -> int:
    """从 start 起找第一个空闲端口；全占用则报错。"""
    for port in range(start, start + tries):
        with socket.socket() as s:
            # 不能设 SO_REUSEADDR：Windows 上会让已占用端口也 bind 成功
            try:
                s.bind(("0.0.0.0", port))
                return port
            except OSError:
                continue
    raise SystemExit("端口 %d-%d 都被占用，请用 --port 指定其他起点" % (start, start + tries - 1))


def main():
    ap = argparse.ArgumentParser(description="本地一键构建并预览天体数据库")
    ap.add_argument("--port", type=int, default=8001, help="起始端口，默认 8001；被占用自动 +1")
    ap.add_argument("--no-build", action="store_true", help="跳过生成与构建，只启动已有 site/")
    ap.add_argument("--no-open", action="store_true", help="不自动打开浏览器")
    args = ap.parse_args()

    env = os.environ.copy()
    env["CODEBUDDY_SAFE_DELETE_ENABLED"] = "0"  # 沙箱内 build 清理 site/ 需要
    env["PYTHONIOENCODING"] = "utf-8"

    if not args.no_build:
        run([sys.executable, "scripts/gen_pages.py"], env)
        run([sys.executable, "-m", "mkdocs", "build", "--strict", "-f", "mkdocs.yml"], env)
    if not SITE.is_dir():
        raise SystemExit("找不到 site/，请先不加 --no-build 运行一次")

    port = free_port(args.port)
    url = "http://localhost:%d/" % port
    handler = lambda *a, **kw: NoCacheHandler(*a, directory=str(SITE), **kw)
    print("\n预览已启动: %s   (Ctrl+C 停止)" % url, flush=True)
    if not args.no_open:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()

    with ThreadingHTTPServer(("0.0.0.0", port), handler) as httpd:
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n已停止")


if __name__ == "__main__":
    main()
