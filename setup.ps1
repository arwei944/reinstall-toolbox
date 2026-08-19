# ==============================================================================
# setup.ps1 - 一键迁移工具主入口
# ------------------------------------------------------------------------------
# 电脑重装后，快速批量安装常用软件并（可选）执行系统配置。
#
# 用法示例：
#   .\setup.ps1                       # 完整流程：装软件 + 系统配置
#   .\setup.ps1 -OnlyPackages         # 只装软件，跳过系统配置
#   .\setup.ps1 -SkipConfig           # 跳过系统配置
#   .\setup.ps1 -OnlyConfig           # 只做系统配置
#   .\setup.ps1 -DryRun               # 演练模式：只打印将要执行的内容
#   .\setup.ps1 -SkipChoco            # 跳过 Chocolatey 扩展
#
# 若部分软件需要管理员权限，请右键"以管理员身份运行 PowerShell"再执行。
# 脚本本身幂等：重复运行安全，已装软件会自动跳过。
# ==============================================================================

[CmdletBinding()]
param(
    [switch]$SkipConfig,     # 跳过系统配置
    [switch]$SkipChoco,      # 跳过 Chocolatey 扩展
    [switch]$OnlyPackages,   # 只安装软件包
    [switch]$OnlyConfig,     # 只做系统配置
    [switch]$DryRun,         # 演练模式，不实际安装
    [string]$ListFile = '',  # winget 清单路径（默认 .\config\winget-packages.txt）
    [string]$LogFile  = ''   # 日志路径（默认 .\setup.log）
)

$ErrorActionPreference = 'Stop'
$scriptRoot = $PSScriptRoot

# ---- 加载共享函数 -----------------------------------------------------------
. (Join-Path $scriptRoot 'scripts\common.ps1')
$projectRoot = Get-ProjectRoot

# ---- 初始化参数默认值 -------------------------------------------------------
if (-not $ListFile) { $ListFile = Join-Path $projectRoot 'config\winget-packages.txt' }
if (-not $LogFile)  { $LogFile  = Join-Path $projectRoot 'setup.log' }

# ---- Banner ----------------------------------------------------------------
Write-Host ""
Write-Host "  ==================================================" -ForegroundColor Cyan
Write-Host "    一键迁移工具 - Windows 重装初始化" -ForegroundColor Cyan
Write-Host "  ==================================================" -ForegroundColor Cyan
Write-Host ""
Write-Log "Working directory : $projectRoot" -Level Info -LogFile $LogFile
Write-Log "Winget list file  : $ListFile" -Level Info -LogFile $LogFile
if ($DryRun) { Write-Log "*** DRY RUN mode: nothing will be installed ***" -Level Warn }

# ---- 权限提示 --------------------------------------------------------------
if (-not (Test-IsAdmin)) {
    Write-Log "Note: Not running as administrator. Some packages may require elevation." -Level Warn
    Write-Log "      If you see access-denied errors, re-run as administrator." -Level Warn
}

# ---- 检查 winget -----------------------------------------------------------
if (-not (Test-Command 'winget')) {
    Write-Log "winget not found. Please install the App Installer from Microsoft Store first." -Level Error
    exit 1
}
Write-Log "winget detected: $(winget --version)" -Level Ok -LogFile $LogFile

# ---- 阶段一：安装软件包 ----------------------------------------------------
if (-not $OnlyConfig) {
    Write-Host ""
    Write-Log "========== STAGE 1: Install packages ==========" -Level Step -LogFile $LogFile

    # 1a. winget 包
    & (Join-Path $scriptRoot 'scripts\Install-WingetPackages.ps1') `
        -ListFile $ListFile -LogFile $LogFile -DryRun:$DryRun

    # 1b. Chocolatey 扩展（可选）
    if (-not $SkipChoco) {
        $chocoList = Join-Path $projectRoot 'config\choco-packages.txt'
        if (Test-Path $chocoList) {
            $chocoPkgs = Read-PackageList -Path $chocoList
            if ($chocoPkgs.Count -gt 0) {
                & (Join-Path $scriptRoot 'scripts\Install-ChocoPackages.ps1') `
                    -LogFile $LogFile -DryRun:$DryRun
            }
            else {
                Write-Log "Chocolatey list is empty, skipped. (config\choco-packages.txt)" -Level Info -LogFile $LogFile
            }
        }
    }

    # 1c. 开发服务提示
    if (Test-Command 'docker') {
        Write-Log "Docker detected. Dev services can be started with docker compose." -Level Ok -LogFile $LogFile
        Show-ServiceHint
    }
    elseif (Test-Path (Join-Path $projectRoot 'compose\docker-compose.yml')) {
        Write-Log "Docker not detected yet. Docker Desktop is in the winget list." -Level Info -LogFile $LogFile
        Write-Log "After install, start dev services with:" -Level Info
        Write-Host "    docker compose -f .\compose\docker-compose.yml up -d" -ForegroundColor Cyan
    }
}

# ---- 阶段二：系统配置（可选） ----------------------------------------------
if ((-not $OnlyPackages) -and (-not $SkipConfig)) {
    Write-Host ""
    Write-Log "========== STAGE 2: System configuration ==========" -Level Step -LogFile $LogFile
    & (Join-Path $scriptRoot 'scripts\Configure-System.ps1') -LogFile $LogFile -DryRun:$DryRun
}
else {
    Write-Log "System configuration skipped." -Level Info -LogFile $LogFile
}

# ---- 收尾 ------------------------------------------------------------------
Write-Host ""
Write-Log "========== DONE ==========" -Level Step -LogFile $LogFile
Write-Log "Log written to: $LogFile" -Level Info
Write-Log "Tip: Reboot the machine, then verify services with docker compose ps." -Level Info
Write-Host ""
