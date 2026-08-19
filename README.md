# 一键迁移工具（Windows 重装初始化）

电脑重装系统后，**一键批量安装常用软件 + 启动开发服务**的轻量工具。
基于微软官方 winget 包管理器 + PowerShell 脚本，清单即代码、可纳入 git 管理。

> 技术选型背景：GitHub 调研结论见 `GitHub调研报告-重装后快速安装软件与服务的方案.md`。
> 核心思路 = winget 清单（装软件）+ Docker Compose（装服务）+ 脚本编排（一键化）。

---

## ✨ 功能特性

- **一键迁移（核心）**：默认首页即迁移向导——旧电脑一键导出**本机已装软件**清单，新电脑选择"迁移清单"从**网络自动下载安装**（winget 官方源）
- **一键安装**：`.\setup.ps1` 读取清单，自动批量静默安装软件
- **原生桌面窗口**：双击 `一键迁移工具.exe` 弹出独立应用窗口，全部操作可视化，无命令行、无浏览器依赖
- **幂等安全**：重复运行安全，已安装的软件自动跳过
- **清单导出（发现引擎 v1.3.0）**：`winget list` 全量扫描（可发现 108+ 项，旧引擎仅 49 项）→ 生成主迁移清单 + 非托管参考清单（ARP/MSIX 应用），重装后一键装回
- **软件升级**：检测本机已装软件的新版本，一键升级全部 / 选中批量升级
- **工具自更新**：「关于」对话框检查新版本 → 下载 → 应用并重启（更新源可配置）
- **软件搜索**：在「软件清单」页用 `winget search` 搜索官方源软件，一键加入清单
- **迁移版本策略**：清单支持 `包ID@版本` 锁定安装指定版本
- **版本管理**：SemVer 版本号 + 变更日志 + 自动发版脚本（`release.ps1`），打包自动嵌入版本
- **开发服务**：附赠 Docker Compose 模板（PostgreSQL / MySQL / Redis / RabbitMQ），一条命令拉起
- **系统配置**：可选的 Windows 微调项模板（8 组 22 项），默认全关，按需开启
- **容错继续**：单个软件安装失败不影响后续，最后输出汇总报告

---

## 📁 目录结构

```
一键迁移工具/
├── setup.ps1                        # 主入口：一键执行（脚本引擎）
├── release.ps1                      # 自动发版：bump 版本 → 变更日志 → 构建 → git tag
├── 一键迁移工具.exe                  # 桌面窗口版（双击即用，PyInstaller 单文件）
├── build_exe.bat                    # 重新打包 exe 的脚本
├── VERSIONING.md                    # 版本管理与发版工作流规范（SemVer + 变更日志）
├── version.json                     # 版本唯一事实源（GUI / 构建 / 发版读取）
├── CHANGELOG.md                     # 变更日志（Keep a Changelog）
├── docs/
│   └── ROADMAP.md                   # 升级路线图（各版本功能规划）
├── web/
│   ├── server.py                    # 核心引擎封装（脚本调用 / 清单读写 / 运行任务 / 升级检测）
│   ├── gui.py                       # 原生桌面窗口（tkinter，零依赖）
│   └── static/index.html            # Web 面板前端（可选，python web/server.py 使用）
├── config/
│   ├── winget-packages.txt          # winget 软件清单（主要维护这个）
│   ├── winget-packages.exported.txt # 导出脚本自动生成的清单（可替代手写）
│   ├── choco-packages.txt           # Chocolatey 扩展清单（可选）
│   └── system-config.json           # 面板保存的系统配置开关（安装时应用）
├── scripts/
│   ├── common.ps1                   # 共享函数库
│   ├── Install-WingetPackages.ps1   # 批量安装 winget 包
│   ├── Install-ChocoPackages.ps1    # 批量安装 choco 包（可选）
│   ├── Export-CurrentApps.ps1       # 导出当前已装软件清单
│   ├── Update-Packages.ps1          # 升级已装 winget 软件（从网络下载）
│   └── Configure-System.ps1         # 系统配置模板（默认全关）
└── compose/
    └── docker-compose.yml           # 开发服务（数据库/缓存/消息队列）
```

