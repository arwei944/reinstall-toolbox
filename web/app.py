"""一键迁移工具 — WebView2 桌面入口（pywebview）。

双击打包后的 exe 即弹出原生桌面窗口（无地址栏、无命令行黑窗），
内嵌 WebView2 渲染本地前端，前端通过同源 REST API 调用脚本引擎。

用法：
    python web/app.py          # 源码模式
    python web/app.py --port 8888
"""
import os
import sys
import threading

# 控制台强制 UTF-8（windowed exe 无控制台，源码模式有益于中文输出）
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

# 定位项目根目录（exe 冻结模式 / 源码模式）
if getattr(sys, 'frozen', False):
    PROJECT_ROOT = os.path.dirname(os.path.abspath(sys.executable))
else:
    PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

sys.path.insert(0, os.path.join(PROJECT_ROOT, 'web'))
sys.path.insert(0, PROJECT_ROOT)

import server  # noqa: E402


def _pick_port(base=8787, tries=20):
    """从 base 起找一个空闲端口。"""
    for port in range(base, base + tries):
        try:
            probe = server.ThreadingHTTPServer(('127.0.0.1', port), server.Handler)
            probe.server_close()   # 立即释放探测占用的端口
            return port
        except OSError:
            continue
    return None


def main():
    port = _pick_port()
    if port is None:
        print('ERROR: 找不到可用端口（8787-8707 均被占用）', file=sys.stderr)
        sys.exit(1)
    server.PORT = port

    # 校验项目结构（与 server.main 相同）
    if not os.path.isfile(os.path.join(PROJECT_ROOT, 'setup.ps1')):
        print('ERROR: project root not detected.')
        print('  exe 需与 setup.ps1、config、scripts、compose 放在同一目录下。')
        sys.exit(1)

    httpd = server.ThreadingHTTPServer(('127.0.0.1', port), server.Handler)
    server.httpd = httpd
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    import webview  # 延迟导入，避免非必要开销

    try:
        version = server.get_version().get('version', '0.0.0')
    except Exception:
        version = '0.0.0'

    url = 'http://127.0.0.1:{0}'.format(port)
    window = webview.create_window(
        '一键迁移工具 v{0}'.format(version),
        url,
        width=1200,
        height=800,
        min_size=(940, 660),
        background_color='#F5F5F7',
        text_select=False,
    )
    webview.start()

    # 窗口关闭后停止服务并释放端口
    try:
        httpd.shutdown()
    except Exception:
        pass
    try:
        httpd.server_close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
