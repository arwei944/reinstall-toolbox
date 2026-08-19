# GitHub 调研报告：电脑重装后快速安装常用软件与服务的方案

> 调研日期：2026-08-19
> 数据来源：GitHub REST API 实测（star 数为调研当日快照，经 `gh api` / `gh search` 双路径交叉验证）
> 目标场景：个人电脑重装系统后，快速批量装回常用软件 + 服务，尽可能无人值守

---

## 一、结论摘要（TL;DR）

GitHub 上**有大量成熟的类似项目**，主流做法高度趋同，本质上是三种能力的组合：

1. **包管理器批量安装软件** —— Windows 用 winget / Chocolatey / Scoop；macOS 用 Homebrew（brew bundle + cask + mas）。
2. **配置迁移** —— 用 git + dotfiles 工具（chezmoi / yadm / stow）把配置文件同步到新机器。
3. **"一键化"胶水脚本** —— 把以上命令收敛成 1~2 条命令执行的脚本/playbook。

**没有哪个通用项目能"开箱即用"直接满足个人需求**，社区共识是自己维护一个"清单文件 + 脚本"的仓库（这也是最推荐的路径）：

- **Windows**：`winget export` 导出的清单 + 一个 `setup.ps1`；要无人值守重启续装就叠 Boxstarter + Chocolatey。
- **macOS**：一份 `Brewfile`（brew + cask + mas）+ `setup.sh`。
- **服务**：开发服务用 Docker Compose 的 `compose.yaml` 一次性拉起；本地调试服务可用 DevBox / mise。

---

## 二、Windows 平台方案

### 2.1 包管理器（三选一或混用）

| 方案 | 仓库 | Star | 特点 | 批量安装 |
|---|---|---|---|---|
| **winget**（微软官方） | microsoft/winget-cli（26.3k） | Win11 自带、生态最大 | `winget export` / `winget import`，官方内置导入导出；支持 `winget configure`（DSC） |
| **Chocolatey** | chocolatey/choco（11.5k） | 企业级成熟、静默安装好 | `packages.config`（XML），`choco install packages.config -y`；可配合 Boxstarter 重启续装 |
| **Scoop** | ScoopInstaller/Scoop（24.5k） | 便携式、免管理员、绿色可回滚 | `scoop export` / `scoop import`；自维护 bucket 用 git 控制 |

**对比小结（个人重装场景）**
- winget：最省事，Win11 零安装，覆盖最广，但部分需管理员权限。
- Chocolatey：最"重"，需管理员，适合系统级软件 + 无人值守。
- Scoop：开发者友好，免管理员，但 GUI 商业软件覆盖弱。

### 2.2 一键装机/初始化脚本

| 项目 | 仓库 | Star | 说明 |
|---|---|---|---|
| **Boxstarter** | chocolatey-community/boxstarter | 1.4k | Chocolatey 的"重启可续装"方案，无人值守跑完整个重装流程 |
| **winutil** | ChrisTitusTech/winutil | 60.8k | GUI 一站式：装软件（winget）+ 精简 + 修复 + 设置 |
| **Win11Debloat** | Raphire/Win11Debloat | 55.7k | 去预装应用 / 遥测 / 精简 |
| **Sophia Script** | farag2/Sophia-Script-for-Windows | 9.7k | 最强大的 Win10/11 精细化配置 PowerShell 模块 |
| **Win10-Initial-Setup-Script** | Disassembler0/Win10-Initial-Setup-Script | 4.6k | 已归档（2021），偏系统设置精简，不负责装软件 |
| **WindowsDeveloperConfig** | microsoft/WindowsDeveloperConfig | 1.9k | 微软官方 Windows 开发环境自动化配置 |
| **windows-dev-box-setup-scripts** | microsoft/windows-dev-box-setup-scripts | 1.9k | 微软官方开发机初始化脚本 |
| **win-post-install** | kaic/win-post-install | 0.3k | 网页勾选 100+ 软件 + 80+ 设置，导出批处理脚本 |
| **UniGetUI** | Devolutions/UniGetUI | 25.6k | winget/choco/scoop 统一 GUI，一键批量装/更 |

### 2.3 企业级部署（个人场景一般不需要）
AutoPilot / MDT / SCCM：面向企业镜像批量部署，非开源或需微软下载中心分发，与"个人重装"目标不匹配。

---

## 三、macOS 平台方案

### 3.1 Homebrew 生态（最主流）

