# 升级路线图（ROADMAP）

本文件按 `VERSIONING.md` 定义的发版工作流维护，记录各版本的功能升级规划。
所有新需求先进入 CHANGELOG 的 `[Unreleased]`，重大取舍在此记录。

---

## 当前状态

| 项 | 值 |
|---|---|
| 当前版本 | v1.3.0（已发布） |
| 开发中 | [Unreleased]（见 CHANGELOG） |
| 下一版 | v1.4.0（规划中） |

## v1.1.0 —— 版本管理升级（已发布 v1.1.0）

> 里程碑目标：把工具纳入**自动化版本管理**，并具备**已装软件升级**能力。

| 功能 | 说明 | 优先级 | 状态 |
|---|---|---|---|
| 版本管理工作流 | VERSIONING.md：SemVer、Keep a Changelog、提交规范、发版流程 | P0 | ✅ 完成 |
| 版本基础设施 | version.json（唯一版本源）+ CHANGELOG.md | P0 | ✅ 完成 |
| 工具自身版本 | 标题/状态栏显示版本；关于对话框（版本、变更日志、工作流入口） | P0 | ✅ 完成 |
| 软件升级检测 | winget upgrade 表格解析，列出可升级软件（当前→最新） | P0 | ✅ 完成 |
| 软件一键升级 | 升级全部 / 选中批量（串行队列），实时日志 | P0 | ✅ 完成 |
| 自动发版 | release.ps1：bump → 更新文件 → 构建 → git tag | P1 | ✅ 完成 |

**验收标准**
- [x] `.\release.ps1 -Bump minor -DryRun` 正确规划 1.0.0 → 1.1.0
- [x] 升级检测实测列出 12 个可升级软件
- [x] 发版后 CHANGELOG `[Unreleased]` 转为正式版本条目

**发版方式**：`.\release.ps1 -Bump minor`（先确认 Unreleased 与提交历史一致）

## v1.2.0 —— 软件维护增强（已发布 v1.2.0）

| 功能 | 说明 | 优先级 | 状态 |
|---|---|---|---|
| 工具自更新 | 检测新版本（version.json `update_url` / `ONECLICK_UPDATE_URL`），下载并替换 exe | P1 | ✅ 完成 |
| 软件搜索 | `winget search` 集成「软件清单」页，结果一键添加到清单 | P2 | ✅ 完成 |
| 迁移版本策略 | 清单支持 `包ID@版本` 锁定/指定版本安装 | P2 | ✅ 完成 |
| 系统配置扩展 | 新增桌面/系统/更新/锁屏 4 组 11 项微调（11 → 22 项） | P2 | ✅ 完成 |

**验收标准**
- [x] `check_update` 通过本地 HTTP 更新源检测到 2.0.0 > 1.1.0
- [x] `winget search 7zip` 返回 6 条真实结果
- [x] `7zip.7zip@26.02` DryRun 正确显示锁定版本
- [x] `Configure-System.ps1 -DumpConfig` 输出 22 项 / 8 组
- [x] windowed exe 验收：自更新检测不挂起、迁移 DryRun exit=0、升级检测 13 项

**发版方式**：`.\release.ps1 -Bump minor`

## v1.3.0 —— 发现引擎升级（已发布 v1.3.0）

| 功能 | 说明 | 优先级 | 状态 |
|---|---|---|---|
| 发现引擎升级 | `winget list` 全量扫描替代 `winget export`（49 → 108+ 项），分类主清单 + 非托管参考清单 | P0 | ✅ 完成 |
| 参考清单 | `config/winget-packages.unmanaged.txt` 列出 ARP/MSIX 应用（仅查看） | P0 | ✅ 完成 |
| 桌面应用映射 | 厂商安装器应用（ARP/MSIX）自动映射到 winget 包并入迁移清单（Chrome / Brave / Clash Verge 等） | P0 | ✅ 完成 |

**发版方式**：`.\release.ps1 -Bump minor`

## v1.4.0 —— 规划中

| 功能 | 说明 | 优先级 | 状态 |
|---|---|---|---|
| 更新源推送 | release.ps1 发版后自动生成/更新 version.json 更新源并提示推送 | P1 | 规划中 |
| 软件分类建议 | 按导出频率给迁移清单软件自动分类、去重建议 | P2 | 规划中 |
| 安装并行加速 | 并发安装（有限并行）+ 失败自动重试 | P2 | 规划中 |
| 配置模板导入导出 | 系统配置支持导出/导入 JSON 模板 | P2 | 规划中 |

**决策原则**
- 每次发版前：`CHANGELOG.md` Unreleased 必须只剩「已完成」条目。
- 需求是否进入下一版：按优先级 + 实现成本判断，逐条更新本表。
- 不兼容变更进入主版本号（v2.0.0），并在此记录迁移说明。

---

*维护人：NewMax · 依据 VERSIONING.md 工作流更新*
