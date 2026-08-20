#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一键迁移工具 - macOS 极简风格桌面窗口（ui-ux-pro-max 设计智能）
=====================================
- 设计方法：ui-ux-pro-max skill（Flat Design：扁平 / 无阴影 / 排版主导 / 图标驱动 / 无 emoji 图标）
- 设计语言：苹果设计语言（灰白底 #F5F5F7 + 苹果蓝 #0071E3 + iOS 系统色）
- 高清矢量图标：Segoe Fluent Icons / Segoe MDL2 Assets 字形字体（Windows 内置，无损缩放）
- 服务全面精简：只保留「一键迁移已安装软件」核心流程
  （导出当前电脑已装软件 → 卡片勾选 → 从网络一键装回）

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
from tkinter import font as tkfont

import server

APP_TITLE = '一键迁移工具'
ROOT = server.PROJECT_ROOT

# ---------------------------------------------------------------------------
# macOS 极简设计系统
#   方法：ui-ux-pro-max skill → Flat Design（扁平 / 无阴影 / 排版主导 / 图标驱动）
#   语言：苹果设计语言（灰白底 #F5F5F7 + 苹果蓝 #0071E3 + iOS 系统色）
#   Primary #0071E3 · OK #34C759 · ERR #FF3B30 · WARN #FF9500
# ---------------------------------------------------------------------------
BG         = '#F5F5F7'   # 页面背景（苹果灰白）
CARD       = '#FFFFFF'   # 卡片背景
BORDER     = '#E5E5EA'   # 细边框（苹果细灰）
BORDER_ACT = '#0071E3'   # 选中卡片边框（苹果蓝）
TEXT       = '#1D1D1F'   # 主文字（苹果近黑）
DIM        = '#6E6E73'   # 次级文字（苹果次级灰）
FAINT      = '#86868B'   # 弱化文字（苹果浅灰）
ACCENT     = '#0071E3'   # 苹果蓝（主强调：图标/勾选/选中边框）
BTN_BG     = '#0071E3'   # 主按钮底（苹果蓝，白字对比度 4.65:1 ✓）
BTN_HV     = '#0077ED'   # 主按钮 hover（略亮）
SECOND     = '#34C759'   # secondary（iOS 绿）
CTA        = '#0071E3'   # 导出按钮（同苹果蓝）
CTA_HV     = '#0077ED'   # CTA hover
OK         = '#34C759'   # 成功（iOS green）
ERR        = '#FF3B30'   # 失败（iOS red）
WARN       = '#FF9500'   # 警告（iOS orange）
SEL_BG     = '#E8F1FC'   # 选中卡片背景（苹果蓝浅 tint）
SEL_HV     = '#F5F9FF'   # 卡片 hover 背景（蓝白 tint）
ICON_TILE  = '#F0F0F3'   # 图标方块底（浅灰）
ICON_ACT   = '#E8F1FC'   # 选中图标方块底（蓝 tint）
TOPBAR     = '#FBFBFD'   # 顶栏背景（浅白，毛玻璃观感）
DIVIDER    = '#E5E5EA'   # 分割线（苹果细灰）
BTN_HOVER  = '#F0F0F3'   # 次按钮 hover（浅灰）

# 字体：Win11 Segoe UI Variable（SF Pro 观感等价）→ Segoe UI → 雅黑
FONT_CANDIDATES = ('Segoe UI Variable Text', 'Segoe UI', 'Microsoft YaHei UI')
FONT   = 'Microsoft YaHei UI'
MONO   = 'Cascadia Mono'
FS     = 10

# ---------------------------------------------------------------------------
# 高清矢量图标：Segoe Fluent Icons（Win11）/ Segoe MDL2 Assets（Win10）
# ---------------------------------------------------------------------------
ICON_FONT_CANDIDATES = ('Segoe Fluent Icons', 'Segoe MDL2 Assets')
ICO = {
    'sync':    '',   # 同步（App 图标）
    'grid':    '',   # 应用网格
    'upload':  '',   # 上传/导出
    'download':'',   # 下载/安装
    'refresh': '',   # 刷新
    'check':   '',   # 对勾
    'shield':  '',   # 保护（管理员）
    'doc':     '',   # 文档
    'info':    '',   # 关于
    'close':   '',   # 关闭
    'browser': '',   # 地球（浏览器类）
    'chat':    '',   # 消息（通讯类）
    'term':    '',   # 命令提示符（开发类）
    'edit':    '',   # 编辑（编辑器类）
    'tool':    '',   # 工具箱（通用）
    'folder':  '',   # 文件夹
}