| 项目 | 仓库 | Star | 说明 |
|---|---|---|---|
| Homebrew 本体 | Homebrew/brew | 49.2k | macOS 包管理器 |
| Homebrew Cask | Homebrew/homebrew-cask | 22.2k | 装 GUI 应用 |
| **brew bundle** | 已并入 brew 本体 | — | **`brew bundle dump` / `brew bundle install`，Brewfile 一次装回**命令行工具 + GUI + App Store 应用 |
| mas-cli | mas-cli/mas | 12.3k | 命令行批量装/更新 Mac App Store 应用 |

**推荐流程**：旧机器 `brew bundle dump --all` 生成 Brewfile → 新机器装 Homebrew 后 `brew bundle install`，一次装回 brew/cask/mas 所有内容。mas 需先登录 Apple ID，付费应用需已购买（唯一无法全自动的环节）。

### 3.2 一键初始化脚本

| 项目 | 仓库 | Star | 说明 |
|---|---|---|---|
| thoughtbot/laptop | thoughtbot/laptop | 8.6k | 老牌单脚本，幂等，跑多次安全 |
| donnemartin/dev-setup | donnemartin/dev-setup | 6.3k | 教程 + 可裁剪自动化脚本 |
| nicolashery/mac-dev-setup | nicolashery/mac-dev-setup | 5.8k | 经典图文指南（2024 后停更） |
| minamarkham/formation | minamarkham/formation | 1.8k | 前端开发用单脚本 |
| bkuhlmann/mac_os | bkuhlmann/mac_os | 0.5k | 较新、维护积极 |

### 3.3 dotfiles / 配置管理工具

| 项目 | 仓库 | Star | 说明 |
|---|---|---|---|
| **chezmoi** | twpayne/chezmoi | 21.2k | 声明式、跨机器差异管理、支持加密机密，最推荐 |
| mathiasbynens/dotfiles | mathiasbynens/dotfiles | 31.5k | 最著名 dotfiles 集合，含 `~/.macos` 一键 macOS 偏好设置 |
| yadm | yadm-dev/yadm | 6.4k | 直接把 dotfiles 当 git 仓库管理 |
| dotbot | anishathalye/dotbot | 8.0k | YAML 描述配置链接，配 git submodule |
| GNU Stow | aspiers/stow | 1.1k | 经典符号链接方案 |

### 3.4 进阶：Ansible / Nix
- **geerlingguy/mac-dev-playbook**（7.0k★）：Ansible 管理 macOS 的事实标准，YAML 声明式描述 brew/cask/mas/dotfiles/系统偏好，一条命令执行，可远程管多台 Mac。
- **Nix / nix-darwin / home-manager**：确定性最强的声明式方案，但学习成本高，GUI 应用仍需桥接 Homebrew，适合 Nix 经验者。

---

## 四、跨平台 / 配置管理 / "服务"方案

### 4.1 跨平台声明式管理

| 项目 | 仓库 | Star | 说明 |
|---|---|---|---|
| **Ansible** | ansible/ansible | 70.3k | 通用配置管理，win_chocolatey / homebrew 模块跨平台 |
| **Nix** | NixOS/nix | 17.5k | 纯函数式包管理，配合 home-manager / nix-darwin |
| home-manager | nix-community/home-manager | 10.2k | Nix 管理用户环境 |
| **chezmoi** | twpayne/chezmoi | 21.2k | 跨平台 dotfiles + 环境配置，Win/mac/Linux 通用 |
| **DevBox** | jetify-com/devbox | 12.3k | 开发者环境即代码，按项目声明工具链，跨平台 |
| asdf | asdf-vm/asdf | 25.5k | 跨语言版本管理 |
| os-postinstall-scripts | BragatteMAS/os-postinstall-scripts | 0.01k | 跨平台一键初始化（Linux/macOS/Windows），理念契合但很小众 |

### 4.2 "新电脑一键初始化"类综合项目
搜索 "setup new computer" / "dev environment setup" / "provisioning laptop" 的结果：
- vendasta/setup-new-computer-script（0.8k★）：面向新开发机的快速装软件脚本。
- openbootdotdev/openboot（0.3k★）：一条命令设置 Mac 开发环境（CLI + Web 面板 + 团队共享）。
- narze/dotfiles（0.2k★）：macOS/Linux/Codespaces 兼容 dotfiles，1 行 setup 脚本。
- msichterman/mac-setup（0.2k★）：个人 Mac 重装命令集合。

> 结论：**star 靠前的"综合一键初始化"项目基本都是平台绑定的个人脚本**，跨平台综合工具反而是小众项目。这也说明社区主流是"自己拼装"。

### 4.3 "服务"快速拉起方案
- **开发服务（数据库/Redis/消息队列等）**：主流做法是 Docker Compose 的 `compose.yaml`，一次 `docker compose up -d` 拉起整套。GitHub 上个人模板很多，但无超高 star 的通用标准仓库，通常自维护。
- **自托管服务全家桶**：coollabsio/coolify（60.7k★）是 PaaS 级自托管方案，适合"一台服务器跑一堆服务"，对个人电脑偏重。
- **DevBox / mise**：本地开发服务/工具链版本管理，与系统重装配合使用。

