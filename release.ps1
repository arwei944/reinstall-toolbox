# ==============================================================================
# release.ps1 - 一键发版（版本管理自动化）
# ------------------------------------------------------------------------------
# 按 VERSIONING.md 定义的发版工作流自动执行：
#   1. 校验（git 工作区干净、在主干分支、version.json 可解析）
#   2. 升级版本号（major / minor / patch）
#   3. 更新 version.json（写入新版本、上一版本、发布日期）
#   4. 更新 CHANGELOG.md（[Unreleased] -> [X.Y.Z] - 日期，并新建空 Unreleased）
#   5. 构建 exe（PyInstaller --noconsole，嵌入版本由运行时读取 version.json）
#   6. git add -> commit（chore(release): vX.Y.Z）-> tag（vX.Y.Z）
#
# 用法：
#   .\release.ps1 -Bump patch    # 补丁版（1.0.0 -> 1.0.1）
#   .\release.ps1 -Bump minor    # 次版本（1.0.0 -> 1.1.0）
#   .\release.ps1 -Bump major    # 主版本（1.0.0 -> 2.0.0）
#   .\release.ps1 -Bump minor -SkipGit   # 不提交 git（仅构建 + 文件更新）
#   .\release.ps1 -Bump minor -DryRun    # 演练：只打印将执行的动作
# ==============================================================================

[CmdletBinding()]
param(
    [ValidateSet('major', 'minor', 'patch')]
    [string]$Bump = 'patch',
    [switch]$SkipGit,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

Write-Host ""
Write-Host "===== Release: 一键迁移工具 ====="
Write-Host "Bump type : $Bump"
if ($DryRun) { Write-Host "*** DRY RUN: no files will be changed ***" }
if ($SkipGit) { Write-Host "*** SkipGit: git steps disabled ***" }

# ---- 1. 校验 ---------------------------------------------------------------
if (-not $DryRun) {
    $null = git -C $root rev-parse --is-inside-work-tree 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Not a git repository. Run 'git init' first." -ForegroundColor Red
        exit 1
    }
    $status = git -C $root status --porcelain 2>$null
    if ($status) {
        Write-Host "[ERROR] Working tree is not clean. Commit or stash changes first." -ForegroundColor Red
        Write-Host $status
        exit 1
    }
    $branch = git -C $root branch --show-current
    if ($branch -ne 'master' -and $branch -ne 'main') {
        Write-Host "[WARN] On branch '$branch' (expected master/main)." -ForegroundColor Yellow
    }
}

