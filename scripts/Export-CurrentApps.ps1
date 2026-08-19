# ==============================================================================
# Export-CurrentApps.ps1 - 从当前机器导出已安装的 winget 应用清单
# ------------------------------------------------------------------------------
# 用途：重装前先跑一次，把当前通过 winget 安装的软件导出为清单文件，
#       重装后用 setup.ps1 或 Install-WingetPackages.ps1 一键装回。
#
# 用法：
#   .\scripts\Export-CurrentApps.ps1                       # 导出到 config\winget-packages.exported.txt
#   .\scripts\Export-CurrentApps.ps1 -Path .\config\winget-packages.txt   # 覆盖指定文件
#   .\scripts\Export-CurrentApps.ps1 -NoExclude            # 不排除运行时/依赖包
# ==============================================================================

[CmdletBinding()]
param(
    [string]$Path = '',
    [switch]$NoExclude
)

. (Join-Path $PSScriptRoot 'common.ps1')
$projectRoot = Get-ProjectRoot

if (-not $Path) {
    $Path = Join-Path $projectRoot 'config\winget-packages.exported.txt'
}

# ---- 不想导出的依赖/运行时包前缀（按需增删）----
$excludePrefixes = @(
    'Microsoft.VCRedist.',
    'Microsoft.VCLibs.',
    'Microsoft.DotNet.Native',
    'Microsoft.WindowsAppRuntime.',
    'Microsoft.UI.Xaml.',
    'Microsoft.WebView2Runtime',
    'Microsoft.WindowsStore',
    'Microsoft.Winget.Source_'
)

if (-not (Test-Command 'winget')) {
    Write-Log "winget not found." -Level Error
    exit 1
}

Write-Log "Reading installed winget packages..." -Level Info

# 用 winget export 生成 JSON，解析 PackageIdentifier（比解析表格列宽更可靠）
$jsonPath = Join-Path $env:TEMP ("winget-export-{0}.json" -f ([guid]::NewGuid().ToString('N')))
try {
    $null = & winget export -o $jsonPath --source winget --accept-source-agreements --disable-interactivity 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Log "winget export failed (exit=$LASTEXITCODE)." -Level Error
        exit 1
    }

    $reader = New-Object System.IO.StreamReader($jsonPath, [System.Text.Encoding]::UTF8)
    try { $json = $reader.ReadToEnd() | ConvertFrom-Json } finally { $reader.Close() }

    $ids = @()
    foreach ($source in $json.Sources) {
        foreach ($pkg in $source.Packages) {
            $id = $pkg.PackageIdentifier
            if ($id) { $ids += $id }
        }
    }
    $ids = @($ids | Sort-Object -Unique)
}
finally {
    Remove-Item -Path $jsonPath -ErrorAction SilentlyContinue
}

if (-not $NoExclude) {
    $before = $ids.Count
    $ids = @($ids | Where-Object {
        $excluded = $false
        foreach ($prefix in $excludePrefixes) {
            if ($_.StartsWith($prefix, [System.StringComparison]::OrdinalIgnoreCase)) {
                $excluded = $true
                break
            }
        }
        -not $excluded
    })
    Write-Log "Excluded $($before - $ids.Count) dependency/runtime package(s)." -Level Info
}

# ---- 写出清单 ----
$header = @(
    '# =============================================================================='
    '# 本文件由 Export-CurrentApps.ps1 自动生成'
    '# 生成时间: ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
    '# 内容: 当前机器已安装的 winget 源应用（已排除运行时/依赖包）'
    '# 重装后使用: .\setup.ps1 或 .\scripts\Install-WingetPackages.ps1'
    '# =============================================================================='
    ''
)

$content = $header + $ids
Set-Content -Path $Path -Value $content -Encoding UTF8

Write-Log "Exported $($ids.Count) packages to: $Path" -Level Ok
