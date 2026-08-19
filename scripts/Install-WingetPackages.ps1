# ==============================================================================
# Install-WingetPackages.ps1 - 批量安装 winget 软件包
# ------------------------------------------------------------------------------
# 读取清单文件，逐个检查是否已安装，未安装的自动安装（静默）。
# 幂等：重复运行安全，已装包自动跳过。单个包失败不影响后续包。
#
# 用法：
#   .\scripts\Install-WingetPackages.ps1 -ListFile .\config\winget-packages.txt
#   .\scripts\Install-WingetPackages.ps1 -ListFile ... -DryRun   # 演练
# ==============================================================================

[CmdletBinding()]
param(
    [string]$ListFile,
    [string]$LogFile = '',
    [switch]$DryRun
)

. (Join-Path $PSScriptRoot 'common.ps1')

if (-not $ListFile) { $ListFile = Join-Path (Get-ProjectRoot) 'config\winget-packages.txt' }
if (-not $LogFile)  { $LogFile  = Join-Path (Get-ProjectRoot) 'setup.log' }

$packages = Read-PackageList -Path $ListFile
if ($packages.Count -eq 0) {
    Write-Log "No packages found in list: $ListFile" -Level Warn -LogFile $LogFile
    exit 0
}

Write-Log "winget: found $($packages.Count) packages in list." -Level Info -LogFile $LogFile

$succeeded = @()
$failed    = @()
$skipped   = @()

foreach ($pkg in $packages) {
    if ($DryRun) {
        Write-Log "[DRY-RUN] would install: $pkg" -Level Info
        continue
    }

    # ---- 1. 检查是否已安装（winget list 退出码 0 = 已安装）----
    Write-Log "Checking: $pkg ..." -Level Info -LogFile $LogFile
    $null = & winget list --id $pkg --accept-source-agreements --disable-interactivity 2>$null
    if ($LASTEXITCODE -eq 0) {
        Write-Log "  already installed, skipped: $pkg" -Level Info -LogFile $LogFile
        $skipped += $pkg
        continue
    }

    # ---- 2. 安装 ----
    Write-Log "Installing: $pkg ..." -Level Info -LogFile $LogFile
    $output = & winget install --id $pkg `
        --silent `
        --accept-package-agreements `
        --accept-source-agreements `
        --disable-interactivity 2>&1

    if ($LASTEXITCODE -eq 0) {
        Write-Log "  OK: $pkg" -Level Ok -LogFile $LogFile
        $succeeded += $pkg
    }
    else {
        Write-Log "  FAILED: $pkg (exit=$LASTEXITCODE)" -Level Error -LogFile $LogFile
        $failed += $pkg
    }
}

# ---- 汇总 ----
$summary = New-Summary -Succeeded $succeeded.Count -Failed $failed.Count -Skipped $skipped.Count
Write-Summary -Title "winget packages" -Summary $summary

if ($failed.Count -gt 0) {
    Write-Log "Failed packages:" -Level Error -LogFile $LogFile
    foreach ($p in $failed) {
        Write-Log "  - $p" -Level Error -LogFile $LogFile
        Write-Log "    Re-run manually: winget install --id $p" -Level Info
    }
    Write-Log "Tip: Some packages need an administrator PowerShell. Retry as admin if you see access-denied." -Level Warn
}

if ($summary.Failed -gt 0) { exit 1 } else { exit 0 }
