# 更新日志

本文件记录「一键迁移工具」的所有显著变更。
遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)（主.次.补丁）。

## [1.3.0] - 2026-08-21

### 变更（WebView2 现代前端重构）

- **技术底座升级**：桌面窗口从 tkinter 重构为**内嵌 WebView2 + 现代 Web 前端**（pywebview 封装，Win10/11 自带运行时）；前端布局与交互参考业内最佳实践（Linear / Raycast / PowerToys 风格）——侧边导航 + 顶栏状态 + 主内容区
- **全新信息架构**：三步迁移向导（①导出已装软件 → ②勾选软件卡片 → ③从网络下载安装）+ 软件清单概览 + 运行日志视图
- **现代交互**：卡片网格响应式布局、搜索过滤（`Ctrl+F`）、全选（`Ctrl+A`）、键盘导航（`Ctrl+1/2/3`）、mac 风格开关、Toast 通知、骨架屏加载、空/错误状态、深色模式自适应
- **前端能力增强**：软件卡片显示分类着色图标 / 名称 / 包 ID / 版本；勾选结果直接生成临时迁移清单（不触碰原始清单文件）；日志面板红黄绿圆点 + 实时流式输出
- **工程调整**：新增 `web/app.py`（pywebview 桌面入口），移除 `web/gui.py`（tkinter 旧入口）；`build_exe.bat` 更新为打包 app.py；exe 体积约 17 MB
- **可访问性打磨**：CSS 变量精简收敛；全部可操作控件统一 `:focus-visible` 焦点环（WCAG 2.2）；前端交互经 jsdom 自动化测试全量验证（20 项断言：勾选 / Shift 范围多选 / 全选 / localStorage 持久化 / 确认模态 / 安装队列失败重试 / aria 无障碍属性）

### 新增（v1.3.0）

- **发现引擎升级**：导出引擎从 `winget export`（仅发现 49 项）升级为 `winget list` 全量扫描（发现 108+ 项），新增非托管参考清单 `winget-packages.unmanaged.txt`
- **参考清单精简**：非托管参考清单只保留桌面用户应用，排除系统组件/驱动/运行时/Windows 内置
- **桌面应用映射**：厂商安装器/商店应用（ARP/MSIX）自动映射到 winget 对应包并并入主迁移清单——Google Chrome→`Google.Chrome`、Brave→`Brave.Brave`、Clash Verge→`ClashVergeRev.ClashVergeRev`、TradingView→`TradingView.TradingViewDesktop`、Notepad--→`ndd.Notepad--`、Power Automate→`Microsoft.PowerAutomateDesktop`、微信→`Tencent.WeChat.Universal`；迁移清单覆盖 **31 → 37 个**，参考清单仅保留无法映射的 17 项
- **迁移清单卡片化**：一键迁移页以卡片形式列出已装软件，支持手动勾选/取消、全选/全不选，只安装勾选的软件

### 变更（macOS 极简风格重构）

- **前端全面升级**：桌面窗口重绘为 macOS 极简风格（苹果灰白 / 大留白 / 圆角卡片 / 苹果蓝强调）
- **高清矢量图标**：改用 Windows 内置 Segoe Fluent Icons / Segoe MDL2 Assets 字形字体，无损缩放
- **服务全面精简**：界面移除系统配置、Docker 服务、软件升级、软件搜索、工具自更新等杂项，聚焦「迁移已安装软件」单一主流程；`server.py` 同步移除相关后端路由与函数
- **设计系统校准**：依据 GitHub 安装的前端设计技能（ui-ux-pro-max，Flat Design 原则）校准设计 token——背景 `#F5F5F7` / 苹果蓝 `#0071E3` / iOS 系统色（绿·红·橙），扁平无阴影、排版主导、图标驱动
- **分类图标着色**：软件卡片图标方块按类型着色（浏览器蓝 / 通讯绿 / 编辑器紫 / 开发橙 / 文档红 / 工具灰）
- **交互反馈**：卡片悬停高亮与边框加深；次按钮细边框分层、主按钮纯色苹果蓝
- **字体优化**：优先 Segoe UI Variable（SF Pro 观感），自动回退 Segoe UI / 微软雅黑