# ---- 2. 读取并升级版本号 -----------------------------------------------------
$verPath = Join-Path $root 'version.json'
if (-not (Test-Path $verPath)) {
    Write-Host "[ERROR] version.json not found: $verPath" -ForegroundColor Red
    exit 1
}
$ver = [System.IO.File]::ReadAllText($verPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
$parts = ($ver.version -split '\.')
if ($parts.Count -ne 3) {
    Write-Host "[ERROR] Invalid version string: $($ver.version)" -ForegroundColor Red
    exit 1
}
[int]$maj = $parts[0]; [int]$min = $parts[1]; [int]$pat = $parts[2]
switch ($Bump) {
    'major' { $maj++; $min = 0; $pat = 0 }
    'minor' { $min++; $pat = 0 }
    default { $pat++ }
}
$newVer = "$maj.$min.$pat"
$today  = Get-Date -Format 'yyyy-MM-dd'
Write-Host "Version   : $($ver.version) -> $newVer"

# ---- 2.5 读取并解析 CHANGELOG（供摘要提取与版本节转换复用）--------------------
$clPath = Join-Path $root 'CHANGELOG.md'
if (-not (Test-Path $clPath)) {
    Write-Host "[ERROR] CHANGELOG.md not found: $clPath" -ForegroundColor Red
    exit 1
}
$cl = [System.IO.File]::ReadAllText($clPath, [System.Text.Encoding]::UTF8)
$unreleased = '## [Unreleased]'
$relIdx = $cl.IndexOf($unreleased)
if ($relIdx -lt 0) {
    Write-Host "[ERROR] CHANGELOG.md has no [Unreleased] section." -ForegroundColor Red
    exit 1
}
# 把 [Unreleased] 节正文整体取出（将归入新版本节），剩余部分保留
$afterTitle = $cl.Substring($relIdx + $unreleased.Length)
$body = $afterTitle
$nextPos = $afterTitle.IndexOf("`n## ")
if ($nextPos -ge 0) { $body = $afterTitle.Substring(0, $nextPos) }
$rest = $afterTitle.Substring($body.Length).TrimStart([char[]]"`r`n `t")
$body = $body.Trim([char[]]"`r`n `t")

# ---- 3. 更新 version.json ---------------------------------------------------
# 从 CHANGELOG 新版本节提取首个章节标题作为本版摘要（随版本更新，而非透传旧值）
$newSummary = ($body -split "`n" | Where-Object { $_ -match '^###\s+' } |
    Select-Object -First 1 | ForEach-Object { $_ -replace '^###\s+', '' } | ForEach-Object { $_.Trim() })
if (-not $newSummary) { $newSummary = $ver.summary }

$newVerObj = [ordered]@{
    name             = $ver.name
    version          = $newVer
    previous_version = $ver.version
    release_date     = $today
    summary          = $newSummary
    repository       = $ver.repository
}
if ($DryRun) {
    Write-Host "  [DryRun] update version.json -> $newVer (summary: $newSummary)"
}
else {
    # 显式无 BOM UTF-8 写入，消除 PS5.1/pwsh7 的 Set-Content 编码漂移
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($verPath, ($newVerObj | ConvertTo-Json), $utf8NoBom)
    Write-Host "  updated version.json"
}

# ---- 4. 更新 CHANGELOG.md ---------------------------------------------------
# 复用 2.5 解析出的 $body/$rest：Unreleased 正文归入新版本节，Unreleased 置空
$newCl = $cl.Substring(0, $relIdx) + "## [$newVer] - $today" +
    ($(if ($body) { "`n`n$body" } else { '' })) +
    "`n`n## [Unreleased]" +
    ($(if ($rest) { "`n`n$rest" } else { '' }))
if ($DryRun) {
    Write-Host "  [DryRun] CHANGELOG.md: [Unreleased] -> [$newVer] - $today"
}
else {
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($clPath, $newCl, $utf8NoBom)
    Write-Host "  updated CHANGELOG.md"
}

# ---- 5. 构建 exe ------------------------------------------------------------
if ($DryRun) {
    Write-Host "  [DryRun] build exe (PyInstaller --noconsole)"
}
else {
    Write-Host "  building exe ..."
    python -m PyInstaller --onefile --noconsole --clean --noupx `
        --name "一键迁移工具" `
        --distpath (Join-Path $root 'dist') `
        --workpath (Join-Path $root 'build') `
        --hidden-import webview.platforms.edgechromium `
        --collect-all clr_loader `
        (Join-Path $root 'web\app.py')
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] PyInstaller build failed." -ForegroundColor Red
        exit 1
    }
    Copy-Item (Join-Path $root 'dist\一键迁移工具.exe') (Join-Path $root '一键迁移工具.exe') -Force
    Write-Host "  built 一键迁移工具.exe"
}

# ---- 6. git 提交 + 打 tag ----------------------------------------------------
if ($DryRun) {
    Write-Host "  [DryRun] git commit + tag v$newVer"
}
elseif (-not $SkipGit) {
    git -C $root add -A
    git -C $root commit -m "chore(release): v$newVer"
    git -C $root tag "v$newVer"
    Write-Host "  committed & tagged v$newVer"
}

Write-Host ""
Write-Host "===== Released v$newVer =====" -ForegroundColor Green
Write-Host "Push to remote (if any): git push origin master --tags"
Write-Host ""
