# ==============================================================================
# Export-CurrentApps.ps1 - 从当前机器发现已安装应用并生成迁移清单
# ------------------------------------------------------------------------------
# 用途：重装前先跑一次，把本机安装的应用导出为清单，重装后用 setup.ps1 装回。
#
# 发现引擎（v1.3.0 升级）：
#   旧版用 `winget export`，仅能发现 winget 源可识别的包（本机约 49 个），
#   漏掉商店应用（MSIX）和厂商安装器安装的软件（ARP，如 Chrome / 微信）。
#   新版改用 `winget list` 全量扫描（可发现 100+ 项），并分类：
#     - winget / msstore 源  -> 主迁移清单（重装后 winget 可装回）
#     - ARP / MSIX（非托管）  -> 参考清单（winget 无对应包，仅供查看）
#
# 用法：
#   .\scripts\Export-CurrentApps.ps1                       # 默认导出
#   .\scripts\Export-CurrentApps.ps1 -NoExclude            # 不排除运行时/依赖包
#   .\scripts\Export-CurrentApps.ps1 -Path .\config\winget-packages.txt
#   .\scripts\Export-CurrentApps.ps1 -UnmanagedPath .\config\ref-unmanaged.txt
# ==============================================================================

[CmdletBinding()]
param(
    [string]$Path = '',
    [string]$UnmanagedPath = '',
    [switch]$NoExclude
)

. (Join-Path $PSScriptRoot 'common.ps1')
$projectRoot = Get-ProjectRoot

# 让子进程（winget）stdout 按 UTF-8 解码（PS5.1 默认按 ANSI 解码，中文会乱码）
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

if (-not $Path) {
    $Path = Join-Path $projectRoot 'config\winget-packages.exported.txt'
}
if (-not $UnmanagedPath) {
    $UnmanagedPath = Join-Path $projectRoot 'config\winget-packages.unmanaged.txt'
}

# ---- 排除的运行时/系统组件前缀（按需增删）----
$excludePrefixes = @(
    'Microsoft.VCRedist.'
    'Microsoft.VCLibs.'
    'Microsoft.DotNet.Native'
    'Microsoft.DotNet.DesktopRuntime'
    'Microsoft.NET.Native'
    'Microsoft.WindowsAppRuntime.'
    'Microsoft.WinAppRuntime.'
    'Microsoft.UI.Xaml.'
    'Microsoft.WebView2Runtime'
    'Microsoft.WindowsStore'
    'Microsoft.Winget.Source_'
)

if (-not (Test-Command 'winget')) {
    Write-Log "winget not found." -Level Error
    exit 1
}

Write-Log "Scanning installed applications (winget list)..." -Level Info

# ---- 1. winget list 全量扫描 ----
$output = & winget list --accept-source-agreements --disable-interactivity 2>&1
$text = $output -join "`n"

# ---- 2. 解析表格（winget list 列宽不定：名称 | ID | 版本 | [可用] | 源；源列可空）----
#    用 token 结构识别：ID = 点号前段含字母的 token（7zip.7zip 是 ID，9.0.30729.7523 是版本）
function Test-PkgIdLike {
    param([string]$t)
    $dot = $t.IndexOf('.')
    if ($dot -le 0) { return $false }
    $first = $t.Substring(0, $dot)
    return [bool]($first -match '[A-Za-z]')
}

$rows = @()
$inData = $false
foreach ($rawLine in ($text -split "`r?`n")) {
    if (-not $rawLine.Trim()) { continue }
    if (-not $inData) {
        if ($rawLine.Trim() -match '^-{5,}') { $inData = $true }
        continue
    }
    # 处理版本列的 '> ' 前缀（winget 对某些包输出 "> 3.13.5" → ">3.13.5"）
    $t = ($rawLine -replace '>\s+', '>').Trim()
    $toks = @($t -split '\s+')
    $src = $toks[-1]

    if ($src -eq 'winget' -or $src -eq 'msstore') {
        # 有源行：从右往左找 ID（点号前段含字母）
        $i = $toks.Count - 2
        while ($i -ge 0 -and -not (Test-PkgIdLike $toks[$i])) { $i-- }
        if ($i -lt 0) { continue }
        $rows += [pscustomobject]@{
            Name   = ($toks[0..($i - 1)] -join ' ')
            Id     = $toks[$i]
            Ver    = ''
            Avail  = ''
            Source = $src
        }
    }
    elseif ($t -match 'ARP\\|MSIX\\') {
        # 无源行：ARP（厂商安装器）/ MSIX（商店应用）→ 参考清单
        $type = 'ARP'
        if ($t -match 'MSIX\\') { $type = 'MSIX' }
        $parts = @($t -split '\s{2,}')
        if ($parts.Count -lt 2) { $parts = @($t -split '\s+') }   # 列间单空格时回退
        $rows += [pscustomobject]@{
            Name   = $parts[0].Trim()
            Id     = ''
            Ver    = $toks[-1]
            Avail  = ''
            Source = $type
        }
    }
}

# ---- 3. 分类 ----
$migratable = @($rows | Where-Object { $_.Source -eq 'winget' -or $_.Source -eq 'msstore' })

