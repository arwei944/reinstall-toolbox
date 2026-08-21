# ==============================================================================
# Update-Packages.ps1 - 升级已安装的 winget 软件包
# ------------------------------------------------------------------------------
# 从 winget 源自动下载并升级软件（不改变迁移清单内容）。
# 默认升级本机全部可升级包；也可指定单个包或按清单升级。
#
# 用法：
#   .\scripts\Update-Packages.ps1                       # 升级本机全部可升级包
#   .\scripts\Update-Packages.ps1 -Id Git.Git           # 只升级指定包
#   .\scripts\Update-Packages.ps1 -ListFile .\config\winget-packages.txt   # 只升级清单中的包
#   .\scripts\Update-Packages.ps1 -DryRun               # 演练：只打印将升级的包
# ==============================================================================

[CmdletBinding()]
param(
    [string]$Id = '',
    [string]$ListFile = '',
    [switch]$All,
    [switch]$DryRun
)

. (Join-Path $PSScriptRoot 'common.ps1')
$projectRoot = Get-ProjectRoot
$logFile = Join-Path $projectRoot 'setup.log'

if (-not (Test-Command 'winget')) {
    Write-Log "winget not found." -Level Error
    exit 1
}

$succeeded = @()
$failed    = @()
$skipped   = @()

# ---- 确定升级目标 ----
if ($Id) {
    $targets = @($Id)
}
elseif ($ListFile) {
    $packages = Read-PackageList -Path $ListFile
    Write-Log "Checking installed status for $($packages.Count) listed packages..." -Level Info -LogFile $logFile
    $targets = @()
    foreach ($entry in $packages) {
        # 兼容 'id@version'（版本策略仅用于安装；升级始终取最新）
        $pkg = $entry
        $at = $entry.IndexOf('@')
        if ($at -gt 0) { $pkg = $entry.Substring(0, $at).Trim() }
        $null = & winget list --id $pkg --accept-source-agreements --disable-interactivity 2>$null
        if ($LASTEXITCODE -eq 0) { $targets += $pkg }
        elseif ($LASTEXITCODE -ne 20) {
            Write-Log "  (winget list exit=$($LASTEXITCODE) for $pkg — 源异常或未知状态，跳过)" -Level Warn -LogFile $logFile
        }
    }
    Write-Log "$($targets.Count) of listed packages are installed." -Level Info -LogFile $logFile
}
else {
    $targets = @('*')
}

if ($targets.Count -eq 0) {
    Write-Log "No installed packages to upgrade in the given list." -Level Info -LogFile $logFile
    Write-Summary -Title "winget upgrade" -Summary (New-Summary -Succeeded 0 -Failed 0 -Skipped 0)
    exit 0
}

# ---- 执行升级 ----
foreach ($pkg in $targets) {
    if ($DryRun) {
        Write-Log "[DRY-RUN] would upgrade: $pkg" -Level Info -LogFile $logFile
        $succeeded += $pkg
        continue
    }

    if ($pkg -eq '*') {
        Write-Log "Upgrading all winget packages..." -Level Info -LogFile $logFile
        $null = & winget upgrade --all --silent --accept-package-agreements `
            --accept-source-agreements --disable-interactivity 2>&1
        if ($LASTEXITCODE -eq 0) {
            Write-Log "  OK: all packages upgraded." -Level Ok -LogFile $logFile
            $succeeded += 'ALL'
        }
        else {
            Write-Log "  FAILED: winget upgrade --all (exit=$LASTEXITCODE)" -Level Error -LogFile $logFile
            $failed += 'ALL'
        }
        break
    }

    Write-Log "Checking upgrade: $pkg ..." -Level Info -LogFile $logFile
    $output = & winget upgrade --id $pkg --silent --accept-package-agreements `
        --accept-source-agreements --disable-interactivity 2>&1
    $msg = ($output -join ' ')

    if ($LASTEXITCODE -eq 0) {
        # 匹配英文/中文系统的「已是最新」提示（winget 输出随系统语言）
        if ($msg -match 'No available upgrade|没有可用的升级|已是最新|已安装最新') {
            Write-Log "  already latest: $pkg" -Level Info -LogFile $logFile
            $skipped += $pkg
        }
        else {
            Write-Log "  OK upgraded: $pkg" -Level Ok -LogFile $logFile
            $succeeded += $pkg
        }
    }
    else {
        Write-Log "  FAILED: $pkg (exit=$LASTEXITCODE)" -Level Error -LogFile $logFile
        $failed += $pkg
    }
}

# ---- 汇总 ----
$summary = New-Summary -Succeeded $succeeded.Count -Failed $failed.Count -Skipped $skipped.Count
Write-Summary -Title "winget upgrade" -Summary $summary

if ($failed.Count -gt 0) {
    Write-Log "Failed packages:" -Level Error -LogFile $logFile
    foreach ($p in $failed) {
        Write-Log "  - $p" -Level Error -LogFile $logFile
    }
}

if ($summary.Failed -gt 0) { exit 1 } else { exit 0 }
