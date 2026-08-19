# ==============================================================================
# common.ps1 - 共享函数库
# ------------------------------------------------------------------------------
# 被 setup.ps1 及 scripts/*.ps1 引用。所有函数遵循幂等原则，可重复运行。
# 兼容 Windows PowerShell 5.1+ / PowerShell 7+。
# ==============================================================================

# 返回项目根目录（本文件位于 scripts\ 下）
function Get-ProjectRoot {
    return (Split-Path -Parent $PSScriptRoot)
}

# 带时间戳的日志输出（控制台 + 可选日志文件）
# 用法: Write-Log "message" -Level Info|Warn|Error|Ok -LogFile $logFile
function Write-Log {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true, Position = 0)]
        [string]$Message,
        [ValidateSet('Info', 'Ok', 'Warn', 'Error', 'Step')]
        [string]$Level = 'Info',
        [string]$LogFile = ''
    )

    $ts = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
    $line = "[$ts] [$Level] $Message"

    switch ($Level) {
        'Ok'    { $color = 'Green' }
        'Warn'  { $color = 'Yellow' }
        'Error' { $color = 'Red' }
        'Step'  { $color = 'Cyan' }
        default { $color = 'Gray' }
    }
    Write-Host $line -ForegroundColor $color

    if ($LogFile) {
        # 追加写入日志文件（UTF8，兼容 PS5.1）
        Add-Content -Path $LogFile -Value $line -Encoding UTF8
    }
}

# 检测命令是否可用
# 用法: Test-Command "winget"  -> $true / $false
function Test-Command {
    param([string]$Name)
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

# 读取软件包清单文件，过滤空行 / 注释(#) / 分组标题([...])，返回包 ID 数组
# 用法: $pkgs = Read-PackageList -Path "config\winget-packages.txt"
function Read-PackageList {
    param([string]$Path)

    if (-not (Test-Path $Path)) {
        Write-Log "Package list not found: $Path" -Level Warn
        return @()
    }

    # 显式按 UTF-8 读取，避免 PS5.1 对无 BOM 文件按 ANSI 解码导致中文乱码
    $reader = New-Object System.IO.StreamReader($Path, [System.Text.Encoding]::UTF8)
    try { $content = $reader.ReadToEnd() } finally { $reader.Close() }
    $lines = $content -split "`r?`n"
    $packages = @()

    foreach ($line in $lines) {
        $trimmed = $line.Trim()
        if (-not $trimmed) { continue }                 # 空行
        if ($trimmed.StartsWith('#')) { continue }      # 注释
        if ($trimmed.StartsWith('[') -and $trimmed.EndsWith(']')) { continue } # 分组标题
        # 去掉行内注释（# 后面的部分）
        $hashIndex = $trimmed.IndexOf(' #')
        if ($hashIndex -ge 0) { $trimmed = $trimmed.Substring(0, $hashIndex).Trim() }
        if ($trimmed) { $packages += $trimmed }
    }

    return $packages
}

# 检查是否以管理员身份运行
function Test-IsAdmin {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

# 以管理员身份重新启动脚本（提权）
function Restart-AsAdmin {
    param([string]$ArgumentList)
    Write-Log "Requesting administrator privileges..." -Level Warn
    $psCmd = if ($IsCoreClr) { 'pwsh' } else { 'powershell' }
    $args = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $ArgumentList)
    Start-Process -FilePath $psCmd -ArgumentList $args -Verb RunAs
}

# 汇总结果对象的构造器
function New-Summary {
    param([int]$Succeeded, [int]$Failed, [int]$Skipped)
    return [pscustomobject]@{
        Succeeded = $Succeeded
        Failed    = $Failed
        Skipped   = $Skipped
        Total     = $Succeeded + $Failed + $Skipped
    }
}

# 打印汇总
function Write-Summary {
    param([string]$Title, $Summary)
    Write-Host ""
    Write-Log "=== $Title ===" -Level Step
    Write-Log "Succeeded : $($Summary.Succeeded)" -Level Ok
    if ($Summary.Skipped -gt 0) { Write-Log "Skipped   : $($Summary.Skipped)" -Level Info }
    if ($Summary.Failed -gt 0)  { Write-Log "Failed    : $($Summary.Failed)" -Level Error }
    else                        { Write-Log "Failed    : $($Summary.Failed)" -Level Info }
    Write-Log "Total     : $($Summary.Total)" -Level Info
}

# 打开项目 compose 目录的说明提示
function Show-ServiceHint {
    Write-Log "Hint: To start dev services, run:" -Level Info
    Write-Host "    docker compose -f .\compose\docker-compose.yml up -d" -ForegroundColor Cyan
}