# ---- 3.5 ARP/MSIX 桌面应用 → winget 包映射 ----
# 厂商安装器/商店应用（ARP/MSIX）在 winget 中常有对应包（如 Google Chrome → Google.Chrome）。
# 映射命中的桌面应用并入主迁移清单，重装后 winget 可直接装回；未命中的保留参考清单。
$arpToWinget = [ordered]@{
    'Google Chrome'  = 'Google.Chrome'
    'Brave'          = 'Brave.Brave'
    'Clash Verge'    = 'ClashVergeRev.ClashVergeRev'
    'TradingView'    = 'TradingView.TradingViewDesktop'
    'Notepad--'      = 'ndd.Notepad--'
    'Power Automate' = 'Microsoft.PowerAutomateDesktop'
    'Weixin'         = 'Tencent.WeChat.Universal'
}
$unmanaged = @($rows | Where-Object { $_.Source -eq 'ARP' -or $_.Source -eq 'MSIX' })
$mapped = @()
if ($unmanaged.Count -gt 0) {
    foreach ($u in $unmanaged) {
        $mappedId = $null
        foreach ($key in $arpToWinget.Keys) {
            if ($u.Name -like "*$key*") { $mappedId = $arpToWinget[$key]; break }
        }
        if ($mappedId) {
            $mapped += [pscustomobject]@{
                Name   = $u.Name
                Id     = $mappedId
                Ver    = $u.Ver
                Avail  = ''
                Source = 'winget'   # 标记为可迁移
            }
        }
    }
    if ($mapped.Count -gt 0) {
        $migratable = @($migratable) + $mapped
        Write-Log "Mapped $($mapped.Count) desktop app(s) to winget: $((@($mapped.Id) -join ', '))" -Level Info
    }
}
$total = $rows.Count

# ---- 4. 排除运行时/依赖包（-NoExclude 跳过）----
$excluded = 0
if (-not $NoExclude) {
    $before = $migratable.Count
    $migratable = @($migratable | Where-Object {
        $isExcluded = $false
        foreach ($prefix in $excludePrefixes) {
            if ($_.Id.StartsWith($prefix, [System.StringComparison]::OrdinalIgnoreCase)) {
                $isExcluded = $true
                break
            }
        }
        -not $isExcluded
    })
    $excluded = $before - $migratable.Count
    if ($excluded -gt 0) {
        Write-Log "Excluded $excluded runtime/dependency package(s)." -Level Info
    }
}

# ---- 5. 写出主迁移清单 ----
$ids = @($migratable | ForEach-Object { $_.Id } | Sort-Object -Unique)
$header = @(
    '# =============================================================================='
    '# 本文件由 Export-CurrentApps.ps1 自动生成（winget list 引擎）'
    '# 生成时间: ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
    '# 内容: 本机可迁移的 winget/msstore 源应用 + 已映射的厂商安装器应用（默认已排除运行时依赖）'
    '# 重装后使用: .\setup.ps1 或 .\scripts\Install-WingetPackages.ps1'
    '# =============================================================================='
    ''
)
Set-Content -Path $Path -Value ($header + $ids) -Encoding UTF8

# ---- 6. 参考清单（ARP/MSIX，仅查看）——只保留桌面用户应用 ----
$unmanagedUser = @($unmanaged)
if ($unmanaged.Count -gt 0) {
    # 排除系统组件 / 驱动 / 运行时 / Windows 内置（按名称关键字匹配）
    $sysKeywords = @(
        'WinAppRuntime', 'Windows App Runtime', 'HEIF', 'HEVC', 'WebP', 'VP9',
        'Web 媒体', '视频扩展', '映像扩展', '图像扩展', 'Media Extension',
        'Speech Pack', '.Net Native', '.NET Native',
        'Windows Package Manager Source', 'Xbox', 'Game Speech',
        'Windows 计算器', 'Windows 相机', 'Windows 安全中心', '截图工具', '画图',
        '开始体验', 'NVIDIA', 'AMD', 'Visual C++', 'VCRedist'
    )
    $before = $unmanaged.Count
    $mappedNames = @($mapped | ForEach-Object { $_.Name })
    $unmanagedUser = @($unmanaged | Where-Object {
        if ($mappedNames -contains $_.Name) { return $false }   # 已映射到 winget（已并入主清单）
        $isSys = $false
        foreach ($kw in $sysKeywords) {
            if ($_.Name -like "*$kw*") { $isSys = $true; break }
        }
        -not $isSys
    })
    $sysExcluded = $before - $unmanagedUser.Count
    if ($sysExcluded -gt 0) {
        Write-Log "Excluded $sysExcluded system/driver/runtime app(s) from reference." -Level Info
    }
}

if ($unmanagedUser.Count -gt 0) {
    $ref = @(
        '# =============================================================================='
        '# 参考清单：未映射到 winget 包的桌面用户应用（仅查看，需手动处理）'
        '# 生成时间: ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
        '# 这些应用由厂商安装器（ARP）或商店 MSIX 安装，winget 无直接对应包。'
        '# 如需迁移，请在新电脑上手动安装。'
        '# 已排除系统组件 / 驱动 / 运行时 / Windows 内置应用。'
        '# =============================================================================='
        ''
        ('# 共 {0} 项' -f $unmanagedUser.Count)
        ''
    )
    foreach ($u in ($unmanagedUser | Sort-Object Source, Name)) {
        $ref += ('# [{0}] {1}  {2}' -f $u.Source, $u.Name, $u.Ver)
    }
    Set-Content -Path $UnmanagedPath -Value $ref -Encoding UTF8
    Write-Log "Unmanaged reference: $($unmanagedUser.Count) user apps -> $UnmanagedPath" -Level Info
}

# ---- 7. 统计 ----
Write-Log "Scan result: total=$total  migratable=$($migratable.Count) (mapped-from-arp=$($mapped.Count))  unmanaged=$($unmanaged.Count)  excluded=$excluded" -Level Ok -LogFile (Join-Path $projectRoot 'setup.log')
Write-Log "Exported $($ids.Count) packages to: $Path" -Level Ok -LogFile (Join-Path $projectRoot 'setup.log')