# 包 ID 尾缀（显示名时剔除，取真正的产品名）
_NAME_SUFFIXES = ('universal', 'lts', 'cn', 'desktop', 'runtime', 'launcher',
                  'cli', 'ocr', 'posix', 'ucrt', 'arm64', 'x64', 'x86',
                  'win32', 'store', 'msix', 'preview', 'beta')


def display_name(pkg_id):
    """从包 ID 推断可读软件名（去厂商前缀/尾缀/版本段）。"""
    segs = [s for s in (pkg_id or '').split('.') if s]
    while len(segs) > 1:
        tail = segs[-1].lower()
        if tail in _NAME_SUFFIXES:
            segs.pop()
        elif tail.replace('.', '').isdigit():
            segs.pop()
        else:
            break
    return segs[-1] if segs else (pkg_id or '')


# 应用图标分类
_ICON_RULES = (
    (('chrome', 'firefox', 'edge', 'brave', 'opera', 'vivaldi', 'tor', 'safari'), 'browser'),
    (('wechat', 'weixin', 'qq', 'telegram', 'discord', 'feishu', 'dingtalk',
      'slack', 'whatsapp', 'signal', 'workbuddy'), 'chat'),
    (('notepad', 'sublime', 'vim', 'emacs', 'obsidian', 'typora', 'markdown'), 'edit'),
    (('git', 'python', 'node', 'rust', 'golang', 'dotnet', 'sdk', 'powershell',
      'windowsterminal', 'wsl', 'docker', 'kubernetes', 'vscode', 'jetbrains',
      'terminal', 'cli', 'cmder', 'upx', 'tesseract', 'go.'), 'term'),
    (('pdf', 'office', 'word', 'excel', 'wps', 'reader', 'adobe', 'document'), 'doc'),
)


def icon_name_for(pkg_id):
    pid = (pkg_id or '').lower()
    for keys, name in _ICON_RULES:
        if any(k in pid for k in keys):
            return name
    return 'tool'


# 分类图标着色（苹果系统色）：图标前景 / 图标方块底色
_ICON_TINT = {
    'browser': '#0071E3', 'chat': '#34C759', 'edit': '#AF52DE',
    'term': '#FF9500', 'doc': '#FF3B30', 'tool': '#6E6E73',
}
_ICON_TILE_BG = {
    'browser': '#E8F1FC', 'chat': '#EAF8EF', 'edit': '#F5EBFA',
    'term': '#FFF4E5', 'doc': '#FFECEB', 'tool': '#F0F0F3',
}


def icon_char(name):
    return ICO.get(name, ICO['tool'])


# ---------------------------------------------------------------------------
# 日志着色（mac 系统色）
# ---------------------------------------------------------------------------
def classify(line):
    t = line.strip()
    if t.startswith(('[Ok]', '[Step]', '[Info]')):
        return 'ok'
    if t.startswith(('[Warn]')):
        return 'warn'
    if t.startswith(('[Error]')):
        return 'err'
    if t.startswith(('成功', '完成', '已安装', '✓', '✔', '✅')):
        return 'ok'
    if t.startswith(('失败', '错误', '✗', '❌', 'ERROR')):
        return 'err'
    if t.startswith(('警告', '⚠', 'WARN')):
        return 'warn'
    if t.startswith(('[DRY-RUN]', 'would', '跳过', '已存在')):
        return 'dim'
    return ''