## [Unreleased]

## [1.1.0] - 2026-08-19

### 新增

- 版本管理规范与发版工作流：`VERSIONING.md`（SemVer + Keep a Changelog + 提交规范 + 发版流程）
- 版本基础设施：`version.json`（唯一版本源）+ `CHANGELOG.md`（变更日志）
- 自动发版脚本：`release.ps1`（bump 版本 → 更新清单与日志 → 构建 → git 提交 + 打 tag）
- 工具自身版本管理：窗口标题 / 状态栏显示版本号；「关于 / 版本」对话框（版本、变更、工作流入口）
- 软件升级管理：「软件升级」页检测本机可升级软件（当前 → 最新版本），一键升级全部 / 选中批量升级

## [1.2.0] - 2026-08-19

### 新增（v1.2.0 软件维护增强，已完成待发版）

- **工具自更新**：「关于 / 版本」对话框检查更新 → 下载 → 应用并重启（更新源通过 version.json 的 `update_url` 或环境变量 `ONECLICK_UPDATE_URL` 配置）
- **软件搜索**：`winget search` 集成到「软件清单」页，搜索结果可一键添加到清单
- **迁移清单版本策略**：清单支持 `包ID@版本` 锁定/指定版本，安装时按锁定版本执行
- **系统配置扩展**：新增「桌面 / 系统 / 更新 / 锁屏」4 组 11 项微调（配置项总数 11 → 22）

## [Unreleased]

### 升级（v1.3.0 发现引擎升级）

- **发现引擎升级**：`Export-CurrentApps.ps1` 改用 `winget list` 全量扫描——发现本机已装应用数从旧引擎的 **49 项提升到 108+ 项**（旧引擎用 `winget export` 仅能识别 winget 源包，漏掉厂商安装器和商店应用）
- **参考清单（新增）**：`config/winget-packages.unmanaged.txt` 列出厂商安装器（ARP）和商店 MSIX 的**桌面用户应用**（Chrome / Brave / 火绒 / Clash / TradingView 等 25 项），已排除系统组件 / 驱动 / 运行时 / Windows 内置应用
- **解析健壮性**：支持单空格列分隔、`>版本` 前缀、数字开头包 ID（`7zip.7zip`）、含中文名称
- **修复**：PS 5.1 下 winget stdout 中文乱码（`Console.OutputEncoding = UTF-8`）
- **迁移清单卡片**：「一键迁移」第 2 步以卡片形式列出迁移清单软件，支持手动勾选/取消、全选/全不选；安装只装勾选的软件（全选直接使用原清单，部分选择自动生成临时清单）

## [1.0.0] - 2026-08-19

首个可交付版本：Windows 重装后一键迁移当前电脑软件、从网络自动下载安装。

### 新增

- **脚本引擎**：winget / Chocolatey 批量静默安装（幂等、失败续跑、汇总报告）
- **系统配置**：Configure-System.ps1 开关模板（任务栏 / 隐私 / 资源管理器 / 性能），默认全关
- **清单导出**：Export-CurrentApps.ps1 从当前机器导出已装 winget 应用
- **开发服务**：Docker Compose 模板（PostgreSQL / MySQL / Redis / RabbitMQ）
- **Web 控制面板**：本地 REST API + 单页前端（软件清单 / 一键安装 / 系统配置 / Docker / 导出 / 日志）
- **原生桌面窗口**：tkinter GUI，双击 exe 即用（--noconsole 无命令行黑窗）
- **一键迁移**：默认首页两步向导——旧电脑导出本机已装软件 → 新电脑从网络下载安装
- **安装清单来源**：预设清单 / 迁移清单可切换，导出后自动联动

### 修复

- PyInstaller --noconsole 下 PowerShell 子进程句柄挂起问题（stdin=DEVNULL + CREATE_NO_WINDOW）
- 后端 /api/runs/{id} 路由解析错误
- PowerShell 5.1 对无 BOM UTF-8 脚本的 GBK 误读（脚本统一 UTF-8 BOM）



