#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一键迁移工具 - 本地 Web 控制面板后端
====================================
基于 Python 标准库实现（零第三方依赖），提供 REST API 封装项目中的
PowerShell 脚本，并把前端静态页面托管到本机。

启动（项目根目录下）:
    python web/server.py              # 默认端口 8787
    PORT=9000 python web/server.py    # 指定端口

安全说明:
    仅监听 127.0.0.1（本机回环），不会暴露到局域网。
    运行安装任务需要管理员权限，建议以管理员身份启动本服务。
"""

import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

# ---------------------------------------------------------------------------
# 路径常量
#   - 源码运行:  __file__ = <项目>/web/server.py -> 项目根为其上级
#   - exe 运行:  sys.executable = <项目>/一键迁移工具.exe -> 项目根为其所在目录
# ---------------------------------------------------------------------------
if getattr(sys, 'frozen', False):
    PROJECT_ROOT = os.path.dirname(os.path.abspath(sys.executable))
else:
    PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_DIR = os.path.join(PROJECT_ROOT, 'web')
STATIC_DIR = os.path.join(WEB_DIR, 'static')
CONFIG_DIR = os.path.join(PROJECT_ROOT, 'config')
LOG_FILE = os.path.join(PROJECT_ROOT, 'setup.log')
SYSTEM_CONFIG_JSON = os.path.join(CONFIG_DIR, 'system-config.json')
COMPOSE_FILE = os.path.join(PROJECT_ROOT, 'compose', 'docker-compose.yml')
VERSION_FILE = os.path.join(PROJECT_ROOT, 'version.json')

LISTS = {
    'winget':   os.path.join(CONFIG_DIR, 'winget-packages.txt'),
    'choco':    os.path.join(CONFIG_DIR, 'choco-packages.txt'),
    'exported': os.path.join(CONFIG_DIR, 'winget-packages.exported.txt'),
}

PORT = int(os.environ.get('PORT', '8787'))

# ---------------------------------------------------------------------------
# 运行任务存储（内存态，服务重启后清空）
# ---------------------------------------------------------------------------
_LOCK = threading.Lock()
_RUNS = {}                     # run_id -> dict
_RUN_ORDER = []                # 保持插入顺序
_CFG_CACHE = {'data': None, 'ts': 0.0}
_CFG_CACHE_TTL = 15.0          # 秒


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def is_admin():
    """检测当前进程是否以管理员身份运行（仅 Windows）。"""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# PyInstaller --noconsole（windowed）模式下，子进程句柄问题会导致
# powershell.exe 等子进程挂起。统一加 stdin=DEVNULL + CREATE_NO_WINDOW 修复。
_CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def run_sync(cmd, timeout=30):
    """同步执行命令，返回 (returncode, stdout_str, stderr_str)。"""
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            timeout=timeout,
            shell=False,
            stdin=subprocess.DEVNULL,
            creationflags=_CREATE_NO_WINDOW,
        )
        out = proc.stdout.decode('utf-8', errors='replace')
        err = proc.stderr.decode('utf-8', errors='replace')
        return proc.returncode, out, err
    except subprocess.TimeoutExpired:
        return -1, '', 'TIMEOUT'
    except FileNotFoundError:
        return -1, '', 'NOT_FOUND'
    except Exception as exc:  # pragma: no cover
        return -1, '', str(exc)


def tail_file(path, lines=300):
    """读取文本文件末尾 lines 行（兼容 UTF-8 / UTF-8 BOM / GBK 兜底）。"""
    if not os.path.isfile(path):
        return []
    try:
        with open(path, 'rb') as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            # 只读末尾约 64KB，再按行切分
            back = min(size, 64 * 1024)
            f.seek(size - back)
            data = f.read()
        for enc in ('utf-8-sig', 'utf-8', 'gbk'):
            try:
                text = data.decode(enc)
                break
            except (UnicodeDecodeError, LookupError):
                continue
        else:
            text = data.decode('utf-8', errors='replace')
        parts = text.splitlines()
        return parts[-lines:] if len(parts) > lines else parts
    except Exception:
        return []


# ---------------------------------------------------------------------------
# PowerShell 命令构造
# ---------------------------------------------------------------------------
def ps_quote(s):
    """把字符串包装成 PowerShell 单引号字符串字面量。"""
    return "'" + str(s).replace("'", "''") + "'"


def build_ps_call(rel_script, arg_tokens=()):
    """构造调用项目内 .ps1 的 powershell.exe 命令行（stdout 强制 UTF-8）。"""
    script_path = os.path.join(PROJECT_ROOT, rel_script)
    cmdline = ("[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
               "& {0} {1}".format(ps_quote(script_path), ' '.join(arg_tokens)))
    return ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', cmdline]


def build_setup_cmd(opts):
    tokens = []
    if opts.get('dryRun'):       tokens.append('-DryRun')
    if opts.get('skipConfig'):   tokens.append('-SkipConfig')
    if opts.get('skipChoco'):    tokens.append('-SkipChoco')
    if opts.get('onlyPackages'): tokens.append('-OnlyPackages')
    if opts.get('onlyConfig'):   tokens.append('-OnlyConfig')
    if opts.get('listFile'):
        # 指定安装来源清单（默认 config/winget-packages.txt）
        tokens.append('-ListFile {0}'.format(ps_quote(opts['listFile'])))
    return build_ps_call('setup.ps1', tokens)


def build_export_cmd(opts):
    tokens = []
    if opts.get('noExclude'):   tokens.append('-NoExclude')
    if opts.get('path'):
        tokens.append('-Path {0}'.format(ps_quote(opts['path'])))
    return build_ps_call(r'scripts\Export-CurrentApps.ps1', tokens)


def build_compose_cmd(action):
    """构造 docker compose 命令（up/down/pull）。"""
    cmd = ['docker', 'compose', '-f', COMPOSE_FILE]
    if action == 'up':
        cmd += ['up', '-d']
    elif action == 'down':
        cmd += ['down']
    elif action == 'pull':
        cmd += ['pull']
    return cmd


def build_upgrade_cmd(opts):
    """构造升级脚本调用（winget upgrade）。"""
    tokens = []
    if opts.get('id'):
        tokens.append('-Id {0}'.format(ps_quote(opts['id'])))
    elif opts.get('listFile'):
        tokens.append('-ListFile {0}'.format(ps_quote(opts['listFile'])))
    else:
        tokens.append('-All')
    if opts.get('dryRun'):
        tokens.append('-DryRun')
    return build_ps_call(r'scripts\Update-Packages.ps1', tokens)


# ---------------------------------------------------------------------------
# 运行任务（后台线程 + 轮询）
# ---------------------------------------------------------------------------
def _spawn_run(run_id, cmd, cwd):
    def target():
        run = _RUNS[run_id]
        try:
            proc = subprocess.Popen(
                cmd, cwd=cwd,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                shell=False,
                stdin=subprocess.DEVNULL,
                creationflags=_CREATE_NO_WINDOW,
            )
            for raw in proc.stdout:
                line = raw.decode('utf-8', errors='replace')
                run['lines'].append(line)
                if len(run['lines']) > 4000:   # 保留最近 4000 行，防内存膨胀
                    run['lines'] = run['lines'][-4000:]
            proc.wait()
            run['exit_code'] = proc.returncode
            run['status'] = 'finished'
        except FileNotFoundError:
            run['status'] = 'error'
            run['error'] = 'COMMAND_NOT_FOUND'
        except Exception as exc:  # pragma: no cover
            run['status'] = 'error'
            run['error'] = str(exc)
        finally:
            run['finished'] = time.time()

    t = threading.Thread(target=target, daemon=True)
    t.start()


def start_run(kind, payload):
    run_id = uuid.uuid4().hex[:12]
    run = {
        'id': run_id,
        'kind': kind,
        'status': 'running',
        'exit_code': None,
        'lines': [],
        'started': time.time(),
        'finished': None,
        'error': None,
    }
    with _LOCK:
        _RUNS[run_id] = run
        _RUN_ORDER.append(run_id)
        if len(_RUN_ORDER) > 50:
            old = _RUN_ORDER.pop(0)
            _RUNS.pop(old, None)

    if kind == 'setup':
        cmd = build_setup_cmd(payload.get('options', {}))
    elif kind == 'export':
        cmd = build_export_cmd(payload.get('options', {}))
    elif kind == 'compose':
        cmd = build_compose_cmd(payload.get('action', 'up'))
    elif kind == 'upgrade':
        cmd = build_upgrade_cmd(payload.get('options', {}))
    else:
        run['status'] = 'error'
        run['error'] = 'unknown kind'
        run['finished'] = time.time()
        return run

    _spawn_run(run_id, cmd, cwd=PROJECT_ROOT)
    return run


def list_runs():
    with _LOCK:
        out = []
        for rid in _RUN_ORDER[-20:]:
            r = _RUNS[rid]
            out.append({
                'id': r['id'],
                'kind': r['kind'],
                'status': r['status'],
                'exit_code': r['exit_code'],
                'started': r['started'],
                'finished': r['finished'],
                'lines': len(r['lines']),
            })
        return out


def get_run(run_id):
    """获取单个运行任务快照（线程安全）。"""
    with _LOCK:
        r = _RUNS.get(run_id)
        if not r:
            return None
        return {
            'id': r['id'], 'kind': r['kind'],
            'status': r['status'], 'exit_code': r['exit_code'],
            'lines': list(r['lines']),
            'started': r['started'], 'finished': r['finished'],
            'error': r['error'],
        }


# ---------------------------------------------------------------------------
# 软件清单读写
# ---------------------------------------------------------------------------
def _split_inline_comment(rest):
    """拆分行内注释：'id # 说明' -> ('id', '说明')。与 common.ps1 规则一致。"""
    m = re.search(r'\s+#\s+(.*)$', rest)
    if m:
        return rest[:m.start()].strip(), m.group(1).strip()
    return rest.strip(), ''


def _split_version(entry):
    """拆 'id@version' -> ('id', 'version')；无 @ 时 version 为空。

    winget 包 ID 不含 @，因此 @ 是安全的分隔符，用于锁定/指定版本。
    """
    at = entry.find('@')
    if at > 0:
        return entry[:at].strip(), entry[at + 1:].strip()
    return entry.strip(), ''


def parse_package_lines(raw):
    """把清单原文解析成结构化行。

    返回 items: [{type: blank|section|comment|pkg, text, id?, enabled?, comment?}]
    """
    items = []
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped:
            items.append({'type': 'blank', 'text': ''})
            continue
        if stripped.startswith('[') and stripped.endswith(']'):
            items.append({'type': 'section', 'text': line})
            continue
        if stripped.startswith('#'):
            # 尝试识别"被注释掉的包"（# 后紧跟一个包 ID），便于 UI 里启用
            candidate = stripped.lstrip('#').strip()
            if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9@._\-+]*', candidate or ''):
                pid, pver = _split_version(candidate)
                items.append({
                    'type': 'pkg', 'text': line,
                    'id': pid, 'version': pver, 'enabled': False, 'comment': '',
                })
            else:
                items.append({'type': 'comment', 'text': line})
            continue
        pkg_id, inline = _split_inline_comment(stripped)
        if pkg_id:
            pid, pver = _split_version(pkg_id)
            items.append({
                'type': 'pkg', 'text': line,
                'id': pid, 'version': pver, 'enabled': True, 'comment': inline,
            })
        else:
            items.append({'type': 'comment', 'text': line})
    return items


def render_package_lines(items):
    """把结构化行重新渲染成清单文本。"""
    out = []
    for it in items:
        t = it['type']
        if t == 'blank':
            out.append('')
        elif t == 'section':
            out.append(it.get('text', ''))
        elif t == 'comment':
            out.append(it.get('text', ''))
        elif t == 'pkg':
            pid = it.get('id', '')
            if it.get('version'):
                pid += '@' + it['version']
            if it.get('enabled'):
                line = pid
                if it.get('comment'):
                    line += ' # ' + it['comment']
                out.append(line)
            else:
                out.append('# ' + pid)
    return '\n'.join(out)


def read_list(name):
    path = LISTS.get(name)
    if not path or not os.path.isfile(path):
        return {'exists': False, 'path': path, 'raw': '', 'items': []}
    with open(path, 'rb') as f:
        data = f.read()
    for enc in ('utf-8-sig', 'utf-8', 'gbk'):
        try:
            raw = data.decode(enc)
            break
        except (UnicodeDecodeError, LookupError):
            continue
    else:
        raw = data.decode('utf-8', errors='replace')
    return {'exists': True, 'path': path, 'raw': raw, 'items': parse_package_lines(raw)}


def save_list(name, raw):
    path = LISTS.get(name)
    if not path:
        raise ValueError('unknown list: ' + name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8-sig', newline='\n') as f:
        f.write(raw)
    return path


def count_enabled(name):
    data = read_list(name)
    if not data['exists']:
        return {'enabled': 0, 'disabled': 0, 'total': 0}
    enabled = sum(1 for i in data['items'] if i['type'] == 'pkg' and i['enabled'])
    disabled = sum(1 for i in data['items'] if i['type'] == 'pkg' and not i['enabled'])
    return {'enabled': enabled, 'disabled': disabled, 'total': enabled + disabled}


# ---------------------------------------------------------------------------
# 系统配置（读写 Configure-System.ps1 的开关）
# ---------------------------------------------------------------------------
def get_system_config(use_cache=True):
    now = time.time()
    if use_cache and _CFG_CACHE['data'] and (now - _CFG_CACHE['ts']) < _CFG_CACHE_TTL:
        return _CFG_CACHE['data']

    cmd = build_ps_call(r'scripts\Configure-System.ps1', ['-DumpConfig'])
    code, out, _ = run_sync(cmd, timeout=30)
    if code != 0:
        return None
    text = out.strip()
    if not text:
        return None
    try:
        # stdout 可能混有尾部换行等，取第一个 { 到最后一个 }
        start = text.find('{')
        end = text.rfind('}')
        if start < 0 or end < start:
            return None
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None

    result = {
        'groups': data.get('groups', []),
        'items': data.get('items', []),
        'source': 'powershell',
    }
    with _LOCK:
        _CFG_CACHE['data'] = result
        _CFG_CACHE['ts'] = now
    return result


def save_system_config(items):
    """items: [{group, key, enabled}] -> 写入 config/system-config.json"""
    merged = {}
    for it in items:
        g = it.get('group', '')
        k = it.get('key', '')
        if g and k:
            merged['{0}.{1}'.format(g, k)] = bool(it.get('enabled'))
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(SYSTEM_CONFIG_JSON, 'w', encoding='utf-8') as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)
    with _LOCK:  # 使缓存失效
        _CFG_CACHE['data'] = None
    return merged


# ---------------------------------------------------------------------------
# 版本信息
# ---------------------------------------------------------------------------
def get_version():
    """读取 version.json（版本唯一事实源）。"""
    try:
        with open(VERSION_FILE, 'rb') as f:
            data = json.loads(f.read().decode('utf-8-sig'))
    except Exception:
        data = {}
    return {
        'name': data.get('name', '一键迁移工具'),
        'version': data.get('version', '0.0.0'),
        'previous_version': data.get('previous_version'),
        'release_date': data.get('release_date'),
        'summary': data.get('summary', ''),
        'repository': data.get('repository'),
        'update_url': data.get('update_url') or '',
    }


# ---------------------------------------------------------------------------
# 工具自更新（v1.2.0）
#   更新源 = version.json 的 update_url（或环境变量 ONECLICK_UPDATE_URL）。
#   远程 version.json 结构相同，另可带 exe_url 指向新 exe 下载地址。
# ---------------------------------------------------------------------------
def _ver_key(v):
    """把版本号字符串转成可比较的元组（取前 3 个数字段）。"""
    parts = re.findall(r'\d+', v or '0')
    nums = [int(x) for x in parts[:3]]
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums)


def get_update_source():
    """返回更新源 URL（环境变量优先，其次 version.json 的 update_url）。"""
    url = os.environ.get('ONECLICK_UPDATE_URL', '') or ''
    if not url:
        try:
            url = get_version()['update_url']
        except Exception:
            url = ''
    return (url or '').strip()


def check_update():
    """检测是否有新版本。返回 {current, latest, available, update_url, exe_url, error}。"""
    local = get_version()['version']
    src = get_update_source()
    if not src:
        return {'current': local, 'latest': None, 'available': False,
                'update_url': '', 'exe_url': '', 'error': '未配置更新源（version.json 的 update_url 字段）'}
    try:
        with urllib.request.urlopen(src, timeout=20) as resp:
            data = json.loads(resp.read().decode('utf-8-sig'))
        latest = str(data.get('version', '') or '')
        exe_url = str(data.get('exe_url', '') or '')
        available = bool(latest) and _ver_key(latest) > _ver_key(local)
        return {'current': local, 'latest': latest or None, 'available': available,
                'update_url': src, 'exe_url': exe_url, 'error': None}
    except Exception as exc:
        return {'current': local, 'latest': None, 'available': False,
                'update_url': src, 'exe_url': '', 'error': str(exc)}


def download_update():
    """下载新 exe 到项目根 _update_new.exe。返回 {'ok', 'path'?, 'size'?, 'error'?}。"""
    info = check_update()
    if info.get('error'):
        return {'ok': False, 'error': info['error']}
    exe_url = info.get('exe_url')
    if not exe_url:
        # 未显式给 exe_url：尝试从 update_url 同目录推导 exe 名
        base = info.get('update_url', '')
        if base.endswith('version.json'):
            exe_url = base[:-len('version.json')] + '一键迁移工具.exe'
        else:
            return {'ok': False, 'error': '远程版本信息缺少 exe_url 字段'}
    dest = os.path.join(PROJECT_ROOT, '_update_new.exe')
    try:
        with urllib.request.urlopen(exe_url, timeout=120) as resp, open(dest, 'wb') as f:
            shutil.copyfileobj(resp, f)
        return {'ok': True, 'path': dest, 'size': os.path.getsize(dest)}
    except Exception as exc:
        return {'ok': False, 'error': str(exc)}


def apply_update():
    """安排替换 exe：生成延迟批处理（拷贝新 exe → 重启），当前进程随后退出。"""
    new_exe = os.path.join(PROJECT_ROOT, '_update_new.exe')
    cur_exe = os.path.abspath(sys.executable if getattr(sys, 'frozen', False)
                              else os.path.join(PROJECT_ROOT, '一键迁移工具.exe'))
    if not os.path.isfile(new_exe):
        return {'ok': False, 'error': '没有已下载的新版本文件（请先执行下载更新）'}
    bat = os.path.join(PROJECT_ROOT, '_apply_update.bat')
    # 批处理必须用 GBK/ANSI 编码（含中文路径），utf-8 批处理会乱码
    lines = [
        '@echo off',
        'timeout /t 2 /nobreak >nul',
        'del /f /q "{0}" >nul 2>&1'.format(cur_exe),
        'copy /y "{0}" "{1}" >nul'.format(new_exe, cur_exe),
        'del /f /q "{0}" >nul 2>&1'.format(new_exe),
        'start "" "{0}"'.format(cur_exe),
        'del /f /q "%~f0" >nul 2>&1',
    ]
    try:
        with open(bat, 'w', encoding='gbk', errors='replace') as f:
            f.write('\r\n'.join(lines))
    except Exception as exc:
        return {'ok': False, 'error': '写入替换脚本失败：' + str(exc)}
    try:
        flags = _CREATE_NO_WINDOW
        if hasattr(subprocess, 'DETACHED_PROCESS'):
            flags |= subprocess.DETACHED_PROCESS
        subprocess.Popen(['cmd', '/c', bat], cwd=PROJECT_ROOT,
                         stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL,
                         close_fds=True,
                         creationflags=flags)
        return {'ok': True}
    except Exception as exc:
        return {'ok': False, 'error': '启动替换脚本失败：' + str(exc)}


# ---------------------------------------------------------------------------
# 环境状态
# ---------------------------------------------------------------------------
def get_state():
    _, wv, _ = run_sync(['winget', '--version'], timeout=20)
    _, dv, _ = run_sync(['docker', '--version'], timeout=15)
    _, pv, _ = run_sync(['pwsh', '--version'], timeout=15)

    log = tail_file(LOG_FILE, 5)
    cfg = _CFG_CACHE['data']
    cfg_enabled = None
    if cfg:
        cfg_enabled = sum(1 for i in cfg['items'] if i.get('enabled'))

    return {
        'admin': is_admin(),
        'version': get_version()['version'],
        'winget': wv.strip() or None,
        'docker': dv.strip() or None,
        'pwsh': pv.strip() or None,
        'port': PORT,
        'lists': {name: count_enabled(name) for name in ('winget', 'choco', 'exported')},
        'config': {'enabled': cfg_enabled, 'has_override': os.path.isfile(SYSTEM_CONFIG_JSON)},
        'log': {'exists': os.path.isfile(LOG_FILE),
                'size': os.path.getsize(LOG_FILE) if os.path.isfile(LOG_FILE) else 0,
                'last_lines': log},
    }


def compose_status():
    if not shutil.which('docker'):
        return {'available': False, 'containers': [], 'error': 'docker not found'}
    cmd = ['docker', 'compose', '-f', COMPOSE_FILE, 'ps', '--format', 'json']
    code, out, err = run_sync(cmd, timeout=30)
    containers = []
    if code == 0 and out.strip():
        for line in out.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, list):
                    containers.extend(obj)
                else:
                    containers.append(obj)
            except ValueError:
                continue
    return {'available': True, 'containers': containers,
            'exit_code': code, 'error': err.strip() or None}


_UPGRADE_LINE_RE = re.compile(
    r'^\s*(.+?)\s{2,}([A-Za-z0-9][A-Za-z0-9._+\-]*)\s{2,}(\S+)\s{2,}(\S+)\s{2,}(\S+)\s*$'
)


def parse_upgrade_table(text):
    """解析 winget upgrade 表格输出为 [{Id, Name, InstalledVersion, AvailableVersion, Source}]。

    winget upgrade 不支持 --format json，只能解析表格。
    表格结构（列：名称 | ID | 版本 | 可用 | 源），取最后一条分隔线之后的数据行，
    每行从右往左匹配：源/可用/版本/ID/名称。
    """
    updates = []
    lines = text.splitlines()
    data_start = 0
    for i, line in enumerate(lines):
        if line.strip() and set(line.strip()) <= set('- '):
            data_start = i + 1
    for line in lines[data_start:]:
        if not line.strip():
            continue
        m = _UPGRADE_LINE_RE.match(line)
        if not m:
            continue
        name, pkg_id, ver, avail, source = m.groups()
        if pkg_id in ('ID', 'Id') or '可用' in name or 'Available' in name:
            continue
        updates.append({
            'Id': pkg_id, 'Name': name.strip(),
            'InstalledVersion': ver, 'AvailableVersion': avail,
            'Source': source,
        })
    return updates


def check_upgrades():
    """检测本机 winget 可升级软件，返回 [{Id, Name, InstalledVersion, AvailableVersion, Source}]。

    winget upgrade 偶发返回空列表（源缓存/网络抖动），空结果自动重试。
    """
    if not shutil.which('winget'):
        return {'available': False, 'updates': [], 'error': 'winget not found'}
    cmd = ['winget', 'upgrade', '--accept-source-agreements', '--disable-interactivity']
    updates = []
    code, out, err = -1, '', ''
    for attempt in range(3):
        code, out, err = run_sync(cmd, timeout=90)
        if code == 0:
            updates = parse_upgrade_table(out)
            if updates:
                break
        time.sleep(1.0)
    return {'available': True, 'updates': updates,
            'exit_code': code, 'error': err.strip() or None}


# winget search 表格（名称 | ID | 版本 | 匹配 | 源），不支持 --format json
_SEARCH_LINE_RE = re.compile(
    r'^\s*(.+?)\s{2,}([A-Za-z0-9][A-Za-z0-9._+\-]*)\s{2,}(\S+)\s{2,}(.+?)\s{2,}(\S+)\s*$'
)


def search_packages(keyword, limit=30):
    """winget search 关键词，返回 {available, results, error}。

    results: [{Id, Name, Version, Source}]。表格解析，从右往左匹配列。
    """
    if not shutil.which('winget'):
        return {'available': False, 'results': [], 'error': 'winget not found'}
    kw = (keyword or '').strip()
    if not kw:
        return {'available': True, 'results': [], 'error': None}
    cmd = ['winget', 'search', kw,
           '--accept-source-agreements', '--disable-interactivity']
    code, out, err = run_sync(cmd, timeout=60)
    results = []
    if code == 0:
        lines = out.splitlines()
        data_start = 0
        for i, line in enumerate(lines):
            if line.strip() and set(line.strip()) <= set('- '):
                data_start = i + 1
        for line in lines[data_start:]:
            if not line.strip():
                continue
            m = _SEARCH_LINE_RE.match(line)
            if not m:
                continue
            name, pkg_id, ver, match_txt, source = m.groups()
            if pkg_id in ('ID', 'Id') or '名称' in name or 'Name' in name or '匹配' in name:
                continue
            results.append({'Id': pkg_id, 'Name': name.strip(),
                            'Version': ver, 'Source': source})
            if len(results) >= limit:
                break
    return {'available': True, 'results': results,
            'exit_code': code, 'error': None}


# ---------------------------------------------------------------------------
# HTTP 处理
# ---------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = 'OneClickMigrate/1.0'
    protocol_version = 'HTTP/1.1'

    # -- 小工具 ------------------------------------------------------------
    def _send(self, code, body=b'', ctype='application/json; charset=utf-8', extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode('utf-8')
        elif isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, obj)

    def _fail(self, code, msg):
        self._json(code, {'error': msg})

    def _read_body(self):
        length = int(self.headers.get('Content-Length', 0) or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode('utf-8')) or {}
        except ValueError:
            return {}

    def log_message(self, fmt, *args):  # 静默访问日志
        return

    # -- 路由 --------------------------------------------------------------
    def _route(self, method):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        # 静态资源
        if method == 'GET' and (path == '/' or path.startswith('/static/') or path == '/index.html'):
            self._serve_static(path)
            return

        # API
        if not path.startswith('/api/'):
            self._fail(404, 'not found')
            return
        api = path[len('/api/'):].rstrip('/')

        try:
            if method == 'GET':
                self._do_get(api, query)
            elif method == 'POST':
                self._do_post(api, query, self._read_body())
            elif method == 'PUT':
                self._do_put(api, query, self._read_body())
            else:
                self._fail(405, 'method not allowed')
        except Exception as exc:  # pragma: no cover
            self._fail(500, 'internal error: ' + str(exc))

    def _serve_static(self, path):
        if path == '/' or path == '/index.html':
            rel = 'index.html'
        else:
            rel = path.lstrip('/')
        full = os.path.normpath(os.path.join(STATIC_DIR, rel))
        if not full.startswith(os.path.normpath(STATIC_DIR)) or not os.path.isfile(full):
            self._fail(404, 'not found')
            return
        ext = os.path.splitext(full)[1].lower()
        ctype = {
            '.html': 'text/html; charset=utf-8',
            '.css': 'text/css; charset=utf-8',
            '.js': 'application/javascript; charset=utf-8',
            '.svg': 'image/svg+xml',
            '.png': 'image/png',
            '.ico': 'image/x-icon',
        }.get(ext, 'application/octet-stream')
        with open(full, 'rb') as f:
            body = f.read()
        self._send(200, body, ctype, {'Cache-Control': 'no-cache'})

    # -- GET ---------------------------------------------------------------
    def _do_get(self, api, query):
        if api == 'state':
            self._json(200, get_state())

        elif api == 'version':
            self._json(200, get_version())

        elif api == 'packages':
            name = (query.get('list') or ['winget'])[0]
            self._json(200, read_list(name))

        elif api == 'system-config':
            data = get_system_config()
            if data is None:
                self._fail(500, 'failed to read system config from Configure-System.ps1')
            else:
                self._json(200, data)

        elif api == 'runs':
            self._json(200, {'runs': list_runs()})

        elif api.startswith('runs/'):
            rid = api[len('runs/'):]
            if not rid:
                self._fail(400, 'missing run id')
                return
            offset = int(query.get('offset', ['0'])[0] or 0)
            with _LOCK:
                run = _RUNS.get(rid)
            if not run:
                self._fail(404, 'run not found')
                return
            lines = run['lines']
            delta = lines[offset:]
            self._json(200, {
                'id': run['id'], 'kind': run['kind'],
                'status': run['status'], 'exit_code': run['exit_code'],
                'delta': delta, 'newOffset': len(lines),
                'started': run['started'], 'finished': run['finished'],
                'error': run['error'],
            })

        elif api == 'compose/status':
            self._json(200, compose_status())

        elif api == 'upgrades':
            self._json(200, check_upgrades())

        elif api == 'log':
            n = int(query.get('lines', ['300'])[0] or 300)
            self._json(200, {'lines': tail_file(LOG_FILE, n), 'path': LOG_FILE})

        elif api == 'search':
            q = (query.get('q') or [''])[0]
            self._json(200, search_packages(q))

        elif api == 'update/check':
            self._json(200, check_update())

        else:
            self._fail(404, 'unknown api: ' + api)

    # -- POST --------------------------------------------------------------
    def _do_post(self, api, query, body):
        if api == 'run':
            kind = body.get('kind', 'setup')
            payload = body
            run = start_run(kind, payload)
            self._json(200, {'runId': run['id'], 'status': run['status']})

        elif api == 'export':
            run = start_run('export', body)
            self._json(200, {'runId': run['id'], 'status': run['status']})

        elif api == 'compose/up' or api == 'compose/down' or api == 'compose/pull':
            action = api.split('/')[1]
            run = start_run('compose', {'action': action})
            self._json(200, {'runId': run['id'], 'status': run['status']})

        elif api == 'system-config/reset':
            if os.path.isfile(SYSTEM_CONFIG_JSON):
                os.remove(SYSTEM_CONFIG_JSON)
            with _LOCK:
                _CFG_CACHE['data'] = None
            self._json(200, {'ok': True})

        elif api == 'update/download':
            self._json(200, download_update())

        elif api == 'update/apply':
            self._json(200, apply_update())

        else:
            self._fail(404, 'unknown api: ' + api)

    # -- PUT ---------------------------------------------------------------
    def _do_put(self, api, query, body):
        if api == 'packages':
            name = (query.get('list') or ['winget'])[0]
            raw = body.get('raw')
            if raw is None or not isinstance(raw, str):
                self._fail(400, 'missing raw')
                return
            if not raw.strip():
                self._fail(400, 'list cannot be empty')
                return
            path = save_list(name, raw)
            self._json(200, {'ok': True, 'path': path})

        elif api == 'system-config':
            items = body.get('items')
            if not isinstance(items, list):
                self._fail(400, 'missing items')
                return
            merged = save_system_config(items)
            self._json(200, {'ok': True, 'saved': merged})

        else:
            self._fail(404, 'unknown api: ' + api)

    # -- 统一入口 ----------------------------------------------------------
    def do_GET(self):
        self._route('GET')

    def do_POST(self):
        self._route('POST')

    def do_PUT(self):
        self._route('PUT')


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------
def _open_browser_soon(url, delay=1.2):
    """延迟一小段时间打开浏览器，等服务端口就绪。"""
    def _open():
        try:
            webbrowser.open(url)
        except Exception:
            pass
    threading.Timer(delay, _open).start()


def main():
    # 控制台强制 UTF-8（exe 在 GBK 控制台下中文输出不崩）
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass

    no_browser = '--no-browser' in sys.argv
    port_flag = '--port'

    global PORT
    if port_flag in sys.argv:
        i = sys.argv.index(port_flag)
        if i + 1 < len(sys.argv):
            try:
                PORT = int(sys.argv[i + 1])
            except ValueError:
                pass
    if PORT < 0 or PORT > 65535:
        PORT = 8787

    if not os.path.isfile(os.path.join(PROJECT_ROOT, 'setup.ps1')):
        print('ERROR: project root not detected.')
        print('  exe 需与 setup.ps1、config、scripts、compose 放在同一目录下。')
        if not no_browser:
            input('按回车键退出...')
        sys.exit(1)

    httpd = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    url = 'http://127.0.0.1:{0}'.format(PORT)
    print('=' * 56)
    print('  一键迁移工具 - Web 控制面板')
    print('  ' + url)
    print('  按 Ctrl+C 停止服务')
    print('=' * 56)
    if not no_browser:
        _open_browser_soon(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print('\nStopped.')


if __name__ == '__main__':
    main()