---

## 五、方案对比总表

| 维度 | Windows | macOS | 跨平台 |
|---|---|---|---|
| 包管理器 | winget / Chocolatey / Scoop | Homebrew（brew + cask + mas） | Nix / asdf / mise |
| 清单文件 | `apps.json`（winget）/ `packages.config`（choco） | `Brewfile` | `flake.nix` / chezmoi |
| 一键脚本 | `setup.ps1` | `setup.sh` | Ansible playbook |
| 无人值守 | Boxstarter（重启续装） | mas 需登录 Apple ID | nix 声明式（最接近 100%） |
| 配置迁移 | 同样适用 chezmoi / PSDotFiles | chezmoi / yadm / stow | chezmoi |
| 最主流组合 | winget + PS 脚本 | brew bundle + cask + mas | 自维护 dotfiles + 脚本仓库 |

---

## 六、对"创建重装后快速安装工具"的落地建议

### 推荐路径：自建一个"初始化仓库"，不重复造轮子

GitHub 上没有"开箱即用、满足所有人"的通用工具，但**所有部件都成熟**。建议用最主流的方案组合，做一个自己的 `setup` 仓库：

**Windows 版（若目标是 Windows）**
1. 旧机器 `winget export -o apps.json` 得到已装软件清单，重装后 `winget import -i apps.json`。
2. 用一个 `setup.ps1` 脚本串起：装 winget 缺失包 → import → 装 Choco/Scoop 补充 → 跑系统配置（Win11Debloat 或 Sophia 脚本）→ 拉取 dotfiles（chezmoi）。
3. 需要无人值守重启续装：把 Chocolatey 软件放进 `packages.config`，用 Boxstarter 驱动。

**macOS 版（若目标是 macOS）**
1. `brew bundle dump --all --file=Brewfile`，重装后 `xcode-select --install` → 装 Homebrew → `brew bundle install`。
2. dotfiles 用 chezmoi 管理，`chezmoi apply` 一键还原。
3. 进阶可收敛进 Ansible（geerlingguy/mac-dev-playbook）实现全声明式。

**服务部分**
- 数据库/Redis/队列等开发服务：维护一个 Docker Compose `compose.yaml`，一条命令拉起。
- 本地工具链版本：DevBox / mise。

### 给工具设计的最小功能集
1. **清单文件**：软件列表（含包管理器 ID）、配置项列表、服务列表（compose）。
2. **一键执行**：单条命令读清单 → 自动分流到对应包管理器 → 装完跑配置 → 报错可断点续跑（幂等）。
3. **可版本管理**：整个配置入库 git，换新机 `git clone + 一条命令`。

---

## 七、参考项目速查表（按平台）

| 平台 | 项目 | Star |
|---|---|---|
| Win | microsoft/winget-cli | 26.3k |
| Win | ScoopInstaller/Scoop | 24.5k |
| Win | Devolutions/UniGetUI | 25.6k |
| Win | chocolatey/choco | 11.5k |
| Win | ChrisTitusTech/winutil | 60.8k |
| Win | Raphire/Win11Debloat | 55.7k |
| Win | farag2/Sophia-Script-for-Windows | 9.7k |
| Win | chocolatey-community/boxstarter | 1.4k |
| Win | microsoft/WindowsDeveloperConfig | 1.9k |
| Win | microsoft/windows-dev-box-setup-scripts | 1.9k |
| mac | Homebrew/brew | 49.2k |
| mac | Homebrew/homebrew-cask | 22.2k |
| mac | mas-cli/mas | 12.3k |
| mac | thoughtbot/laptop | 8.6k |
| mac | donnemartin/dev-setup | 6.3k |
| mac | mathiasbynens/dotfiles | 31.5k |
| mac | geerlingguy/mac-dev-playbook | 7.0k |
| 跨 | ansible/ansible | 70.3k |
| 跨 | NixOS/nix | 17.5k |
| 跨 | nix-community/home-manager | 10.2k |
| 跨 | nix-darwin/nix-darwin | 5.8k |
| 跨 | twpayne/chezmoi | 21.2k |
| 跨 | yadm-dev/yadm | 6.4k |
| 跨 | jetify-com/devbox | 12.3k |
| 跨 | asdf-vm/asdf | 25.5k |
| 服务 | coollabsio/coolify | 60.7k |

> 注：star 为 2026-08-19 时点 GitHub API 实测值，会随时间变化。
