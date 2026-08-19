#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一键迁移工具 - 原生桌面窗口（tkinter）
=====================================
双击 exe 即弹出独立应用窗口，无需命令行、无需浏览器。
界面全部调用 web/server.py 中的脚本引擎函数（winget / choco / docker / 系统配置）。

打包（--noconsole，无命令行窗口）:
    python -m PyInstaller --onefile --noconsole --name "一键迁移工具" web/gui.py

源码运行:
    python web/gui.py
"""

import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox

import server

APP_TITLE = '一键迁移工具'
ROOT = server.PROJECT_ROOT

# ---------- 配色 ----------
BG      = '#12141c'
BG2     = '#1a1e2a'
CARD    = '#20242f'
BORDER  = '#2a3045'
TEXT    = '#e6e9f2'
DIM     = '#9aa3bd'
FAINT   = '#5d6880'
ACCENT  = '#6366f1'
OK      = '#34d399'
ERR     = '#f87171'
WARN    = '#fbbf24'
SKY     = '#38bdf8'
LOG_BG  = '#0b0d12'

FONT    = 'Microsoft YaHei UI'
MONO    = 'Cascadia Mono'
FS      = 10


# ---------- 日志着色辅助 ----------
def classify(line):
    t = line.strip()
    if t.startswith(('[Ok]', '[Step]', '[Warn]', '[Error]', '[Info]', '[Run]', '[Skip]')):
        if '[Ok]' in t or '[Step]' in t:
            return 'ok'
        if '[Warn]' in t:
            return 'warn'
        if '[Error]' in t:
            return 'err'
        return 'dim'
    if t.startswith(('成功', '完成', '已安装', '✓', '✔', '✅')):
        return 'ok'
    if t.startswith(('失败', '错误', '✗', '❌', 'ERROR')):
        return 'err'
    if t.startswith(('警告', '⚠', 'WARN')):
        return 'warn'
    return ''


class LogView(tk.Text):
    """带着色的日志输出控件。"""
    def __init__(self, master, **kw):
        kw.setdefault('bg', LOG_BG)
        kw.setdefault('fg', TEXT)
        kw.setdefault('insertbackground', TEXT)
        kw.setdefault('relief', 'flat')
        kw.setdefault('font', (MONO, 9))
        kw.setdefault('wrap', 'word')
        kw.setdefault('state', 'disabled')
        super().__init__(master, **kw)
        self.tag_configure('ok',   foreground=OK)
        self.tag_configure('err',  foreground=ERR)
        self.tag_configure('warn', foreground=WARN)
        self.tag_configure('cmd',  foreground=SKY)
        self.tag_configure('dim',  foreground=FAINT)

    def write(self, text, tag=None):
        self.configure(state='normal')
        self.insert('end', text, tag or '')
        self.see('end')
        self.configure(state='disabled')

    def write_lines(self, lines):
        for ln in lines:
            self.write(ln.rstrip('\n') + '\n', classify(ln))


def make_scrollable_frame(parent):
    """返回 (container, canvas, inner_frame)。container 内放 canvas + 滚动条。"""
    container = tk.Frame(parent, bg=BG)
    canvas = tk.Canvas(container, bg=BG, highlightthickness=0, bd=0)
    sb = ttk.Scrollbar(container, orient='vertical', command=canvas.yview)
    inner = tk.Frame(canvas, bg=BG)
    inner.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.create_window((0, 0), window=inner, anchor='nw')
    canvas.configure(yscrollcommand=sb.set)
    canvas.pack(side='left', fill='both', expand=True)
    sb.pack(side='right', fill='y')
    # 鼠标滚轮
    def _wheel(ev):
        canvas.yview_scroll(int(-1 * (ev.delta / 120)), 'units')
    canvas.bind_all('<MouseWheel>', _wheel)
    # 绑定 canvas 宽度变化
    def _sync(ev):
        canvas.itemconfigure('all', width=ev.width)
    canvas.bind('<Configure>', _sync)
    return container, canvas, inner


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        try:
            ver = server.get_version()['version']
        except Exception:
            ver = '0.0.0'
        self._app_version = ver
        self.title('{0} v{1}'.format(APP_TITLE, ver))
        self.geometry('1080x720')
        self.minsize(900, 620)
        self.configure(bg=BG)

        _dbg('App: tk created, before style')
        self._style_setup()
        _dbg('App: style done')
        self._build_layout()
        self._active_run = None      # (kind, run_id, log_view)
        self._last_off = 0
        # 后台线程 → 主线程的安全通道（tkinter 非线程安全，禁止跨线程 after）。
        # 必须在 _load_all 启动后台线程之前初始化。
        self._ui_q = queue.Queue()
        _dbg('App: layout built, before load_all')
        self._load_all()
        _dbg('App: load_all done')

        # 定时轮询：运行任务 + 环境状态 + UI 队列
        self._poll_interval = 400
        self.after(200, self._poll)
        self.after(200, self._poll_ui_q)
        self.protocol('WM_DELETE_WINDOW', self._on_close)
        _dbg('App: init complete, state=%s' % self.state())

        # 自动验收模式（打包测试用）：启动一个 DryRun 任务并等待完成
        if os.environ.get('ONECLICK_AUTOTEST') == '1':
            self.after(300, self._autotest)

    def _autotest(self):
        _dbg('autotest: starting DryRun setup')
        opts = {'dryRun': True, 'skipChoco': True}
        if os.environ.get('ONECLICK_AUTOTEST_MIGRATE') == '1':
            # 验收变体：用迁移清单安装（仅测试钩子）
            opts['onlyPackages'] = True
            exported = os.path.join(server.CONFIG_DIR, 'winget-packages.exported.txt')
            if os.path.isfile(exported):
                opts['listFile'] = exported
            _dbg('autotest: migrate-list variant, listFile=%s' % opts.get('listFile'))

        # 追加验证：升级检测 + 自更新检测在 windowed exe 下不挂起
        def _check_upgrades():
            try:
                st = server.check_upgrades()
                _dbg('autotest: upgrades=%d exit=%s'
                     % (len(st.get('updates', [])), st.get('exit_code')))
            except Exception as e:
                _dbg('autotest: upgrade check error=%s' % e)
            try:
                ui = server.check_update()
                _dbg('autotest: update-check err=%r avail=%s'
                     % (ui.get('error'), ui.get('available')))
            except Exception as e:
                _dbg('autotest: update-check error=%s' % e)
        threading.Thread(target=_check_upgrades, daemon=True).start()

        run = server.start_run('setup', {'options': opts})

        def poll():
            snap = server.get_run(run['id'])
            if snap and snap['status'] != 'running':
                _dbg('autotest: DONE status=%s exit=%s lines=%d'
                     % (snap['status'], snap['exit_code'], len(snap['lines'])))
                self.destroy()
                return
            self.after(400, poll)
        self.after(400, poll)

    # ---------- 样式 ----------
    def _style_setup(self):
        style = ttk.Style(self)
        try:
            style.theme_use('clam')
        except Exception:
            pass
        style.configure('.', background=BG, foreground=TEXT, font=(FONT, FS))
        style.configure('TFrame', background=BG)
        style.configure('Card.TFrame', background=BG2)
        style.configure('TLabel', background=BG, foreground=TEXT)
        style.configure('Dim.TLabel', background=BG, foreground=DIM)
        style.configure('Card.TLabel', background=BG2, foreground=TEXT)
        style.configure('Title.TLabel', background=BG, foreground=TEXT, font=(FONT, 16, 'bold'))
        style.configure('H.TLabel', background=BG2, foreground=TEXT, font=(FONT, 11, 'bold'))
        style.configure('Accent.TLabel', background=BG, foreground=ACCENT, font=(FONT, 10, 'bold'))
        style.configure('Small.TLabel', background=BG, foreground=FAINT, font=(FONT, 9))
        style.configure('TCheckbutton', background=BG, foreground=TEXT, font=(FONT, FS))
        style.map('TCheckbutton', background=[('active', BG2)])
        style.configure('TRadiobutton', background=BG, foreground=TEXT, font=(FONT, FS))
        style.map('TRadiobutton', background=[('active', BG2)])
        style.configure('Treeview', background=BG2, fieldbackground=BG2, foreground=TEXT,
                        bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER, font=(FONT, 9))
        style.configure('Treeview.Heading', background=CARD, foreground=TEXT,
                        font=(FONT, 9, 'bold'), relief='flat')
        style.map('Treeview', background=[('selected', ACCENT)], foreground=[('selected', '#ffffff')])
        style.configure('TScrollbar', background=CARD, troughcolor=BG, arrowcolor=TEXT)
        # 导航按钮样式（用 ttk 的 Toolbutton 系列）
        style.configure('Nav.Toolbutton', background=BG, foreground=DIM,
                        font=(FONT, 10, 'bold'), borderwidth=0, padding=(14, 10))
        style.map('Nav.Toolbutton',
                  background=[('active', BG2), ('pressed', BG2)],
                  foreground=[('active', TEXT)])
        style.configure('NavSel.Toolbutton', background=CARD, foreground=ACCENT,
                        font=(FONT, 10, 'bold'), borderwidth=0, padding=(14, 10))

    # ---------- 布局 ----------
    def _build_layout(self):
        # 左侧导航
        nav = tk.Frame(self, bg=BG2, width=150)
        nav.pack(side='left', fill='y')
        nav.pack_propagate(False)

        tk.Label(nav, text='🚀 一键迁移', bg=BG2, fg=TEXT, font=(FONT, 13, 'bold'),
                 anchor='w', padx=16, pady=16).pack(fill='x')

        self._nav_btns = {}
        for key, label in [
            ('migrate',  '🚀  一键迁移'),
            ('packages', '📦  软件清单'),
            ('install',  '⚡  一键安装'),
            ('upgrade',  '🔄  软件升级'),
            ('config',   '🛠   系统配置'),
            ('docker',   '🐳  Docker 服务'),
            ('export',   '📤  导出清单'),
            ('log',      '📜  运行日志'),
        ]:
            b = ttk.Button(nav, text=label, style='Nav.Toolbutton',
                           command=lambda k=key: self._switch(k))
            b.pack(fill='x')
            self._nav_btns[key] = b

        # 底部状态区
        tk.Button(nav, text='ℹ️  关于 / 版本', bg=BG2, fg=DIM, relief='flat',
                  activebackground=CARD, activeforeground=TEXT, font=(FONT, 9),
                  anchor='w', padx=10, pady=6,
                  command=self._show_about).pack(side='bottom', fill='x')
        self.status_var = tk.StringVar(value='初始化…')
        tk.Label(nav, textvariable=self.status_var, bg=BG2, fg=DIM, font=(FONT, 8),
                 wraplength=130, justify='left', padx=10, pady=10).pack(side='bottom', fill='x')

        # 右侧内容区
        self.content = tk.Frame(self, bg=BG)
        self.content.pack(side='left', fill='both', expand=True)

        self.pages = {}
        for key in ('migrate', 'packages', 'install', 'upgrade', 'config', 'docker', 'export', 'log'):
            pg = tk.Frame(self.content, bg=BG)
            self.pages[key] = pg
            pg.pack(fill='both', expand=True)

        self._build_migrate_page(self.pages['migrate'])
        self._build_packages_page(self.pages['packages'])
        self._build_install_page(self.pages['install'])
        self._build_upgrade_page(self.pages['upgrade'])
        self._build_config_page(self.pages['config'])
        self._build_docker_page(self.pages['docker'])
        self._build_export_page(self.pages['export'])
        self._build_log_page(self.pages['log'])

        self._switch('migrate')

    def _switch(self, key):
        for k, pg in self.pages.items():
            pg.pack_forget()
        self.pages[key].pack(fill='both', expand=True)
        for k, b in self._nav_btns.items():
            b.configure(style='NavSel.Toolbutton' if k == key else 'Nav.Toolbutton')

    # ---------- 数据加载 ----------
    def _load_all(self):
        threading.Thread(target=self._load_state_bg, daemon=True).start()
        threading.Thread(target=self._load_upgrades_bg, daemon=True).start()
        self._load_packages()
        self._load_config()
        self._load_docker()
        self._load_file_log()

    def _poll_ui_q(self):
        """把后台线程通过 _ui_q 回传的 UI 更新在主线程执行。"""
        try:
            while True:
                fn = self._ui_q.get_nowait()
                try:
                    fn()
                except Exception:
                    pass
        except queue.Empty:
            pass
        self.after(200, self._poll_ui_q)

    def _load_state_bg(self):
        try:
            s = server.get_state()
            parts = []
            parts.append('v' + (s.get('version') or self._app_version or '0.0.0'))
            parts.append('管理员' if s['admin'] else '非管理员')
            parts.append('winget ' + (s['winget'] or '缺失'))
            parts.append('docker ' + ('已装' if s['docker'] else '未装'))
            parts.append('pwsh ' + ('已装' if s['pwsh'] else '缺失'))
            text = '  |  '.join(parts)
        except Exception:
            text = None
        if text is not None:
            self._ui_q.put(lambda: self.status_var.set(text))

    # ---------- 页面：一键迁移（默认首页） ----------
    def _build_migrate_page(self, page):
        head = tk.Frame(page, bg=BG)
        head.pack(fill='x', padx=18, pady=(16, 4))
        tk.Label(head, text='一键迁移当前电脑软件', bg=BG, fg=TEXT,
                 font=(FONT, 15, 'bold')).pack(side='left')
        self.migrate_state_var = tk.StringVar(value='')
        tk.Label(head, textvariable=self.migrate_state_var, bg=BG, fg=DIM,
                 font=(FONT, 9)).pack(side='left', padx=12)
        tk.Label(page, text='旧电脑导出已装软件清单 → 拷到新电脑 → 从网络自动下载安装',
                 bg=BG, fg=DIM, font=(FONT, 9)).pack(anchor='w', padx=18, pady=(0, 10))

        mid = tk.Frame(page, bg=BG)
        mid.pack(fill='both', expand=True, padx=18, pady=(0, 14))

        # ---- 第 1 步：旧电脑导出 ----
        left = tk.Frame(mid, bg=BG2, bd=1, highlightthickness=1, highlightbackground=BORDER)
        left.pack(side='left', fill='both', expand=True)
        tk.Label(left, text='第 1 步 · 在旧电脑导出', bg=BG2, fg=TEXT,
                 font=(FONT, 12, 'bold')).pack(anchor='w', padx=16, pady=(14, 4))
        tk.Label(left, text='扫描本机所有已装 winget 软件，生成迁移清单。',
                 bg=BG2, fg=DIM, font=(FONT, 9), justify='left',
                 wraplength=280, anchor='w').pack(anchor='w', padx=16)
        tk.Label(left, text='导出后把整个工具文件夹拷到新电脑即可继续。',
                 bg=BG2, fg=DIM, font=(FONT, 9), justify='left',
                 wraplength=280, anchor='w').pack(anchor='w', padx=16, pady=(0, 10))

        self.migrate_no_exclude_var = tk.BooleanVar(value=False)
        tk.Checkbutton(left, text='不过滤运行时依赖（默认排除）',
                       variable=self.migrate_no_exclude_var, bg=BG2, fg=TEXT,
                       selectcolor=BG2, activebackground=BG2, activeforeground=TEXT,
                       font=(FONT, FS)).pack(anchor='w', padx=16, pady=(0, 8))
        tk.Button(left, text='📤 导出本机已装软件', bg=ACCENT, fg='#ffffff', relief='flat',
                  activebackground='#5254cc', activeforeground='#ffffff',
                  font=(FONT, 11, 'bold'), padx=14, pady=8,
                  command=self._start_migrate_export).pack(fill='x', padx=16, pady=(0, 12))

        self.migrate_export_log = LogView(left, height=12)
        self.migrate_export_log.pack(fill='both', expand=True, padx=16, pady=(0, 16))
        self.migrate_export_log.write('点击「导出本机已装软件」扫描当前电脑。\n')

        # ---- 第 2 步：新电脑安装 ----
        right = tk.Frame(mid, bg=BG2, bd=1, highlightthickness=1, highlightbackground=BORDER)
        right.pack(side='left', fill='both', expand=True, padx=(14, 0))
        tk.Label(right, text='第 2 步 · 在新电脑安装', bg=BG2, fg=TEXT,
                 font=(FONT, 12, 'bold')).pack(anchor='w', padx=16, pady=(14, 4))
        tk.Label(right, text='从网络自动下载并安装清单中的软件（winget 官方源）。',
                 bg=BG2, fg=DIM, font=(FONT, 9), justify='left',
                 wraplength=280, anchor='w').pack(anchor='w', padx=16)
        tk.Label(right, text='需要管理员权限，建议以管理员身份运行本工具。',
                 bg=BG2, fg=DIM, font=(FONT, 9), justify='left',
                 wraplength=280, anchor='w').pack(anchor='w', padx=16, pady=(0, 10))

        tk.Label(right, text='安装清单来源', bg=BG2, fg=DIM,
                 font=(FONT, 9)).pack(anchor='w', padx=16)
        self.migrate_list_var = tk.StringVar(value='exported')
        for val, label in [('exported', '迁移清单（本机导出的软件）'),
                           ('preset', '预设清单（内置常用软件）')]:
            tk.Radiobutton(right, text=label, value=val, variable=self.migrate_list_var,
                           bg=BG2, fg=TEXT, selectcolor=BG2, activebackground=BG2,
                           activeforeground=TEXT, font=(FONT, FS),
                           command=self._load_migrate_cards).pack(anchor='w', padx=20, pady=1)

        self.migrate_dry_var = tk.BooleanVar(value=False)
        tk.Checkbutton(right, text='演练模式（先看范围不真装）', variable=self.migrate_dry_var,
                       bg=BG2, fg=TEXT, selectcolor=BG2, activebackground=BG2,
                       activeforeground=TEXT, font=(FONT, FS)).pack(anchor='w', padx=16, pady=(8, 2))
        self.migrate_skip_choco_var = tk.BooleanVar(value=True)
        tk.Checkbutton(right, text='跳过 Chocolatey 扩展', variable=self.migrate_skip_choco_var,
                       bg=BG2, fg=TEXT, selectcolor=BG2, activebackground=BG2,
                       activeforeground=TEXT, font=(FONT, FS)).pack(anchor='w', padx=16)

        tk.Button(right, text='⚡ 从网络下载安装（只装勾选的软件）', bg=OK, fg='#ffffff',
                  relief='flat', activebackground='#23b585', activeforeground='#ffffff',
                  font=(FONT, 11, 'bold'), padx=14, pady=8,
                  command=self._start_migrate_setup).pack(fill='x', padx=16, pady=(12, 6))

        # ---- 迁移清单卡片区：卡片形式列出清单软件，可勾选/取消（v1.3.0）----
        sel_bar = tk.Frame(right, bg=BG2)
        sel_bar.pack(fill='x', padx=16)
        self.migrate_sel_var = tk.StringVar(value='')
        tk.Label(sel_bar, textvariable=self.migrate_sel_var, bg=BG2, fg=ACCENT,
                 font=(FONT, 9, 'bold')).pack(side='left')
        tk.Button(sel_bar, text='全选', bg=CARD, fg=TEXT, relief='flat',
                  activebackground=BG2, activeforeground=TEXT, font=(FONT, 8),
                  command=lambda: self._migrate_select_all(True)).pack(side='right', padx=(4, 0))
        tk.Button(sel_bar, text='全不选', bg=CARD, fg=TEXT, relief='flat',
                  activebackground=BG2, activeforeground=TEXT, font=(FONT, 8),
                  command=lambda: self._migrate_select_all(False)).pack(side='right', padx=(4, 0))
        tk.Button(sel_bar, text='↻ 刷新', bg=CARD, fg=TEXT, relief='flat',
                  activebackground=BG2, activeforeground=TEXT, font=(FONT, 8),
                  command=self._load_migrate_cards).pack(side='right')

        self.migrate_card_container, self.migrate_card_canvas, self.migrate_card_inner = make_scrollable_frame(right)
        self.migrate_card_container.configure(height=168)
        self.migrate_card_container.pack(fill='x', padx=16, pady=(2, 6))

        self.migrate_install_log = LogView(right, height=9)
        self.migrate_install_log.pack(fill='both', expand=True, padx=16, pady=(0, 14))
        self.migrate_install_log.write('点击「从网络下载安装」开始，实时显示进度。\n')

        self._load_migrate_cards()
        self._refresh_migrate_state()

    def _refresh_migrate_state(self):
        try:
            cnt = server.count_enabled('exported')
            n = cnt['total']
        except Exception:
            n = 0
        if n:
            self.migrate_state_var.set('· 迁移清单 %d 项' % n)
        else:
            self.migrate_state_var.set('· 尚未导出，请先执行第 1 步')

    # ---------- 迁移清单卡片（v1.3.0：卡片列出 + 手动勾选/取消） ----------
    def _load_migrate_cards(self):
        list_name = 'exported' if self.migrate_list_var.get() == 'exported' else 'winget'
        try:
            data = server.read_list(list_name)
        except Exception:
            data = {'items': []}
        self._migrate_card_items = [it for it in data.get('items', [])
                                    if it['type'] == 'pkg']
        self._migrate_card_vars = {}
        self._render_migrate_cards()

    def _render_migrate_cards(self):
        for w in self.migrate_card_inner.winfo_children():
            w.destroy()
        items = getattr(self, '_migrate_card_items', [])
        if not items:
            tk.Label(self.migrate_card_inner, text='（清单为空：请先在第 1 步导出，\n或切换到预设清单）',
                     bg=BG, fg=DIM, font=(FONT, 9), justify='left').pack(pady=10)
            self.migrate_sel_var.set('已选 0/0')
            return
        for it in items:
            var = tk.BooleanVar(value=bool(it.get('enabled', True)))
            self._migrate_card_vars[it['id']] = var
            row = tk.Frame(self.migrate_card_inner, bg=BG2, bd=1,
                           highlightthickness=1, highlightbackground=BORDER)
            row.pack(fill='x', pady=1)
            tk.Checkbutton(row, variable=var, bg=BG2, fg=TEXT, selectcolor=BG2,
                           activebackground=BG2, activeforeground=TEXT,
                           font=(FONT, 9), relief='flat', anchor='w',
                           command=self._migrate_sel_changed).pack(side='left', padx=(6, 2))
            disp = it['id']
            if it.get('version'):
                disp += '@' + it['version']
            tk.Label(row, text=disp, bg=BG2, fg=TEXT, font=(MONO, 9, 'bold'),
                     anchor='w').pack(side='left')
        self._migrate_sel_changed()

    def _migrate_select_all(self, on):
        for v in self._migrate_card_vars.values():
            v.set(on)
        self._migrate_sel_changed()

    def _migrate_sel_changed(self):
        n_sel = sum(1 for v in self._migrate_card_vars.values() if v.get())
        n_tot = len(self._migrate_card_vars)
        self.migrate_sel_var.set('已选 %d/%d · 仅安装勾选项' % (n_sel, n_tot))

    def _migrate_selected_listfile(self):
        """按卡片勾选状态生成安装清单路径：
        全选 -> 直接使用原清单；部分选择 -> 生成临时清单；未选择 -> None。
        """
        items = getattr(self, '_migrate_card_items', [])
        if not items:
            return None
        list_name = 'exported' if self.migrate_list_var.get() == 'exported' else 'winget'
        vars_map = getattr(self, '_migrate_card_vars', {})
        selected = [it for it in items if vars_map.get(it['id']) and vars_map[it['id']].get()]
        if not selected:
            return None
        if len(selected) == len(items):
            return server.LISTS[list_name]
        lines = []
        for it in selected:
            line = it['id']
            if it.get('version'):
                line += '@' + it['version']
            if it.get('comment'):
                line += ' # ' + it['comment']
            lines.append(line)
        tmp = os.path.join(server.CONFIG_DIR, '_migrate_selection.txt')
        with open(tmp, 'w', encoding='utf-8-sig', newline='\n') as f:
            f.write('\n'.join(lines))
        return tmp

    def _start_migrate_export(self):
        opts = {'noExclude': self.migrate_no_exclude_var.get()}
        try:
            run = server.start_run('export', {'options': opts})
        except Exception as e:
            messagebox.showerror(APP_TITLE, '启动失败：%s' % e)
            return
        self.migrate_export_log.write('\n▶ 正在扫描并导出本机已装软件…\n')
        self._attach_run('export', run['id'], self.migrate_export_log)

    def _start_migrate_setup(self):
        list_file = self._migrate_selected_listfile()
        if not list_file:
            messagebox.showwarning(APP_TITLE, '请至少勾选一个要安装的软件。\n'
                                   '（在第 2 步的清单卡片中勾选，或点「全选」）')
            return
        opts = {'dryRun': self.migrate_dry_var.get(),
                'skipChoco': self.migrate_skip_choco_var.get(),
                'onlyPackages': True,
                'listFile': list_file}
        try:
            run = server.start_run('setup', {'options': opts})
        except Exception as e:
            messagebox.showerror(APP_TITLE, '启动失败：%s' % e)
            return
        self.migrate_install_log.write('\n▶ 任务已启动（%s）…\n' % run['id'])
        self._attach_run('setup', run['id'], self.migrate_install_log)

    # ---------- 页面：软件清单 ----------
    def _build_packages_page(self, page):
        head = tk.Frame(page, bg=BG)
        head.pack(fill='x', padx=18, pady=(16, 6))
        tk.Label(head, text='软件清单', bg=BG, fg=TEXT, font=(FONT, 15, 'bold')).pack(side='left')
        self.pkg_count_var = tk.StringVar(value='')
        tk.Label(head, textvariable=self.pkg_count_var, bg=BG, fg=DIM,
                 font=(FONT, 9)).pack(side='left', padx=12)

        # 清单切换
        self.list_var = tk.StringVar(value='winget')
        for val, label in [('winget', '主清单'), ('choco', 'Chocolatey'), ('exported', '导出清单')]:
            tk.Radiobutton(head, text=label, value=val, variable=self.list_var,
                           bg=BG, fg=DIM, selectcolor=BG, activebackground=BG,
                           activeforeground=TEXT, font=(FONT, FS),
                           command=self._load_packages).pack(side='left', padx=4)

        tk.Button(head, text='↻ 重新加载', bg=CARD, fg=TEXT, relief='flat',
                  activebackground=BG2, activeforeground=TEXT, font=(FONT, FS),
                  command=self._load_packages).pack(side='right')

        # 搜索区（winget search，v1.2.0）
        sbar = tk.Frame(page, bg=BG)
        sbar.pack(fill='x', padx=18, pady=(0, 4))
        tk.Label(sbar, text='🔍 搜索软件', bg=BG, fg=DIM,
                 font=(FONT, 9)).pack(side='left')
        self.search_var = tk.StringVar()
        tk.Entry(sbar, textvariable=self.search_var, bg=LOG_BG, fg=TEXT,
                 insertbackground=TEXT, relief='flat', font=(FONT, FS),
                 width=26).pack(side='left', padx=8)
        tk.Button(sbar, text='搜索', bg=CARD, fg=TEXT, relief='flat',
                  activebackground=BG2, activeforeground=TEXT, font=(FONT, FS),
                  command=self._do_search).pack(side='left')
        tk.Button(sbar, text='＋ 添加选中到清单', bg=ACCENT, fg='#ffffff', relief='flat',
                  activebackground='#5254cc', activeforeground='#ffffff',
                  font=(FONT, FS, 'bold'), command=self._add_searched).pack(side='left', padx=8)
        tk.Label(sbar, text='在 winget 官方源搜索可安装软件，选中后加入清单（可多选）',
                 bg=BG, fg=FAINT, font=(FONT, 8)).pack(side='left', padx=6)

        # 搜索结果（默认隐藏，搜索后显示）
        self.search_frame = tk.Frame(page, bg=BG2, bd=1, highlightthickness=1,
                                     highlightbackground=BORDER)
        self.search_tree = ttk.Treeview(self.search_frame, columns=('id', 'name', 'ver', 'src'),
                                        show='headings', height=5, selectmode='extended')
        for cid, title, width in [('id', '包 ID', 230), ('name', '名称', 220),
                                  ('ver', '版本', 100), ('src', '源', 80)]:
            self.search_tree.heading(cid, text=title)
            self.search_tree.column(cid, width=width, anchor='w')
        self.search_tree.pack(fill='both', expand=True, padx=8, pady=(8, 2))
        self.search_state_var = tk.StringVar(value='')
        tk.Label(self.search_frame, textvariable=self.search_state_var, bg=BG2, fg=DIM,
                 font=(FONT, 8)).pack(anchor='w', padx=10, pady=(0, 6))

        # 卡片视图（滚动）
        self.pkg_container, self.pkg_canvas, self.pkg_inner = make_scrollable_frame(page)
        self.pkg_container.pack(fill='both', expand=True, padx=18, pady=6)

        # 文本编辑视图（隐藏）
        self.pkg_editor = tk.Text(page, bg=LOG_BG, fg=TEXT, insertbackground=TEXT,
                                  font=(MONO, 9), relief='flat', wrap='none',
                                  padx=10, pady=10)
        self.pkg_editor_scroll = ttk.Scrollbar(page, orient='vertical',
                                               command=self.pkg_editor.yview)
        self.pkg_editor.configure(yscrollcommand=self.pkg_editor_scroll.set)

        # 底部操作栏
        bar = tk.Frame(page, bg=BG)
        bar.pack(fill='x', padx=18, pady=(0, 14))
        self.pkg_dirty_var = tk.StringVar(value='')
        tk.Label(bar, textvariable=self.pkg_dirty_var, bg=BG, fg=WARN,
                 font=(FONT, 9, 'bold')).pack(side='left')
        tk.Button(bar, text='✏️ 编辑文本', bg=CARD, fg=TEXT, relief='flat',
                  activebackground=BG2, activeforeground=TEXT, font=(FONT, FS),
                  command=self._toggle_pkg_editor).pack(side='right', padx=(8, 0))
        tk.Button(bar, text='💾 保存清单', bg=ACCENT, fg='#ffffff', relief='flat',
                  activebackground='#5254cc', activeforeground='#ffffff', font=(FONT, FS, 'bold'),
                  command=self._save_packages).pack(side='right')

        self._pkg_dirty = False

    def _load_packages(self):
        name = self.list_var.get()
        try:
            data = server.read_list(name)
        except Exception as e:
            messagebox.showerror(APP_TITLE, '读取清单失败：%s' % e)
            return
        self.pkg_items = data.get('items', [])
        self.pkg_raw = data.get('raw', '')
        self._pkg_dirty = False
        self._render_packages()
        self.pkg_editor.delete('1.0', 'end')
        self.pkg_editor.insert('1.0', self.pkg_raw)

    def _render_packages(self):
        for w in self.pkg_inner.winfo_children():
            w.destroy()
        enabled = sum(1 for i in self.pkg_items if i['type'] == 'pkg' and i['enabled'])
        self.pkg_count_var.set('已启用 %d 项' % enabled)

        row = tk.Frame(self.pkg_inner, bg=BG)
        row.pack(fill='x')
        for it in self.pkg_items:
            if it['type'] == 'blank':
                continue
            if it['type'] == 'section':
                self._pack_section(row, it['text'])
                row = tk.Frame(self.pkg_inner, bg=BG)
                row.pack(fill='x')
            elif it['type'] == 'comment':
                tk.Label(row, text=it['text'], bg=BG, fg=FAINT, font=(FONT, 9),
                         anchor='w').pack(fill='x', padx=(6, 0), pady=1)
            elif it['type'] == 'pkg':
                self._pack_pkg_row(row, it)

    def _pack_section(self, parent, text):
        tk.Label(parent, text=text, bg=BG, fg=ACCENT, font=(FONT, 10, 'bold'),
                 anchor='w').pack(fill='x', padx=2, pady=(12, 3))

    def _pack_pkg_row(self, parent, it):
        frame = tk.Frame(parent, bg=BG2, bd=1, highlightthickness=1,
                         highlightbackground=BORDER)
        frame.pack(fill='x', pady=2)
        var = tk.BooleanVar(value=bool(it['enabled']))
        it['_var'] = var
        cb = tk.Checkbutton(frame, variable=var, bg=BG2, fg=TEXT,
                            selectcolor=BG2, activebackground=BG2, activeforeground=TEXT,
                            font=(FONT, FS), relief='flat', anchor='w',
                            command=lambda: self._pkg_toggle(it))
        cb.pack(side='left', padx=(8, 4))
        disp = it['id']
        if it.get('version'):
            disp += '@' + it['version']
        tk.Label(frame, text=disp, bg=BG2, fg=TEXT, font=(MONO, FS, 'bold'),
                 anchor='w').pack(side='left')
        if it.get('comment'):
            tk.Label(frame, text='# ' + it['comment'], bg=BG2, fg=FAINT,
                     font=(FONT, 9), anchor='e').pack(side='right', padx=10)

    def _pkg_toggle(self, it):
        it['enabled'] = bool(it.get('_var').get())
        self._mark_pkg_dirty()

    def _mark_pkg_dirty(self):
        self._pkg_dirty = True
        self.pkg_dirty_var.set('● 有未保存的修改')

    def _rebuild_raw(self):
        out = []
        for it in self.pkg_items:
            t = it['type']
            if t == 'blank':
                out.append('')
            elif t in ('section', 'comment'):
                out.append(it.get('text', ''))
            elif t == 'pkg':
                pid = it['id']
                if it.get('version'):
                    pid += '@' + it['version']
                line = pid if it['enabled'] else '# ' + pid
                if it['enabled'] and it.get('comment'):
                    line += ' # ' + it['comment']
                out.append(line)
        return '\n'.join(out)

    def _toggle_pkg_editor(self):
        editor_visible = self.pkg_editor.winfo_ismapped()
        if editor_visible:
            self.pkg_editor.pack_forget()
            self.pkg_editor_scroll.pack_forget()
            self.pkg_container.pack(fill='both', expand=True, padx=18, pady=6)
        else:
            self.pkg_container.pack_forget()
            self.pkg_editor.pack(side='left', fill='both', expand=True, padx=18, pady=6)
            self.pkg_editor_scroll.pack(side='right', fill='y', pady=6)
            self.pkg_editor.delete('1.0', 'end')
            self.pkg_editor.insert('1.0', self._rebuild_raw())

    def _save_packages(self):
        if self.pkg_editor.winfo_ismapped():
            raw = self.pkg_editor.get('1.0', 'end-1c')
        else:
            raw = self._rebuild_raw()
        if not raw.strip():
            messagebox.showwarning(APP_TITLE, '清单不能为空。')
            return
        try:
            path = server.save_list(self.list_var.get(), raw)
        except Exception as e:
            messagebox.showerror(APP_TITLE, '保存失败：%s' % e)
            return
        self._pkg_dirty = False
        self.pkg_dirty_var.set('')
        messagebox.showinfo(APP_TITLE, '清单已保存：\n%s' % path)
        self._load_packages()

    def _do_search(self):
        kw = self.search_var.get().strip()
        if not kw:
            messagebox.showinfo(APP_TITLE, '请输入要搜索的软件关键词。')
            return
        self.search_state_var.set('搜索中…')
        self.search_frame.pack(fill='x', padx=18, pady=(0, 4))

        def bg():
            try:
                st = server.search_packages(kw)
            except Exception as e:
                st = {'available': True, 'results': [], 'error': str(e)}
            self._ui_q.put(lambda: self._render_search(st))
        threading.Thread(target=bg, daemon=True).start()

    def _render_search(self, st):
        self._search_results = st.get('results', []) or []
        for i in self.search_tree.get_children():
            self.search_tree.delete(i)
        if st.get('error'):
            self.search_state_var.set('搜索失败：%s' % st['error'])
            return
        rs = self._search_results
        self.search_state_var.set('共 %d 条结果' % len(rs))
        for r in rs:
            self.search_tree.insert('', 'end', values=(
                r.get('Id'), r.get('Name'), r.get('Version'), r.get('Source')))
        if not rs:
            self.search_tree.insert('', 'end', values=('（无结果）', '', '', ''))

    def _add_searched(self):
        sel = self.search_tree.selection()
        if not sel:
            messagebox.showinfo(APP_TITLE, '请先在搜索结果中选择要添加的软件（可多选）。')
            return
        ids = []
        for i in sel:
            v = self.search_tree.item(i)['values']
            if v and v[0] and not str(v[0]).startswith('（'):
                ids.append(str(v[0]))
        if not ids:
            messagebox.showinfo(APP_TITLE, '所选行没有有效的包 ID。')
            return
        added = 0
        for pid in ids:
            if any(it.get('type') == 'pkg' and it.get('id') == pid for it in self.pkg_items):
                continue
            self.pkg_items.append({'type': 'pkg', 'text': pid, 'id': pid,
                                   'version': '', 'enabled': True, 'comment': ''})
            added += 1
        if added:
            self._mark_pkg_dirty()
            self._render_packages()
            messagebox.showinfo(APP_TITLE, '已添加 %d 个软件到清单（记得保存）。' % added)
        else:
            messagebox.showinfo(APP_TITLE, '所选软件已都在清单中。')

    # ---------- 页面：一键安装 ----------
    def _build_install_page(self, page):
        left = tk.Frame(page, bg=BG2, bd=1, highlightthickness=1, highlightbackground=BORDER)
        left.pack(side='left', fill='y', padx=18, pady=16)

        tk.Label(left, text='安装选项', bg=BG2, fg=TEXT,
                 font=(FONT, 12, 'bold')).pack(anchor='w', padx=16, pady=(14, 10))

        self.mode_var = tk.StringVar(value='full')
        for val, label in [('full', '完整安装'), ('packages', '仅安装软件'), ('config', '仅系统配置')]:
            tk.Radiobutton(left, text=label, value=val, variable=self.mode_var,
                           bg=BG2, fg=TEXT, selectcolor=BG2, activebackground=BG2,
                           activeforeground=TEXT, font=(FONT, FS),
                           command=self._mode_changed).pack(anchor='w', padx=20, pady=2)

        tk.Label(left, text='清单来源', bg=BG2, fg=TEXT,
                 font=(FONT, 10, 'bold')).pack(anchor='w', padx=16, pady=(12, 4))
        self.install_list_var = tk.StringVar(value='preset')
        for val, label in [('preset', '预设清单（内置常用软件）'),
                           ('exported', '迁移清单（本机导出）')]:
            tk.Radiobutton(left, text=label, value=val, variable=self.install_list_var,
                           bg=BG2, fg=TEXT, selectcolor=BG2, activebackground=BG2,
                           activeforeground=TEXT, font=(FONT, FS)).pack(anchor='w', padx=20, pady=1)

        self.dry_var = tk.BooleanVar(value=False)
        tk.Checkbutton(left, text='演练模式（DryRun）', variable=self.dry_var,
                       bg=BG2, fg=TEXT, selectcolor=BG2, activebackground=BG2,
                       activeforeground=TEXT, font=(FONT, FS),
                       command=self._mode_changed).pack(anchor='w', padx=20, pady=(14, 2))
        self.skip_choco_var = tk.BooleanVar(value=False)
        tk.Checkbutton(left, text='跳过 Chocolatey 软件', variable=self.skip_choco_var,
                       bg=BG2, fg=TEXT, selectcolor=BG2, activebackground=BG2,
                       activeforeground=TEXT, font=(FONT, FS)).pack(anchor='w', padx=20)

        self.btn_run = tk.Button(left, text='▶ 开始安装', bg=ACCENT, fg='#ffffff',
                                 relief='flat', activebackground='#5254cc',
                                 activeforeground='#ffffff', font=(FONT, 11, 'bold'),
                                 padx=14, pady=8, command=lambda: self._start_setup(False))
        self.btn_run.pack(fill='x', padx=16, pady=(16, 6))

        self.run_hint = tk.Label(left, text='', bg=BG2, fg=FAINT, font=(FONT, 9),
                                 justify='left', wraplength=210, anchor='w')
        self.run_hint.pack(fill='x', padx=16, pady=(0, 14))

        # 右侧：日志
        right = tk.Frame(page, bg=BG)
        right.pack(side='left', fill='both', expand=True, padx=(0, 18), pady=16)
        self.install_log = LogView(right)
        self.install_log.pack(fill='both', expand=True)
        self.install_log.write('点击「开始安装」查看实时输出。建议先勾选「演练模式」确认范围。\n')

    def _mode_changed(self):
        if self.mode_var.get() == 'config':
            self.skip_choco_var.set(False)
        if self.mode_var.get() == 'full':
            self.run_hint.configure(text='安装 winget 清单 + Chocolatey + 系统配置，需要管理员权限。')
        elif self.mode_var.get() == 'packages':
            self.run_hint.configure(text='仅安装软件清单，跳过系统配置。')
        else:
            self.run_hint.configure(text='仅应用系统配置开关，不安装软件。')

    def _start_setup(self, dry):
        opts = {'dryRun': dry or self.dry_var.get(),
                'skipChoco': self.skip_choco_var.get()}
        mode = self.mode_var.get()
        if mode == 'packages':
            opts['onlyPackages'] = True
        elif mode == 'config':
            opts['onlyConfig'] = True
        if self.install_list_var.get() == 'exported':
            exported = os.path.join(server.CONFIG_DIR, 'winget-packages.exported.txt')
            if not os.path.isfile(exported):
                messagebox.showwarning(APP_TITLE, '还没有迁移清单。\n'
                                       '请先在「一键迁移」页导出本机已装软件。')
                return
            opts['listFile'] = exported
        try:
            run = server.start_run('setup', {'options': opts})
        except Exception as e:
            messagebox.showerror(APP_TITLE, '启动失败：%s' % e)
            return
        self.install_log.write('\n▶ 任务已启动（%s）…\n' % run['id'])
        self._attach_run('setup', run['id'], self.install_log)

    # ---------- 页面：软件升级 ----------
    def _build_upgrade_page(self, page):
        self._upgrade_queue = []
        top = tk.Frame(page, bg=BG)
        top.pack(fill='x', padx=18, pady=(16, 8))
        tk.Label(top, text='软件升级', bg=BG, fg=TEXT,
                 font=(FONT, 15, 'bold')).pack(side='left')
        tk.Label(top, text='检测本机已装软件的可用新版本，从网络自动下载升级',
                 bg=BG, fg=DIM, font=(FONT, 9)).pack(side='left', padx=12)
        self.upgrade_state_var = tk.StringVar(value='')
        tk.Label(top, textvariable=self.upgrade_state_var, bg=BG, fg=DIM,
                 font=(FONT, 9)).pack(side='right', padx=12)

        btns = tk.Frame(page, bg=BG)
        btns.pack(fill='x', padx=18)
        tk.Button(btns, text='⬆ 一键升级全部', bg=OK, fg='#ffffff', relief='flat',
                  activebackground='#23b585', activeforeground='#ffffff',
                  font=(FONT, FS, 'bold'),
                  command=self._upgrade_all).pack(side='left', padx=(0, 8))
        tk.Button(btns, text='⬆ 升级选中', bg=ACCENT, fg='#ffffff', relief='flat',
                  activebackground='#5254cc', activeforeground='#ffffff',
                  font=(FONT, FS, 'bold'),
                  command=self._upgrade_selected).pack(side='left', padx=(0, 8))
        tk.Button(btns, text='↻ 刷新', bg=CARD, fg=TEXT, relief='flat',
                  activebackground=BG2, activeforeground=TEXT, font=(FONT, FS),
                  command=self._load_upgrades).pack(side='right')

        # 可升级软件表格
        self.upgrade_tree = ttk.Treeview(page, columns=('name', 'id', 'ver', 'avail', 'src'),
                                         show='headings', height=10, selectmode='extended')
        for cid, title, width in [('name', '名称', 230), ('id', '包 ID', 210),
                                  ('ver', '当前版本', 100), ('avail', '最新版本', 100),
                                  ('src', '源', 70)]:
            self.upgrade_tree.heading(cid, text=title)
            self.upgrade_tree.column(cid, width=width, anchor='w')
        self.upgrade_tree.pack(fill='both', expand=True, padx=18, pady=10)

        # 升级输出日志
        tk.Label(page, text='升级输出', bg=BG, fg=DIM,
                 font=(FONT, 9)).pack(anchor='w', padx=18)
        self.upgrade_log = LogView(page)
        self.upgrade_log.pack(fill='both', expand=True, padx=18, pady=(4, 14))
        self.upgrade_log.write('点击「一键升级全部」或选中后点「升级选中」；升级从网络下载最新版本。\n')

    def _load_upgrades(self):
        def bg():
            try:
                st = server.check_upgrades()
            except Exception as e:
                st = {'available': True, 'updates': [], 'error': str(e)}
            self._ui_q.put(lambda: self._render_upgrades(st))
        threading.Thread(target=bg, daemon=True).start()

    def _load_upgrades_bg(self):
        self._load_upgrades()

    def _render_upgrades(self, st):
        if not st.get('available'):
            self.upgrade_state_var.set('· winget 不可用')
            for i in self.upgrade_tree.get_children():
                self.upgrade_tree.delete(i)
            return
        updates = st.get('updates', []) or []
        self._upgrade_items = updates
        n_upgrade = len(updates)
        self.upgrade_state_var.set('· %d 个软件可升级' % n_upgrade)
        for i in self.upgrade_tree.get_children():
            self.upgrade_tree.delete(i)
        for u in updates:
            self.upgrade_tree.insert('', 'end', values=(
                u.get('Name'), u.get('Id'),
                u.get('InstalledVersion'), u.get('AvailableVersion'),
                u.get('Source')))
        if not n_upgrade:
            self.upgrade_log.write('\n✓ 当前没有可升级的软件。\n')

    def _upgrade_selected(self):
        sel = self.upgrade_tree.selection()
        if not sel:
            messagebox.showinfo(APP_TITLE, '请先在列表中选择要升级的软件（可多选）。')
            return
        ids = [self.upgrade_tree.item(i)['values'][1] for i in sel]
        if not messagebox.askyesno(APP_TITLE, '确定升级选中的 %d 个软件？\n%s'
                                   % (len(ids), '\n'.join(str(i) for i in ids))):
            return
        self._upgrade_queue = list(ids)
        self._start_next_upgrade()

    def _start_next_upgrade(self):
        if not self._upgrade_queue:
            self.upgrade_log.write('✔ 选中的升级任务已全部启动。\n')
            return
        pkg_id = self._upgrade_queue.pop(0)
        try:
            run = server.start_run('upgrade', {'options': {'id': pkg_id}})
        except Exception as e:
            messagebox.showerror(APP_TITLE, '启动失败：%s' % e)
            return
        self.upgrade_log.write('\n▶ 升级 %s …\n' % pkg_id)
        self._attach_run('upgrade', run['id'], self.upgrade_log)

    def _upgrade_all(self):
        if not messagebox.askyesno(APP_TITLE,
                                   '确定升级全部可升级软件？\n将从网络下载并安装最新版本（可能需要较长时间）。'):
            return
        self._upgrade_queue = []
        try:
            run = server.start_run('upgrade', {'options': {}})
        except Exception as e:
            messagebox.showerror(APP_TITLE, '启动失败：%s' % e)
            return
        self.upgrade_log.write('\n▶ 一键升级全部 …\n')
        self._attach_run('upgrade', run['id'], self.upgrade_log)

    # ---------- 页面：系统配置 ----------
    def _build_config_page(self, page):
        tk.Label(page, text='系统微调', bg=BG, fg=TEXT,
                 font=(FONT, 15, 'bold')).pack(anchor='w', padx=18, pady=(16, 4))
        tk.Label(page, text='默认全部关闭 · 保存后写入 config/system-config.json，安装时按需应用',
                 bg=BG, fg=DIM, font=(FONT, 9)).pack(anchor='w', padx=18, pady=(0, 8))

        self.cfg_container, self.cfg_canvas, self.cfg_inner = make_scrollable_frame(page)
        self.cfg_container.pack(fill='both', expand=True, padx=18, pady=6)

        bar = tk.Frame(page, bg=BG)
        bar.pack(fill='x', padx=18, pady=(0, 14))
        self.cfg_dirty_var = tk.StringVar(value='')
        tk.Label(bar, textvariable=self.cfg_dirty_var, bg=BG, fg=WARN,
                 font=(FONT, 9, 'bold')).pack(side='left')
        tk.Button(bar, text='↺ 重置默认', bg=CARD, fg=TEXT, relief='flat',
                  activebackground=BG2, activeforeground=TEXT, font=(FONT, FS),
                  command=self._reset_config).pack(side='right', padx=(8, 0))
        tk.Button(bar, text='💾 保存配置', bg=ACCENT, fg='#ffffff', relief='flat',
                  activebackground='#5254cc', activeforeground='#ffffff',
                  font=(FONT, FS, 'bold'), command=self._save_config).pack(side='right')
        self._cfg_dirty = False

    def _load_config(self):
        try:
            data = server.get_system_config(use_cache=False)
        except Exception:
            data = None
        if not data:
            self.cfg_items = []
            return
        self.cfg_items = data.get('items', [])
        self._render_config()

    def _render_config(self):
        for w in self.cfg_inner.winfo_children():
            w.destroy()
        if not self.cfg_items:
            tk.Label(self.cfg_inner, text='无可用配置项。', bg=BG,
                     fg=DIM).pack(pady=20)
            return
        groups = {}
        for it in self.cfg_items:
            groups.setdefault(it['group'], []).append(it)
        for g, items in groups.items():
            tk.Label(self.cfg_inner, text=g, bg=BG, fg=ACCENT,
                     font=(FONT, 10, 'bold'), anchor='w').pack(fill='x', padx=2, pady=(10, 3))
            for it in items:
                row = tk.Frame(self.cfg_inner, bg=BG2, bd=1, highlightthickness=1,
                               highlightbackground=BORDER)
                row.pack(fill='x', pady=2)
                var = tk.BooleanVar(value=bool(it['enabled']))
                it['_var'] = var
                cb = tk.Checkbutton(row, variable=var, bg=BG2, fg=TEXT,
                                    selectcolor=BG2, activebackground=BG2,
                                    activeforeground=TEXT, font=(FONT, FS),
                                    command=self._cfg_toggle)
                cb.pack(side='left', padx=(8, 4))
                text = it['label']
                tk.Label(row, text=text, bg=BG2, fg=TEXT, font=(FONT, FS),
                         anchor='w').pack(side='left')
                tk.Label(row, text='%s.%s' % (it['group'], it['key']), bg=BG2,
                         fg=FAINT, font=(MONO, 8), anchor='e').pack(side='right', padx=10)

    def _cfg_toggle(self):
        self._cfg_dirty = True
        self.cfg_dirty_var.set('● 有未保存的修改')

    def _save_config(self):
        items = [{'group': it['group'], 'key': it['key'],
                  'enabled': bool(it.get('_var', tk.BooleanVar(value=False)).get())}
                 for it in self.cfg_items]
        try:
            server.save_system_config(items)
        except Exception as e:
            messagebox.showerror(APP_TITLE, '保存失败：%s' % e)
            return
        self._cfg_dirty = False
        self.cfg_dirty_var.set('')
        messagebox.showinfo(APP_TITLE, '系统配置已保存。')

    def _reset_config(self):
        if not messagebox.askyesno(APP_TITLE, '确定把所有系统配置项重置为默认（全部关闭）？'):
            return
        try:
            os.remove(server.SYSTEM_CONFIG_JSON) if os.path.isfile(server.SYSTEM_CONFIG_JSON) else None
            with server._LOCK:
                server._CFG_CACHE['data'] = None
        except Exception:
            pass
        self._load_config()
        messagebox.showinfo(APP_TITLE, '已重置为默认配置。')

    # ---------- 页面：Docker ----------
    def _build_docker_page(self, page):
        top = tk.Frame(page, bg=BG)
        top.pack(fill='x', padx=18, pady=(16, 8))
        tk.Label(top, text='开发服务', bg=BG, fg=TEXT,
                 font=(FONT, 15, 'bold')).pack(side='left')
        self.docker_state_var = tk.StringVar(value='')
        tk.Label(top, textvariable=self.docker_state_var, bg=BG, fg=DIM,
                 font=(FONT, 9)).pack(side='left', padx=12)

        btns = tk.Frame(page, bg=BG)
        btns.pack(fill='x', padx=18)
        tk.Button(btns, text='🔼 启动服务 (up)', bg=OK, fg='#ffffff', relief='flat',
                  activebackground='#23b585', activeforeground='#ffffff',
                  font=(FONT, FS, 'bold'), command=lambda: self._compose('up')).pack(side='left', padx=(0, 8))
        tk.Button(btns, text='⬇ 拉取镜像 (pull)', bg=CARD, fg=TEXT, relief='flat',
                  activebackground=BG2, activeforeground=TEXT, font=(FONT, FS),
                  command=lambda: self._compose('pull')).pack(side='left', padx=(0, 8))
        tk.Button(btns, text='⏹ 停止服务 (down)', bg=ERR, fg='#ffffff', relief='flat',
                  activebackground='#d05656', activeforeground='#ffffff',
                  font=(FONT, FS, 'bold'), command=lambda: self._compose('down')).pack(side='left')
        tk.Button(btns, text='↻ 刷新', bg=CARD, fg=TEXT, relief='flat',
                  activebackground=BG2, activeforeground=TEXT, font=(FONT, FS),
                  command=self._load_docker).pack(side='right')

        # 容器状态表
        self.docker_tree = ttk.Treeview(page, columns=('name', 'svc', 'state', 'ports'),
                                        show='headings', height=8)
        for cid, title, width in [('name', '名称', 240), ('svc', '服务', 140),
                                  ('state', '状态', 90), ('ports', '端口', 220)]:
            self.docker_tree.heading(cid, text=title)
            self.docker_tree.column(cid, width=width, anchor='w')
        self.docker_tree.pack(fill='x', padx=18, pady=10)

        # 日志
        tk.Label(page, text='Compose 操作输出', bg=BG, fg=DIM,
                 font=(FONT, 9)).pack(anchor='w', padx=18)
        self.docker_log = LogView(page)
        self.docker_log.pack(fill='both', expand=True, padx=18, pady=(4, 14))

    def _load_docker(self):
        try:
            st = server.compose_status()
        except Exception as e:
            self.docker_state_var.set('获取失败')
            return
        if not st.get('available'):
            self.docker_state_var.set('· docker 不可用')
            for i in self.docker_tree.get_children():
                self.docker_tree.delete(i)
            return
        containers = st.get('containers', [])
        self.docker_state_var.set('· %d 个容器' % len(containers))
        for i in self.docker_tree.get_children():
            self.docker_tree.delete(i)
        for c in containers:
            name = c.get('Name') or c.get('name') or '—'
            svc = c.get('Service') or c.get('service') or ''
            state = c.get('State') or c.get('state') or 'unknown'
            ports = c.get('Ports') or c.get('ports') or ''
            self.docker_tree.insert('', 'end', values=(name, svc, state, ports))

    def _compose(self, action):
        if not messagebox.askyesno(APP_TITLE, '确定执行 docker compose %s ？' % action):
            return
        try:
            run = server.start_run('compose', {'action': action})
        except Exception as e:
            messagebox.showerror(APP_TITLE, '启动失败：%s' % e)
            return
        self.docker_log.write('\n▶ docker compose %s …\n' % action)
        self._attach_run('compose', run['id'], self.docker_log)

    # ---------- 页面：导出清单 ----------
    def _build_export_page(self, page):
        card = tk.Frame(page, bg=BG2, bd=1, highlightthickness=1, highlightbackground=BORDER)
        card.pack(side='left', fill='y', padx=18, pady=16)

        tk.Label(card, text='导出当前已装软件', bg=BG2, fg=TEXT,
                 font=(FONT, 12, 'bold')).pack(anchor='w', padx=16, pady=(14, 8))
        tk.Label(card, text='在旧电脑上导出已装 winget 应用为清单，\n'
                            '重装后保存到 config\\winget-packages.txt\n即可一键装回。',
                 bg=BG2, fg=DIM, font=(FONT, 9), justify='left',
                 anchor='w').pack(anchor='w', padx=16, pady=(0, 10))

        tk.Label(card, text='目标文件（留空使用默认导出路径）', bg=BG2, fg=DIM,
                 font=(FONT, 9)).pack(anchor='w', padx=16)
        self.export_path_var = tk.StringVar(value='')
        tk.Entry(card, textvariable=self.export_path_var, bg=BG, fg=TEXT,
                 insertbackground=TEXT, relief='flat', font=(FONT, FS),
                 width=34).pack(anchor='w', padx=16, pady=4)

        self.no_exclude_var = tk.BooleanVar(value=False)
        tk.Checkbutton(card, text='不过滤运行时依赖（默认排除 SDK 运行时）',
                       variable=self.no_exclude_var, bg=BG2, fg=TEXT, selectcolor=BG2,
                       activebackground=BG2, activeforeground=TEXT,
                       font=(FONT, FS)).pack(anchor='w', padx=16, pady=8)

        tk.Button(card, text='📤 开始导出', bg=ACCENT, fg='#ffffff', relief='flat',
                  activebackground='#5254cc', activeforeground='#ffffff',
                  font=(FONT, 11, 'bold'), padx=14, pady=8,
                  command=self._run_export).pack(fill='x', padx=16, pady=(6, 16))

        right = tk.Frame(page, bg=BG)
        right.pack(side='left', fill='both', expand=True, padx=(0, 18), pady=16)
        tk.Label(right, text='导出输出', bg=BG, fg=DIM,
                 font=(FONT, 9)).pack(anchor='w')
        self.export_log = LogView(right)
        self.export_log.pack(fill='both', expand=True, pady=(4, 0))

    def _run_export(self):
        opts = {'noExclude': self.no_exclude_var.get()}
        p = self.export_path_var.get().strip()
        if p:
            opts['path'] = p
        try:
            run = server.start_run('export', {'options': opts})
        except Exception as e:
            messagebox.showerror(APP_TITLE, '启动失败：%s' % e)
            return
        self.export_log.write('\n▶ 正在导出当前已装软件…\n')
        self._attach_run('export', run['id'], self.export_log)

    # ---------- 页面：运行日志 ----------
    def _build_log_page(self, page):
        bar = tk.Frame(page, bg=BG)
        bar.pack(fill='x', padx=18, pady=(16, 8))
        tk.Label(bar, text='setup.log', bg=BG, fg=TEXT,
                 font=(FONT, 15, 'bold')).pack(side='left')
        self.file_log_path_var = tk.StringVar(value='')
        tk.Label(bar, textvariable=self.file_log_path_var, bg=BG, fg=DIM,
                 font=(FONT, 9)).pack(side='left', padx=12)
        tk.Button(bar, text='↻ 刷新', bg=CARD, fg=TEXT, relief='flat',
                  activebackground=BG2, activeforeground=TEXT, font=(FONT, FS),
                  command=self._load_file_log).pack(side='right')
        self.file_log = LogView(page)
        self.file_log.pack(fill='both', expand=True, padx=18, pady=(0, 14))

    def _load_file_log(self):
        try:
            lines = server.tail_file(server.LOG_FILE, 400)
        except Exception:
            lines = []
        self.file_log_path_var.set(server.LOG_FILE)
        self.file_log.delete('1.0', 'end')
        self.file_log.write_lines(lines)
        if not lines:
            self.file_log.write('日志文件为空。\n')

    # ---------- 运行任务轮询 ----------
    def _attach_run(self, kind, run_id, log_view):
        self._active_run = (kind, run_id, log_view)
        self._last_off = 0

    def _poll(self):
        try:
            if self._active_run:
                kind, run_id, log_view = self._active_run
                snap = server.get_run(run_id)
                if snap:
                    new_lines = snap['lines'][self._last_off:]
                    if new_lines:
                        log_view.write_lines(new_lines)
                        self._last_off = len(snap['lines'])
                    if snap['status'] != 'running':
                        code = snap['exit_code']
                        ok = snap['status'] == 'finished' and code == 0
                        log_view.write('\n%s 退出码 %s\n' % (
                            '✔ 任务完成' if ok else '✘ 任务结束',
                            code if code is not None else '-'))
                        self._active_run = None
                        if kind == 'compose':
                            self._load_docker()
                        if kind == 'export':
                            if ok:
                                # 导出成功 → 自动把安装来源切到迁移清单，并刷新卡片
                                self.migrate_list_var.set('exported')
                                self.install_list_var.set('exported')
                                self._load_migrate_cards()
                                self._refresh_migrate_state()
                            self._load_packages()
                            self._load_state_bg()
                        if kind == 'upgrade':
                            self._load_upgrades()
                            if getattr(self, '_upgrade_queue', None):
                                self._start_next_upgrade()
            # 定时刷新 docker 状态（无活跃任务时每 5 秒）
        finally:
            self.after(self._poll_interval, self._poll)

    def _show_about(self):
        try:
            ver = server.get_version()
        except Exception:
            ver = {}
        win = tk.Toplevel(self)
        win.title('关于 · ' + APP_TITLE)
        win.configure(bg=BG)
        win.geometry('520x500')
        win.minsize(460, 400)
        win.transient(self)
        win.grab_set()

        head = tk.Frame(win, bg=BG)
        head.pack(fill='x', padx=20, pady=(18, 4))
        tk.Label(head, text=ver.get('name', APP_TITLE), bg=BG, fg=TEXT,
                 font=(FONT, 16, 'bold')).pack(side='left')
        tk.Label(head, text='v' + (ver.get('version') or '0.0.0'), bg=BG, fg=ACCENT,
                 font=(FONT, 13, 'bold')).pack(side='left', padx=10)

        if ver.get('summary'):
            tk.Label(win, text=ver['summary'], bg=BG, fg=DIM, font=(FONT, 9),
                     justify='left', wraplength=470, anchor='w').pack(anchor='w', padx=20, pady=(0, 8))

        info = tk.Frame(win, bg=BG2, bd=1, highlightthickness=1, highlightbackground=BORDER)
        info.pack(fill='x', padx=20, pady=4)
        rows = [
            ('版本号', ver.get('version') or '-'),
            ('上一版本', ver.get('previous_version') or '-'),
            ('发布日期', ver.get('release_date') or '未发布'),
            ('Git 仓库', ver.get('repository') or '本地'),
        ]
        for i, (k, v) in enumerate(rows):
            tk.Label(info, text=k, bg=BG2, fg=FAINT, font=(FONT, 9)).grid(
                row=i, column=0, sticky='w', padx=(12, 18), pady=5)
            tk.Label(info, text=v, bg=BG2, fg=TEXT, font=(FONT, 9)).grid(
                row=i, column=1, sticky='w', pady=5)
        info.columnconfigure(1, weight=1)

        # 更新检测区（v1.2.0 工具自更新）
        upd = tk.Frame(win, bg=BG2, bd=1, highlightthickness=1, highlightbackground=BORDER)
        upd.pack(fill='x', padx=20, pady=4)
        self.upd_state_var = tk.StringVar(value='')
        tk.Label(upd, textvariable=self.upd_state_var, bg=BG2, fg=DIM, font=(FONT, 9),
                 justify='left', wraplength=330, anchor='w').pack(side='left', padx=12, pady=8)
        self.upd_action_btn = tk.Button(upd, text='检查更新', bg=CARD, fg=TEXT, relief='flat',
                                        activebackground=BG2, activeforeground=TEXT,
                                        font=(FONT, 9), padx=8, pady=3,
                                        command=self._check_update_btn)
        self.upd_action_btn.pack(side='right', padx=8, pady=8)

        tk.Label(win, text='最近变更（CHANGELOG.md）', bg=BG, fg=DIM,
                 font=(FONT, 9)).pack(anchor='w', padx=20, pady=(10, 2))
        tk.Label(win, text='版本管理 / 发版工作流见项目根目录 VERSIONING.md',
                 bg=BG, fg=FAINT, font=(FONT, 8)).pack(side='bottom', anchor='w', padx=20, pady=(0, 12))

        txt = tk.Text(win, bg=LOG_BG, fg=TEXT, insertbackground=TEXT, relief='flat',
                      font=(MONO, 8), wrap='word', padx=10, pady=10, height=13)
        sb = ttk.Scrollbar(win, orient='vertical', command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        txt.pack(side='left', fill='both', expand=True, padx=(20, 0), pady=(0, 14))
        sb.pack(side='right', fill='y', pady=(0, 14))
        txt.insert('1.0', _read_changelog_head())
        txt.configure(state='disabled')

    # ---------- 工具自更新（v1.2.0） ----------
    def _check_update_btn(self):
        self.upd_state_var.set('正在检查更新…')
        self.upd_action_btn.configure(state='disabled')

        def bg():
            try:
                info = server.check_update()
            except Exception as e:
                info = {'current': '', 'latest': None, 'available': False, 'error': str(e)}
            self._ui_q.put(lambda: self._render_update(info))
        threading.Thread(target=bg, daemon=True).start()

    def _render_update(self, info):
        self._update_info = info
        if info.get('error'):
            self.upd_state_var.set('无法检查更新：%s' % info['error'])
            self.upd_action_btn.configure(text='检查更新', state='normal',
                                          command=self._check_update_btn)
            return
        cur, latest = info.get('current'), info.get('latest')
        if info.get('available'):
            self.upd_state_var.set('发现新版本 v%s（当前 v%s）' % (latest, cur))
            self.upd_action_btn.configure(text='下载更新', state='normal',
                                          command=self._download_update_btn)
        else:
            self.upd_state_var.set('已是最新版本（v%s）' % cur)
            self.upd_action_btn.configure(text='重新检查', state='normal',
                                          command=self._check_update_btn)

    def _download_update_btn(self):
        self.upd_state_var.set('正在下载新版本…')
        self.upd_action_btn.configure(state='disabled')

        def bg():
            try:
                r = server.download_update()
            except Exception as e:
                r = {'ok': False, 'error': str(e)}
            self._ui_q.put(lambda: self._render_download(r))
        threading.Thread(target=bg, daemon=True).start()

    def _render_download(self, r):
        if r.get('ok'):
            mb = r.get('size', 0) / 1048576.0
            self.upd_state_var.set('已下载新版本（%.1f MB），点击右侧应用并重启' % mb)
            self.upd_action_btn.configure(text='应用并重启', state='normal',
                                          command=self._apply_update_btn)
        else:
            self.upd_state_var.set('下载失败：%s' % r.get('error'))
            self.upd_action_btn.configure(text='重试下载', state='normal',
                                          command=self._download_update_btn)

    def _apply_update_btn(self):
        if not messagebox.askyesno(APP_TITLE, '将用下载的新版本替换当前程序并自动重启。\n确定应用更新？'):
            return
        r = server.apply_update()
        if r.get('ok'):
            self._on_close()
        else:
            messagebox.showerror(APP_TITLE, '应用更新失败：%s' % r.get('error'))

    def _on_close(self):
        try:
            self.destroy()
        except Exception:
            pass


_DEBUG_LOG = os.path.join(ROOT, 'gui-debug.log')


def _read_changelog_head(lines=48):
    """读取 CHANGELOG.md 开头 lines 行（编码兜底）。"""
    path = os.path.join(ROOT, 'CHANGELOG.md')
    try:
        with open(path, 'rb') as f:
            data = f.read()
        for enc in ('utf-8-sig', 'utf-8', 'gbk'):
            try:
                text = data.decode(enc)
                break
            except (UnicodeDecodeError, LookupError):
                continue
        else:
            text = data.decode('utf-8', errors='replace')
        return '\n'.join(text.splitlines()[:lines])
    except Exception:
        return '(CHANGELOG.md 不可用)'


def _dbg(msg):
    """调试/验收日志：仅在环境变量 ONECLICK_AUTOTEST 或 ONECLICK_DEBUG 下写入。"""
    if not os.environ.get('ONECLICK_AUTOTEST') and not os.environ.get('ONECLICK_DEBUG'):
        return
    try:
        with open(_DEBUG_LOG, 'a', encoding='utf-8') as f:
            f.write(msg + '\n')
    except Exception:
        pass


def main():
    # 控制台无窗口（--noconsole）时，错误走 messagebox
    try:
        _dbg('main: start, frozen=%s' % getattr(sys, 'frozen', False))
        app = App()
        _dbg('main: App created, visible=%s' % (lambda: '?' if not app.winfo_exists() else app.winfo_ismapped())())
        app.mainloop()
        _dbg('main: mainloop exited')
    except Exception:
        import traceback
        tb = traceback.format_exc()
        try:
            with open(os.path.join(ROOT, 'gui-error.log'), 'w', encoding='utf-8') as f:
                f.write(tb)
        except Exception:
            pass
        try:
            messagebox.showerror(APP_TITLE, '启动失败：\n%s' % tb)
        except Exception:
            pass


if __name__ == '__main__':
    main()