---

## 🚀 快速开始

### 第 1 步：准备清单

编辑 `config\winget-packages.txt`，每行一个 winget 包 ID（`#` 开头为注释，`[分组]` 为标题）：

```txt
[浏览器]
Google.Chrome
Mozilla.Firefox

[开发工具]
Git.Git
Microsoft.VisualStudioCode
```

> 找不到想要的包 ID？运行 `winget search <关键词>` 查询。

### 第 2 步：一键安装

打开 **PowerShell**（建议 PowerShell 7；部分软件需**管理员身份**），进入项目目录：

```powershell
.\setup.ps1
```

执行过程会依次：
1. 检测 winget（Win11 自带，Win10 需从 Microsoft Store 安装 App Installer）
2. 批量安装 `winget-packages.txt` 中的软件（已装自动跳过）
3. 若 `choco-packages.txt` 非空则安装 Chocolatey 包
4. 运行系统配置（默认全部关闭）

### 第 3 步：拉起开发服务（可选）

装好 Docker Desktop 后：

```powershell
docker compose -f compose\docker-compose.yml up -d
```

---

## 🖥 桌面窗口（推荐使用）

不想敲命令？双击 exe 弹出**独立应用窗口**，全部操作可视化。

### 方式一：双击 exe（零依赖，推荐）

项目根目录的 **`一键迁移工具.exe`** 已打包好（PyInstaller 单文件，约 11 MB，
`--noconsole` 打包，双击不弹命令行黑窗口）。

**双击运行**即弹出桌面窗口，内置八个页面：

| 页面 | 功能 |
|---|---|
| 🚀 一键迁移 | **默认首页**：旧电脑导出本机已装软件 → 新电脑选"迁移清单"从网络自动下载安装 |
| 📦 软件清单 | 切换 winget / Chocolatey / 导出清单，勾选启用的软件，可切到文本编辑，保存即写入配置文件 |
| ⚡ 一键安装 | 选择执行模式（完整安装 / 仅软件 / 仅配置）、清单来源（预设 / 迁移）、演练模式、跳过 Chocolatey，实时查看安装输出 |
| 🔄 软件升级 | 检测本机可升级软件（当前 → 最新版本），一键升级全部 / 选中批量升级，实时输出 |
| 🛠 系统配置 | 图形化开关 Windows 微调项（8 组 22 项：任务栏 / 隐私 / 资源管理器 / 性能 / 桌面 / 系统 / 更新 / 锁屏），保存后安装时自动应用 |
| 🔍 软件搜索 | 「软件清单」页搜索 winget 官方源软件，一键添加到清单 |
| 🔄 自更新 | 「关于 / 版本」对话框检查新版本、下载并应用重启 |
| 🐳 Docker 服务 | 查看 compose 容器状态，一键 up / pull / down |
| 📤 导出清单 | 把当前已装软件导出为清单，供重装后一键装回 |
| 📜 运行日志 | 查看 `setup.log` 完整日志 |

> 窗口底部状态栏显示当前版本号（如 `v1.0.0`）；左下角「ℹ️ 关于 / 版本」可查看版本信息与最近变更。