class LogView(tk.Text):
    """浅色风格日志控件。"""
    def __init__(self, master, **kw):
        kw.setdefault('bg', CARD)
        kw.setdefault('fg', TEXT)
        kw.setdefault('insertbackground', TEXT)
        kw.setdefault('relief', 'flat')
        kw.setdefault('borderwidth', 1)
        kw.setdefault('highlightthickness', 1)
        kw.setdefault('highlightbackground', BORDER)
        kw.setdefault('highlightcolor', BORDER)
        kw.setdefault('font', (MONO, 9))
        kw.setdefault('wrap', 'word')
        kw.setdefault('state', 'disabled')
        super().__init__(master, **kw)
        self.tag_configure('ok',   foreground=OK)
        self.tag_configure('err',  foreground=ERR)
        self.tag_configure('warn', foreground=WARN)
        self.tag_configure('cmd',  foreground=ACCENT)
        self.tag_configure('dim',  foreground=FAINT)

    def write(self, text, tag=None):
        self.configure(state='normal')
        self.insert('end', text, tag or '')
        self.see('end')
        self.configure(state='disabled')

    def write_lines(self, lines):
        for ln in lines:
            self.write(ln.rstrip('\n') + '\n', classify(ln))

    def clear(self):
        self.configure(state='normal')
        self.delete('1.0', 'end')
        self.configure(state='disabled')


def round_rect(cv, x1, y1, x2, y2, r=10, **kw):
    """Canvas 圆角矩形（用平滑多边形模拟）。"""
    pts = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return cv.create_polygon(pts, smooth=True, **kw)


def make_scrollable_frame(parent):
    """返回 (container, canvas, inner_frame) 浅色可滚动区域。"""
    container = tk.Frame(parent, bg=BG)
    canvas = tk.Canvas(container, bg=BG, highlightthickness=0, bd=0)
    sb = ttk.Scrollbar(container, orient='vertical', command=canvas.yview)
    inner = tk.Frame(canvas, bg=BG)
    inner.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.create_window((0, 0), window=inner, anchor='nw')
    canvas.configure(yscrollcommand=sb.set)
    canvas.pack(side='left', fill='both', expand=True)
    sb.pack(side='right', fill='y')

    def _wheel(ev):
        canvas.yview_scroll(int(-1 * (ev.delta / 120)), 'units')
    canvas.bind_all('<MouseWheel>', _wheel)

    def _sync(ev):
        canvas.itemconfigure('all', width=ev.width)
    canvas.bind('<Configure>', _sync)
    return container, canvas, inner


