# ==============================================================================
# Install-ChocoPackages.ps1 - 批量安装 Chocolatey 软件包（可选扩展）
# ------------------------------------------------------------------------------
# 读取 config\choco-packages.txt，逐个安装。幂等，单个失败不影响后续。
# 仅当系统已安装 Chocolatey 时生效。
#
# 用法：
#   .\scripts\Install-ChocoPackages.ps1            # 使用默认清单
#   .\scripts\Install-ChocoPackages.ps1 -DryRun    # 演练
# ==============================================================================

[CmdletBinding()]
param(
    [string]$LogFile = '',
    [switch]$DryRun
)

. (Join-Path $PSScriptRoot 'common.ps1')
$projectRoot = Get-ProjectRoot

if (-not $LogFile) { $LogFile = Join-Path $projectRoot 'setup.log' }
$chocoList = Join-Path $projectRoot 'config\choco-packages.txt'

# ---- 检查 Chocolatey 是否安装 ----
if (-not (Test-Command 'choco')) {
    Write-Log "Chocolatey not installed. Skipping choco packages." -Level Warn -LogFile $LogFile
    Write-Log "Install it first if needed:  https://chocolatey.org/install" -Level Info
    exit 0
}

$packages = Read-PackageList -Path $chocoList
if ($packages.Count -eq 0) {
    Write-Log "choco: no packages in list." -Level Info -LogFile $LogFile
    exit 0
}

Write-Log "choco: found $($packages.Count) packages in list." -Level Info -LogFile $LogFile

$succeeded = @()
$failed    = @()
$skipped   = @()

foreach ($pkg in $packages) {
    if ($DryRun) {
        Write-Log "[DRY-RUN] would choco install: $pkg" -Level Info
        continue
    }

    # 已安装检查：choco list --exact 找不到包时退出码仍为 0（仅输出为空），
    # 因此不能用退出码判断，改为匹配输出中的包名。
    Write-Log "Checking: $pkg ..." -Level Info -LogFile $LogFile
    $chk = (& choco list --local-only --exact $pkg 2>$null) -join ' '
    if ($chk -like "*$pkg*") {
        Write-Log "  already installed, skipped: $pkg" -Level Info -LogFile $LogFile
        $skipped += $pkg
        continue
    }

    Write-Log "Installing: $pkg ..." -Level Info -LogFile $LogFile
    $output = & choco install $pkg -y --no-progress --no-color 2>&1
    if ($LASTEXITCODE -eq 0) {
        Write-Log "  OK: $pkg" -Level Ok -LogFile $LogFile
        $succeeded += $pkg
    }
    else {
        Write-Log "  FAILED: $pkg (exit=$LASTEXITCODE)" -Level Error -LogFile $LogFile
        $failed += $pkg
    }
}

$summary = New-Summary -Succeeded $succeeded.Count -Failed $failed.Count -Skipped $skipped.Count
Write-Summary -Title "choco packages" -Summary $summary

if ($failed.Count -gt 0) {
    Write-Log "Failed packages:" -Level Error -LogFile $LogFile
    foreach ($p in $failed) {
        Write-Log "  - $p" -Level Error -LogFile $LogFile
        Write-Log "    Re-run manually: choco install $p -y" -Level Info
    }
}

if ($summary.Failed -gt 0) { exit 1 } else { exit 0 }