> ⚠️ exe 必须放在**项目根目录**（与 `setup.ps1`、`config\`、`scripts\`、`compose\`、`web\` 同级），
> 它通过自身所在位置定位这些资源。
>
> 重新打包：运行 `build_exe.bat`（自动安装 PyInstaller 并生成新版 exe）。

### 方式二：Python 源码运行（调试 / 二次开发）

```powershell
python web\gui.py          # 桌面窗口（与 exe 完全一致）
python web\server.py       # 或启动浏览器版面板：http://127.0.0.1:8787
```

### 说明

- **零第三方依赖**：GUI 基于 Python 内置 tkinter，无需浏览器、无需 WebView、离线可用。
- **管理员权限**：执行真实安装 / 系统配置需要管理员权限；窗口底部状态栏会显示"管理员 / 非管理员"。
- **演练模式**：安装前建议先勾选"演练模式"跑一次，确认将要执行的内容再正式安装。

---

## 🔁 一键迁移（推荐流程）

把**当前电脑上的软件**搬到新电脑，全程从网络自动下载安装：

### 方式一：桌面窗口（推荐）

1. **旧电脑**：打开 `一键迁移工具.exe` → 默认进入「🚀 一键迁移」页 → 点击 **📤 导出本机已装软件**
   - 自动扫描本机所有已装 winget 软件，生成迁移清单（自动排除运行时依赖包）
2. **拷走整个工具文件夹**（U 盘 / 网盘 / 私有 git 仓库）
3. **新电脑（重装后）**：打开 `一键迁移工具.exe` → 确认清单来源选「迁移清单」→ 在**迁移清单卡片**中勾选要安装的软件 → 点击 **⚡ 从网络下载安装**
   - **迁移清单卡片**：以卡片形式列出清单中所有软件（含版本锁定标记），可手动勾选/取消、全选/全不选；**安装只装勾选的软件**
   - 自动从 winget 官方源下载并安装所选软件，实时显示进度
   - 也可先勾选「演练模式」预览安装范围

### 方式二：命令行

```powershell
# 旧电脑：导出当前已装软件
.\scripts\Export-CurrentApps.ps1

# 新电脑：用导出的迁移清单安装（从网络下载）
.\setup.ps1 -ListFile .\config\winget-packages.exported.txt
```

导出结果写入 `config\winget-packages.exported.txt`；默认排除 VCRedist、.NET
运行时等依赖包。也可在「📦 软件清单」页的"导出清单"标签里增删后再安装。

---

## 🔄 软件升级

检测本机已装软件是否有新版本，从网络自动下载升级（**不改变迁移清单内容**）。

### 桌面窗口

进入「🔄 软件升级」页：
- 自动列出可升级软件（当前版本 → 最新版本）
- **⬆ 一键升级全部**：`winget upgrade --all`，串行静默升级
- **⬆ 升级选中**：多选后逐个升级（队列串行，实时日志）
- 升级完成后列表自动刷新

### 命令行

```powershell
# 升级本机全部可升级软件
.\scripts\Update-Packages.ps1

# 只升级指定包
.\scripts\Update-Packages.ps1 -Id Git.Git

# 只升级迁移清单中的软件
.\scripts\Update-Packages.ps1 -ListFile .\config\winget-packages.exported.txt