class App(tk.Tk):
    CARD_W = 212          # 卡片宽度
    CARD_H = 80           # 卡片高度
    GAP    = 12           # 卡片间距

    def __init__(self):
        super().__init__()
        try:
            ver = server.get_version()['version']
        except Exception:
            ver = '0.0.0'
        self._app_version = ver
        self.title('{0} v{1}'.format(APP_TITLE, ver))
        self.geometry('980x700')
        self.minsize(760, 560)
        self.configure(bg=BG)

        self._active_run = None      # (kind, run_id, log_view)
        self._last_off = 0
        self._ui_q = queue.Queue()   # 后台线程 → 主线程安全通道
        self._hover_pid = None       # 当前 hover 的包 ID
        self._card_canvases = {}     # pid → canvas（hover 局部重绘）

        global FONT
        FONT = self._pick_main_font() or FONT

        self._icon_font = self._pick_icon_font()

        self._style_setup()
        self._build_layout()
        self._load_all()

        self._poll_interval = 350
        self.after(200, self._poll)
        self.after(200, self._poll_ui_q)
        self.protocol('WM_DELETE_WINDOW', self._on_close)

        if os.environ.get('ONECLICK_AUTOTEST') == '1':
            self.after(300, self._autotest)

    # ------------------------------------------------------------------ 字体
    def _pick_main_font(self):
        try:
            fams = set(tkfont.families())
        except Exception:
            fams = set()
        for name in FONT_CANDIDATES:
            if name in fams:
                return name
        return None

    # ------------------------------------------------------------------ 图标字体
    def _pick_icon_font(self):
        try:
            fams = set(tkfont.families())
        except Exception:
            fams = set()
        for name in ICON_FONT_CANDIDATES:
            if name in fams:
                return name
        return ICON_FONT_CANDIDATES[0]

    # ------------------------------------------------------------------ 自动验收
    def _autotest(self):
        _dbg('autotest: start migrate-list DryRun')
        opts = {'dryRun': True, 'skipChoco': True, 'onlyPackages': True}
        exported = os.path.join(server.CONFIG_DIR, 'winget-packages.exported.txt')
        if os.path.isfile(exported):
            opts['listFile'] = exported
        try:
            run = server.start_run('setup', {'options': opts})
        except Exception as e:
            _dbg('autotest: start failed: %s' % e)
            self.destroy()
            return

        def poll():
            snap = server.get_run(run['id'])
            if snap and snap['status'] != 'running':
                _dbg('autotest: DONE status=%s exit=%s lines=%d'
                     % (snap['status'], snap['exit_code'], len(snap['lines'])))
                self.destroy()
                return
            self.after(400, poll)
        self.after(400, poll)

    # ------------------------------------------------------------------ 样式
    def _style_setup(self):
        style = ttk.Style(self)
        try:
            style.theme_use('clam')
        except Exception:
            pass
        style.configure('.', background=BG, foreground=TEXT, font=(FONT, FS))
        style.configure('TFrame', background=BG)
        style.configure('TLabel', background=BG, foreground=TEXT)
        style.configure('TScrollbar', background=CARD, troughcolor=BG, arrowcolor=DIM)
        style.configure('Vertical.TScrollbar', background=CARD, troughcolor=BG)

    # ------------------------------------------------------------------ 布局
    def _build_layout(self):
        # ===== 顶栏 =====
        topbar = tk.Frame(self, bg=TOPBAR, highlightthickness=0)
        topbar.pack(side='top', fill='x')
        tk.Frame(self, bg=DIVIDER, height=1).pack(side='top', fill='x')

        app_icon = tk.Label(topbar, text=ICO['sync'], bg=TOPBAR, fg=ACCENT,
                            font=(self._icon_font, 15))
        app_icon.pack(side='left', padx=(18, 8), pady=12)
        tk.Label(topbar, text=APP_TITLE, bg=TOPBAR, fg=TEXT,
                 font=(FONT, 12, 'bold')).pack(side='left')
        self.top_version_var = tk.StringVar(value='v' + self._app_version)
        tk.Label(topbar, textvariable=self.top_version_var, bg=TOPBAR, fg=DIM,
                 font=(FONT, 9)).pack(side='left', padx=8)

        # 顶栏右侧：环境状态 + 关于
        self.top_state_var = tk.StringVar(value='')
        tk.Label(topbar, textvariable=self.top_state_var, bg=TOPBAR, fg=DIM,
                 font=(FONT, 9)).pack(side='right', padx=18)
        self.about_btn = tk.Button(topbar, text='  ' + ICO['info'] + '  关于',
                                   bg=TOPBAR, fg=DIM, relief='flat', bd=0,
                                   activebackground=BTN_HOVER, activeforeground=TEXT,
                                   font=(FONT, 9), padx=10, pady=4,
                                   command=self._show_about)
        self.about_btn.pack(side='right', padx=(0, 8), pady=8)

        # ===== 主内容（标题 + 工具栏 + 卡片 + 操作条）=====
        body = tk.Frame(self, bg=BG)
        body.pack(side='top', fill='both', expand=True, padx=26, pady=(18, 0))

        # -- 标题区 --
        tk.Label(body, text='迁移已安装的软件', bg=BG, fg=TEXT,
                 font=(FONT, 26, 'bold')).pack(anchor='w')
        tk.Label(body, text='导出当前电脑上已安装的软件，在任何新电脑上从网络一键装回。',
                 bg=BG, fg=DIM, font=(FONT, 12)).pack(anchor='w', pady=(4, 0))

        # -- 工具栏 --
        toolbar = tk.Frame(body, bg=BG)
        toolbar.pack(fill='x', pady=(18, 10))

        def _tool_btn(text, cmd, icon=None, primary=False, cta=False, side='left'):
            label = ('  ' + icon + '  ' if icon else '  ') + text + '  '
            if cta:
                bg, hv, fg = CTA, CTA_HV, '#000000'
            elif primary:
                bg, hv, fg = BTN_BG, BTN_HV, '#FFFFFF'
            else:
                bg, hv, fg = CARD, BTN_HOVER, TEXT
            b = tk.Button(toolbar, text=label, relief='flat', bd=0,
                          bg=bg, fg=fg,
                          activebackground=hv, activeforeground=fg,
                          font=(FONT, 9), padx=12, pady=5,
                          highlightthickness=1,
                          highlightbackground=BORDER if not (primary or cta) else bg,
                          cursor='hand2', command=cmd)
            b.pack(side=side, padx=(0 if side == 'left' else 8, 8))
            return b

        _tool_btn('刷新', self._load_cards, icon=ICO['refresh'])
        _tool_btn('全选', self._select_all_true)
        _tool_btn('全不选', self._select_all_false)
        self.sel_var = tk.StringVar(value='已选 0 / 0')
        tk.Label(toolbar, textvariable=self.sel_var, bg=BG, fg=DIM,
                 font=(FONT, 10)).pack(side='left', padx=6)
        _tool_btn('导出本机已装软件', self._start_export,
                  icon=ICO['upload'], cta=True, side='right')

        # -- 卡片区（可滚动）--
        self.card_container, self.card_canvas, self.card_inner = make_scrollable_frame(body)
        self.card_container.pack(fill='both', expand=True)
        self.card_inner.bind('<Configure>', self._reflow_cards)

        self._empty_hint = None

        # -- 底部操作条 --
        action = tk.Frame(body, bg=BG)
        action.pack(fill='x', pady=(14, 6))

        self.dry_var = tk.BooleanVar(value=False)
        dry_cb = tk.Checkbutton(action, text='演练模式（只预览不真装）',
                                variable=self.dry_var, bg=BG, fg=DIM,
                                activebackground=BG, activeforeground=TEXT,
                                selectcolor=BG, font=(FONT, 9), relief='flat',
                                highlightthickness=0)
        dry_cb.pack(side='left', padx=2)

        self.install_btn = tk.Button(action, text='  ' + ICO['download'] + '  从网络下载安装  ',
                                     bg=BTN_BG, fg='#FFFFFF', relief='flat', bd=0,
                                     activebackground=BTN_HV, activeforeground='#FFFFFF',
                                     font=(FONT, 12, 'bold'), padx=26, pady=10,
                                     highlightthickness=1, highlightbackground=BTN_BG,
                                     cursor='hand2', command=self._start_install)
        self.install_btn.pack(side='right', padx=(8, 0))

        self.action_hint = tk.StringVar(value='请先导出，或直接勾选要安装的软件')
        tk.Label(action, textvariable=self.action_hint, bg=BG, fg=FAINT,
                 font=(FONT, 9)).pack(side='right', padx=10)

        # ===== 底部日志区（可折叠）=====
        log_bar = tk.Frame(self, bg=BG)
        log_bar.pack(side='bottom', fill='x', padx=26, pady=(4, 10))
        self.log_collapsed = False
        self.log_toggle_var = tk.StringVar(value='进度日志   ▼')
        tk.Button(log_bar, textvariable=self.log_toggle_var, bg=BG, fg=DIM,
                  relief='flat', bd=0, activebackground=BG, activeforeground=TEXT,
                  font=(FONT, 9, 'bold'), anchor='w', padx=0, pady=2,
                  command=self._toggle_log).pack(side='left')
        tk.Button(log_bar, text='清空', bg=BG, fg=FAINT, relief='flat', bd=0,
                  activebackground=BG, activeforeground=TEXT,
                  font=(FONT, 8), padx=6, command=self._clear_log).pack(side='right')

        self.log_view = LogView(self, height=7)
        self.log_view.pack(side='bottom', fill='x', padx=26, pady=(0, 10))
        self.log_view.write('欢迎使用。点「导出本机已装软件」开始，或直接在卡片中勾选要安装的软件。\n')

        # 初始加载
        self._load_cards()

    # ------------------------------------------------------------- 卡片网格
    def _load_cards(self, *_):
        try:
            data = server.read_list('exported')
        except Exception:
            data = {'items': []}
        items = [it for it in data.get('items', []) if it['type'] == 'pkg']
        self._card_items = items
        self._card_vars = {}
        self._render_cards()

    def _render_cards(self):
        for w in self.card_inner.winfo_children():
            w.destroy()
        self._card_canvases = {}
        self._empty_hint = None
        items = getattr(self, '_card_items', [])
        if not items:
            hint = tk.Label(self.card_inner, text='还没有迁移清单。\n点右上角「导出本机已装软件」扫描当前电脑。',
                            bg=BG, fg=FAINT, font=(FONT, 11), justify='left')
            hint.grid(row=0, column=0, sticky='w', pady=20)
            self._empty_hint = hint
            self.sel_var.set('已选 0 / 0')
            return
        self._reflow_cards()
        self._update_sel_count()

    def _reflow_cards(self, *_):
        """按容器宽度重排卡片（grid 换行）。"""
        if not getattr(self, '_card_items', None):
            return
        inner = self.card_inner
        try:
            width = inner.winfo_width()
        except Exception:
            width = 760
        cols = max(1, (width + self.GAP) // (self.CARD_W + self.GAP))
        for w in inner.winfo_children():
            w.destroy()
        for i, it in enumerate(self._card_items):
            pid = it['id']
            var = self._card_vars.get(pid)
            if var is None:
                var = tk.BooleanVar(value=bool(it.get('enabled', True)))
                self._card_vars[pid] = var
            card = tk.Canvas(inner, width=self.CARD_W, height=self.CARD_H,
                             bg=BG, highlightthickness=0, bd=0, cursor='hand2')
            card.bind('<Button-1>', lambda e, p=pid: self._toggle_card(p))
            card.bind('<Enter>', lambda e, p=pid: self._card_hover(p, True))
            card.bind('<Leave>', lambda e, p=pid: self._card_hover(p, False))
            card.grid(row=i // cols, column=i % cols, padx=self.GAP // 2, pady=self.GAP // 2)
            self._card_canvases[pid] = card
            self._draw_card(card, it, var.get(), pid == self._hover_pid)

    def _draw_card(self, cv, it, selected, hover=False):
        cv.delete('all')
        W, H = self.CARD_W, self.CARD_H
        pid = it['id']
        name = display_name(pid)
        ver = it.get('version') or ''

        # 卡片背景 + 边框（扁平：无阴影，靠边框与留白建立层级）
        if selected:
            fill = '#DCEBFA' if hover else SEL_BG
            round_rect(cv, 1, 1, W - 1, H - 1, r=12, fill=fill,
                       outline=BORDER_ACT, width=1.8)
        else:
            fill = SEL_HV if hover else CARD
            outline = '#C7C7CC' if hover else BORDER
            round_rect(cv, 1, 1, W - 1, H - 1, r=12, fill=fill,
                       outline=outline, width=1)

        # 图标方块（按软件分类着色：浏览器蓝/通讯绿/编辑器紫/开发橙/文档红/工具灰）
        ic = icon_name_for(pid)
        tile_bg = _ICON_TILE_BG.get(ic, ICON_TILE)
        tile_fg = _ICON_TINT.get(ic, ACCENT)
        round_rect(cv, 14, 14, 46, 46, r=10, fill=tile_bg, outline='')
        cv.create_text(30, 30, text=icon_char(ic), font=(self._icon_font, 16), fill=tile_fg)

        # 名称（截断）
        max_w = W - 56 - 18
        disp = name if len(name) <= 14 else name[:13] + '…'
        cv.create_text(56, 24, text=disp, anchor='w', font=(FONT, 10, 'bold'), fill=TEXT)

        # 副行：版本 / 包 ID
        sub = pid if not ver else '{0}  ·  v{1}'.format(pid, ver)
        if len(sub) > 22:
            sub = sub[:21] + '…'
        cv.create_text(56, 46, text=sub, anchor='w', font=(MONO, 8), fill=DIM)

        # 右上角勾选圆
        cx, cy, r = W - 17, 17, 8.5
        if selected:
            cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=ACCENT, outline='')
            cv.create_line(cx - 3.5, cy, cx - 1, cy + 3.5, cx + 4.5, cy - 3.5,
                           fill='#FFFFFF', width=1.8, capstyle='round',
                           joinstyle='round')
        else:
            cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=CARD,
                           outline=BORDER, width=1.2)

    def _card_hover(self, pid, on):
        self._hover_pid = pid if on else None
        cv = self._card_canvases.get(pid)
        if cv is None:
            return
        it = next((x for x in getattr(self, '_card_items', []) if x['id'] == pid), None)
        if it is None:
            return
        var = self._card_vars.get(pid)
        self._draw_card(cv, it, bool(var and var.get()), on)

    def _toggle_card(self, pid):
        var = self._card_vars.get(pid)
        if var is None:
            return
        var.set(not var.get())
        # 卡片数量少（≤31），整批重绘代价可忽略且实现最稳
        self._render_cards()
        self._update_sel_count()

    def _select_all_true(self):
        for v in self._card_vars.values():
            v.set(True)
        self._render_cards()

    def _select_all_false(self):
        for v in self._card_vars.values():
            v.set(False)
        self._render_cards()

    def _update_sel_count(self):
        n_sel = sum(1 for v in self._card_vars.values() if v.get())
        n_tot = len(self._card_vars)
        self.sel_var.set('已选 {0} / {1}'.format(n_sel, n_tot))
        if n_sel == 0:
            self.action_hint.set('勾选要安装的软件，或点「全选」')
        else:
            self.action_hint.set('将安装 {0} 个软件'.format(n_sel))

    def _selected_listfile(self):
        """按勾选状态生成安装清单：全选 → 原清单；部分 → 临时清单；无 → None。"""
        items = getattr(self, '_card_items', [])
        if not items:
            return None
        selected = [it for it in items
                    if self._card_vars.get(it['id']) and self._card_vars[it['id']].get()]
        if not selected:
            return None
        if len(selected) == len(items):
            return server.LISTS['exported']
        lines = []
        for it in selected:
            line = it['id']
            if it.get('version'):
                line += '@' + it['version']
            if it.get('comment'):
                line += ' # ' + it['comment']
            lines.append(line)
        tmp = os.path.join(server.CONFIG_DIR, '_migrate_selection.txt')
        try:
            with open(tmp, 'w', encoding='utf-8-sig', newline='\n') as f:
                f.write('\n'.join(lines))
        except Exception:
            return None
        return tmp

    # ------------------------------------------------------------- 动作
    def _start_export(self):
        self.log_view.write('\n▶ 正在扫描本机已装软件…\n')
        self.about_btn.configure(state='disabled')
        try:
            run = server.start_run('export', {'options': {}})
        except Exception as e:
            messagebox.showerror(APP_TITLE, '启动导出失败：\n%s' % e)
            self.about_btn.configure(state='normal')
            return
        self._attach_run('export', run['id'], self.log_view)

    def _start_install(self):
        list_file = self._selected_listfile()
        if not list_file:
            messagebox.showwarning(APP_TITLE, '请至少勾选一个要安装的软件。\n'
                                   '（点击卡片选择，或点「全选」）')
            return
        n_sel = sum(1 for v in self._card_vars.values() if v.get())
        opts = {'dryRun': self.dry_var.get(),
                'skipChoco': True,
                'onlyPackages': True,
                'listFile': list_file}
        mode = '（演练）' if opts['dryRun'] else ''
        self.log_view.write('\n▶ 开始%s安装 %d 个软件…\n' % (mode, n_sel))
        try:
            run = server.start_run('setup', {'options': opts})
        except Exception as e:
            messagebox.showerror(APP_TITLE, '启动安装失败：\n%s' % e)
            return
        self._attach_run('setup', run['id'], self.log_view)

    def _attach_run(self, kind, run_id, log_view):
        self._active_run = (kind, run_id, log_view)
        self._last_off = 0
        self.install_btn.configure(state='disabled')

    def _toggle_log(self):
        self.log_collapsed = not self.log_collapsed
        if self.log_collapsed:
            self.log_view.pack_forget()
            self.log_toggle_var.set('进度日志   ▶')
        else:
            self.log_view.pack(side='bottom', fill='x', padx=26, pady=(0, 10))
            self.log_toggle_var.set('进度日志   ▼')

    def _clear_log(self):
        self.log_view.clear()

    # ------------------------------------------------------------- 轮询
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
                        log_view.write('\n{0}（退出码 {1}）\n'.format(
                            '✔ 完成' if ok else '✘ 出错',
                            code if code is not None else '-'))
                        self.install_btn.configure(state='normal')
                        self.about_btn.configure(state='normal')
                        self._active_run = None
                        if kind == 'export':
                            if ok:
                                self._ui_q.put(self._on_export_done)
                            else:
                                self.action_hint.set('导出失败，见日志')
                        if kind == 'setup' and ok:
                            self.action_hint.set('全部完成 ✓')
        finally:
            self.after(self._poll_interval, self._poll)

    def _on_export_done(self):
        self._load_cards()
        n = sum(1 for it in getattr(self, '_card_items', []) if it.get('enabled', True))
        self.action_hint.set('已导出本机 {0} 个软件，勾选后即可安装'.format(n))
        self._update_sel_count()
        self._load_state_bg()

    def _poll_ui_q(self):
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

    # ------------------------------------------------------------- 后台加载
    def _load_all(self):
        threading.Thread(target=self._load_state_bg, daemon=True).start()

    def _load_state_bg(self):
        try:
            s = server.get_state()
        except Exception:
            s = None
        if not s:
            return

        def apply():
            parts = []
            if s['admin']:
                parts.append(ICO['shield'] + ' 管理员')
            else:
                parts.append('非管理员')
            parts.append('winget ' + (s['winget'] or '缺失').strip())
            self.top_state_var.set('  |  '.join(parts))
            if not getattr(self, '_card_items', None) and s['lists']['exported']['total']:
                self._load_cards()
        self._ui_q.put(apply)

    # ------------------------------------------------------------- 关于
    def _show_about(self):
        try:
            ver = server.get_version()
        except Exception:
            ver = {}
        win = tk.Toplevel(self)
        win.title('关于')
        win.configure(bg=CARD)
        win.geometry('480x430')
        win.minsize(440, 380)
        win.transient(self)
        win.grab_set()

        head = tk.Frame(win, bg=CARD)
        head.pack(fill='x', padx=28, pady=(24, 4))
        tk.Label(head, text=ICO['sync'], bg=CARD, fg=ACCENT,
                 font=(self._icon_font, 22)).pack(side='left', padx=(0, 12))
        tk.Label(head, text=ver.get('name', APP_TITLE), bg=CARD, fg=TEXT,
                 font=(FONT, 17, 'bold')).pack(side='left')
        tk.Label(head, text='v' + (ver.get('version') or '0.0.0'), bg=CARD, fg=ACCENT,
                 font=(FONT, 13, 'bold')).pack(side='left', padx=10)

        if ver.get('summary'):
            tk.Label(win, text=ver['summary'], bg=CARD, fg=DIM, font=(FONT, 9),
                     justify='left', wraplength=420, anchor='w').pack(anchor='w', padx=28, pady=(0, 12))

        info = tk.Frame(win, bg=BG, highlightthickness=1, highlightbackground=BORDER)
        info.pack(fill='x', padx=28, pady=4)
        rows = [
            ('版本号', ver.get('version') or '-'),
            ('上一版本', ver.get('previous_version') or '-'),
            ('发布日期', ver.get('release_date') or '未发布'),
        ]
        for i, (k, v) in enumerate(rows):
            tk.Label(info, text=k, bg=BG, fg=FAINT, font=(FONT, 9)).grid(
                row=i, column=0, sticky='w', padx=(14, 24), pady=6)
            tk.Label(info, text=v, bg=BG, fg=TEXT, font=(FONT, 9)).grid(
                row=i, column=1, sticky='w', pady=6)
        info.columnconfigure(1, weight=1)

        tk.Label(win, text='最近变更（CHANGELOG.md）', bg=CARD, fg=DIM,
                 font=(FONT, 9)).pack(anchor='w', padx=28, pady=(12, 2))

        txt = tk.Text(win, bg=BG, fg=TEXT, insertbackground=TEXT, relief='flat',
                      font=(MONO, 8), wrap='word', padx=12, pady=10, height=12,
                      highlightthickness=1, highlightbackground=BORDER)
        sb = ttk.Scrollbar(win, orient='vertical', command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        txt.pack(side='left', fill='both', expand=True, padx=(28, 0), pady=(0, 24))
        sb.pack(side='right', fill='y', pady=(0, 24), padx=(0, 24))
        txt.insert('1.0', _read_changelog_head())
        txt.configure(state='disabled')

    # ------------------------------------------------------------- 关闭
    def _on_close(self):
        try:
            self.destroy()
        except Exception:
            pass


_DEBUG_LOG = os.path.join(ROOT, 'gui-debug.log')


def _read_changelog_head(lines=40):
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
    if not os.environ.get('ONECLICK_AUTOTEST') and not os.environ.get('ONECLICK_DEBUG'):
        return
    try:
        with open(_DEBUG_LOG, 'a', encoding='utf-8') as f:
            f.write(msg + '\n')
    except Exception:
        pass


def main():
    try:
        _dbg('main: start, frozen=%s' % getattr(sys, 'frozen', False))
        app = App()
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
