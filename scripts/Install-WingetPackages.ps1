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

foreach ($entry in $packages) {
    # 支持 'id@version' 锁定/指定版本（迁移清单版本策略）
    $id = $entry; $ver = ''
    $at = $entry.IndexOf('@')
    if ($at -gt 0) {
        $id = $entry.Substring(0, $at).Trim()
        $ver = $entry.Substring($at + 1).Trim()
    }
    $display = $id
    if ($ver) { $display = "$id@$ver" }

    if ($DryRun) {
        Write-Log "[DRY-RUN] would install: $display" -Level Info
        continue
    }

    # ---- 1. 检查是否已安装（winget list 退出码 0 = 已安装）----
    # winget 约定：20 = 未安装；其它非 0 码可能表示源异常/网络问题，
    # 此时仍尝试安装（winget install 自身幂等），但给出告警日志。
    Write-Log "Checking: $display ..." -Level Info -LogFile $LogFile
    $null = & winget list --id $id --accept-source-agreements --disable-interactivity 2>$null
    if ($LASTEXITCODE -eq 0) {
        Write-Log "  already installed, skipped: $display" -Level Info -LogFile $LogFile
        $skipped += $display
        continue
    }
    elseif ($LASTEXITCODE -ne 20) {
        Write-Log "  (winget list exit=$($LASTEXITCODE) — 源异常或未知状态，仍尝试安装)" -Level Warn -LogFile $LogFile
    }

    # ---- 2. 安装（指定版本时带 --version）----
    Write-Log "Installing: $display ..." -Level Info -LogFile $LogFile
    $installArgs = @('install', '--id', $id, '--silent',
                     '--accept-package-agreements', '--accept-source-agreements',
                     '--disable-interactivity')
    if ($ver) { $installArgs += '--version'; $installArgs += $ver }
    $output = & winget @installArgs 2>&1

    if ($LASTEXITCODE -eq 0) {
        Write-Log "  OK: $display" -Level Ok -LogFile $LogFile
        $succeeded += $display
    }
    else {
        Write-Log "  FAILED: $display (exit=$LASTEXITCODE)" -Level Error -LogFile $LogFile
        $failed += $display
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