# 演练（只打印将升级的包）
.\scripts\Update-Packages.ps1 -DryRun
```

---

## 🔄 工具自更新（v1.2.0）

「ℹ️ 关于 / 版本」对话框内置更新检测：

1. 点「检查更新」→ 有新版本时显示"发现新版本 vX.Y.Z"
2. 点「下载更新」→ 下载新 exe（显示大小）
3. 点「应用并重启」→ 自动替换当前 exe 并重启

**更新源配置**：在 `version.json` 增加 `update_url` 字段指向远程 `version.json`（结构相同，可带 `exe_url` 指定下载地址），或设置环境变量 `ONECLICK_UPDATE_URL`。未配置更新源时检查会提示无法更新。

## 🔍 软件搜索（v1.2.0）

「📦 软件清单」页顶部搜索框输入关键词 → 「搜索」→ 结果列表可多选 → 「＋ 添加选中到清单」。搜索走 `winget search`（winget 官方源）。

## 🎯 迁移版本策略（v1.2.0）

清单行支持 `包ID@版本` 锁定安装指定版本：

```
7zip.7zip@26.02    # 锁定安装 26.02
Git.Git            # 不写版本，默认安装最新
```

「软件升级」功能始终取最新版本，与版本锁定互不影响。

---

## 🏷 版本管理与发版

工具自带**语义化版本管理**，规范见 `VERSIONING.md`。

- **版本唯一源**：`version.json`；GUI 窗口标题 / 状态栏 / 「关于」对话框均显示当前版本。
- **变更日志**：`CHANGELOG.md`（Keep a Changelog 风格），`[Unreleased]` 记录进行中变更。
- **升级路线图**：`docs/ROADMAP.md` 规划各版本功能（v1.1.0 已发布、v1.2.0 已完成待发版、v1.3.0 规划中）。

### 发版（自动执行完整流程）

```powershell
.\release.ps1 -Bump minor      # 1.0.0 -> 1.1.0（次版本，新功能）
.\release.ps1 -Bump patch      # 1.0.0 -> 1.0.1（补丁，修复）
.\release.ps1 -Bump major      # 1.0.0 -> 2.0.0（主版本，不兼容改动）
```

脚本自动：校验 git 工作区 → 升级 `version.json` → `[Unreleased]` 转正式版本条目 →
PyInstaller 构建 exe → git 提交 + 打 tag（`vX.Y.Z`）。

> `-DryRun` 只打印将执行的动作；`-SkipGit` 跳过 git 提交与打 tag。

---

## ⚙️ 常用参数

| 参数 | 说明 |
|---|---|
| `.\setup.ps1 -OnlyPackages` | 只装软件，跳过系统配置 |
| `.\setup.ps1 -OnlyConfig` | 只做系统配置 |
| `.\setup.ps1 -SkipConfig` | 跳过系统配置 |
| `.\setup.ps1 -SkipChoco` | 跳过 Chocolatey 扩展 |
| `.\setup.ps1 -DryRun` | 演练模式，只打印将执行的内容，不实际安装 |
| `.\setup.ps1 -ListFile <路径>` | 指定 winget 清单路径 |
| `.\setup.ps1 -LogFile <路径>` | 指定日志路径（默认 `setup.log`） |

---

## 🛠 系统配置（可选）

编辑 `scripts\Configure-System.ps1`，把需要的开关改为 `$true`：

```powershell
$cfg = @{
    Explorer = @{
        ShowFileExtensions   = $true   # 显示文件扩展名
        ShowHiddenFiles      = $true   # 显示隐藏文件
    }
    Privacy  = @{
        DisableAds          = $true   # 关闭开始菜单广告
    }
}
```

每项配置独立、可逆、可反复运行。

---

## 🐳 开发服务

`compose\docker-compose.yml` 内置常用服务，按需增删：

| 服务 | 端口 | 默认账号/密码 |
|---|---|---|
| PostgreSQL 16 | 5432 | dev / dev |
| MySQL 8 | 3306 | root / root（dev / dev） |
| Redis 7 | 6379 | 无 |
| RabbitMQ（含管理台） | 5672 / 15672 | dev / dev |

---

## 📝 注意事项

- **管理员权限**：部分软件安装需要管理员。如遇 access-denied，右键"以管理员身份运行" PowerShell 再执行。
- **PowerShell 版本**：推荐 PowerShell 7（winget 清单里已含 `Microsoft.PowerShell`）；Windows PowerShell 5.1 也可用。
- **幂等性**：脚本可反复运行，已装软件自动跳过，失败包最后汇总给出单独重装命令。
- **执行策略**：若提示禁止执行脚本，先运行 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`。
- **winget 源更新**：首次运行会自动接受包源协议（`--accept-source-agreements`）。
- **Chocolatey**：默认未使用；需要时先安装 Chocolatey，再在 `config\choco-packages.txt` 填包名。

---

## 🧩 扩展思路

- 把整个目录 `git init` 提交到私有仓库，新机器 `git clone` + `.\setup.ps1` 即完成初始化。
- 需要更多自动化（远程执行、多机管理）时，可升级为 Ansible（参考 `geerlingguy/mac-dev-playbook` 的思路）。
- 配置文件（PowerShell profile、VS Code settings 等）可用 [chezmoi](https://github.com/twpayne/chezmoi) 一并同步。
