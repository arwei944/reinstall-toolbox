# ==============================================================================
# Configure-System.ps1 - 系统配置模板（可选，默认全部关闭）
# ------------------------------------------------------------------------------
# 电脑重装后常见的 Windows 系统设置。默认所有项均为 $false（不执行），
# 按需把对应开关改为 $true 即可。每项独立、可逆、可反复运行。
#
# 用法：
#   .\scripts\Configure-System.ps1            # 执行开启的项
#   .\scripts\Configure-System.ps1 -DryRun   # 演练：只打印将执行的项
#   .\scripts\Configure-System.ps1 -Section Explorer,Privacy   # 只跑指定分组
# ==============================================================================

[CmdletBinding()]
param(
    [string]$LogFile = '',
    [switch]$DryRun,
    [string[]]$Section = @(),   # 空 = 全部
    [switch]$DumpConfig         # 仅输出配置结构 JSON（供 Web 面板读取），不执行任何修改
)

. (Join-Path $PSScriptRoot 'common.ps1')
if (-not $LogFile) { $LogFile = Join-Path (Get-ProjectRoot) 'setup.log' }

# ==============================================================================
# 配置开关（把需要的改为 $true）
# ==============================================================================
$cfg = @{
    # ---- Explorer 资源管理器 ----
    Explorer  = @{
        ShowFileExtensions   = $false  # 显示文件扩展名
        ShowHiddenFiles      = $false  # 显示隐藏文件
        ShowEmptyDrives      = $false  # 隐藏文件资源管理器中的空驱动器
    }

    # ---- Taskbar 任务栏 ----
    Taskbar   = @{
        HideTaskViewButton  = $false  # 隐藏任务视图按钮
        HideChatButton      = $false  # 隐藏聊天/Teams 按钮（旧版）
        AlignTaskbarLeft    = $false  # 任务栏左对齐（Win11）
    }

    # ---- Privacy 隐私 ----
    Privacy   = @{
        DisableTelemetry    = $false  # 关闭遥测数据收集（部分还原为强制项）
        DisableAds          = $false  # 关闭"开始菜单建议/广告"
        DisableTailoredAds  = $false  # 关闭个性化广告 ID
    }

    # ---- Performance 性能 ----
    Perf      = @{
        DisableAnimations   = $false  # 关闭窗口动画（老机器提速）
        HighPerformance     = $false  # 电源计划切换为"高性能"（台式机）
    }

    # ---- Desktop 桌面 ----
    Desktop   = @{
        EnableDarkMode           = $false  # 应用深色模式
        DisableTransparency      = $false  # 关闭任务栏/开始菜单透明效果
        HideDesktopIcons         = $false  # 隐藏桌面所有图标
        NumLockOnStart           = $false  # 开机启用数字小键盘
        ShowThisPCOnDesktop      = $false  # 桌面显示"此电脑"图标
    }

    # ---- System 系统 ----
    System    = @{
        DisableGameBar           = $false  # 关闭游戏栏（Game Bar / 后台录制）
        DisableAutoPlay          = $false  # 关闭自动播放
    }

    # ---- Update 更新 ----
    Update    = @{
        DisableDriverUpdates     = $false  # 关闭驱动程序自动更新
        DisableAutoUpdate        = $false  # 关闭 Windows 自动更新（慎重）
    }

    # ---- LockScreen 锁屏 ----
    LockScreen = @{
        DisableLockScreen        = $false  # 禁用锁屏
        DisableFirstLogonAnimation = $false  # 关闭登录欢迎动画
    }
}

# ==============================================================================
# 配置项中文说明（供 Web 面板展示；与 $cfg 的键一一对应）
# ==============================================================================
$cfgMeta = @{
    # ---- Explorer ----
    'Explorer.ShowFileExtensions'  = '显示文件扩展名'
    'Explorer.ShowHiddenFiles'     = '显示隐藏文件'
    'Explorer.ShowEmptyDrives'     = '显示空驱动器'
    # ---- Taskbar ----
    'Taskbar.HideTaskViewButton'   = '隐藏任务视图按钮'
    'Taskbar.HideChatButton'       = '隐藏聊天/Teams 按钮'
    'Taskbar.AlignTaskbarLeft'     = '任务栏左对齐（Win11）'
    # ---- Privacy ----
    'Privacy.DisableTelemetry'     = '关闭遥测数据收集'
    'Privacy.DisableAds'           = '关闭开始菜单建议/广告'
    'Privacy.DisableTailoredAds'   = '关闭个性化广告 ID'
    # ---- Performance ----
    'Perf.DisableAnimations'       = '关闭窗口动画'
    'Perf.HighPerformance'         = '电源计划切为高性能'
    # ---- Desktop ----
    'Desktop.EnableDarkMode'           = '应用深色模式'
    'Desktop.DisableTransparency'      = '关闭透明效果'
    'Desktop.HideDesktopIcons'         = '隐藏桌面图标'
    'Desktop.NumLockOnStart'           = '开机启用数字小键盘'
    'Desktop.ShowThisPCOnDesktop'      = '桌面显示"此电脑"'
    # ---- System ----
    'System.DisableGameBar'            = '关闭游戏栏/后台录制'
    'System.DisableAutoPlay'           = '关闭自动播放'
    # ---- Update ----
    'Update.DisableDriverUpdates'      = '关闭驱动自动更新'
    'Update.DisableAutoUpdate'         = '关闭 Windows 自动更新（慎重）'
    # ---- LockScreen ----
    'LockScreen.DisableLockScreen'         = '禁用锁屏'
    'LockScreen.DisableFirstLogonAnimation' = '关闭登录欢迎动画'
}

# ==============================================================================
# 从 config\system-config.json 合并覆盖（Web 面板保存的开关，可覆盖上面的默认值）
# ==============================================================================
$sysCfgPath = Join-Path (Get-ProjectRoot) 'config\system-config.json'
$saved = $null
if (Test-Path $sysCfgPath) {
    try {
        $reader = New-Object System.IO.StreamReader($sysCfgPath, [System.Text.Encoding]::UTF8)
        try { $saved = $reader.ReadToEnd() | ConvertFrom-Json } finally { $reader.Close() }
    }
    catch {
        Write-Log "system-config.json 读取失败，使用默认配置: $($_.Exception.Message)" -Level Warn -LogFile $LogFile
        $saved = $null
    }
    if ($saved) {
        foreach ($prop in $saved.PSObject.Properties) {
            $dot = $prop.Name.IndexOf('.')
            if ($dot -le 0) { continue }
            $g = $prop.Name.Substring(0, $dot)
            $k = $prop.Name.Substring($dot + 1)
            if ($cfg.ContainsKey($g) -and $cfg[$g].ContainsKey($k) -and $prop.Value -is [bool]) {
                $cfg[$g][$k] = [bool]$prop.Value
            }
        }
    }
}

# ==============================================================================
# -DumpConfig：仅输出配置结构 JSON（供 Web 面板读取），不做任何修改
# ==============================================================================
if ($DumpConfig) {
    $items = @()
    foreach ($groupName in $cfg.Keys) {
        foreach ($item in $cfg[$groupName].GetEnumerator()) {
            $key = "$groupName.$($item.Key)"
            $items += [pscustomobject]@{
                group   = $groupName
                key     = $item.Key
                label   = $cfgMeta[$key]
                enabled = [bool]$item.Value
            }
        }
    }
    $payload = [pscustomobject]@{
        groups = @($cfg.Keys | Sort-Object)
        items  = @($items)
    }
    $payload | ConvertTo-Json -Depth 5
    exit 0
}

# ==============================================================================
# 执行器：只运行已开启且属于所选分组的项
# ==============================================================================
$changed = 0
foreach ($groupName in $cfg.Keys) {
    if ($Section.Count -gt 0 -and $Section -notcontains $groupName) { continue }

    foreach ($item in $cfg[$groupName].GetEnumerator()) {
        if (-not $item.Value) { continue }
        $name = "$groupName.$($item.Key)"
        $changed++

        if ($DryRun) {
            Write-Log "[DRY-RUN] would configure: $name" -Level Info
            continue
        }

        try {
            switch ($name) {
                # ---- Explorer ----
                'Explorer.ShowFileExtensions' {
                    Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced' -Name 'HideFileExt' -Value 0 -Type DWord
                }
                'Explorer.ShowHiddenFiles' {
                    Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced' -Name 'Hidden' -Value 1 -Type DWord
                }
                'Explorer.ShowEmptyDrives' {
                    Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced' -Name 'HideDrivesWithNoMedia' -Value 0 -Type DWord
                }

                # ---- Taskbar ----
                'Taskbar.HideTaskViewButton' {
                    Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced' -Name 'ShowTaskViewButton' -Value 0 -Type DWord
                }
                'Taskbar.HideChatButton' {
                    Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced' -Name 'TaskbarMn' -Value 0 -Type DWord
                }
                'Taskbar.AlignTaskbarLeft' {
                    # Win11：TaskbarAl = 0 居中、1 左对齐（命名与值方向一致）
                    Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced' -Name 'TaskbarAl' -Value 1 -Type DWord
                }

                # ---- Privacy ----
                'Privacy.DisableTelemetry' {
                    Set-ItemProperty -Path 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\DataCollection' -Name 'AllowTelemetry' -Value 0 -Type DWord -ErrorAction SilentlyContinue
                }
                'Privacy.DisableAds' {
                    Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager' -Name 'SubscribedContent-338389Enabled' -Value 0 -Type DWord
                }
                'Privacy.DisableTailoredAds' {
                    Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Privacy' -Name 'TailoredExperiencesWithDiagnosticDataEnabled' -Value 0 -Type DWord
                }

                # ---- Performance ----
                'Perf.DisableAnimations' {
                    Set-ItemProperty -Path 'HKCU:\Control Panel\Desktop\WindowMetrics' -Name 'MinAnimate' -Value 0 -Type String
                }
                'Perf.HighPerformance' {
                    powercfg /setactive SCHEME_MIN
                }

                # ---- Desktop ----
                'Desktop.EnableDarkMode' {
                    Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize' -Name 'AppsUseLightTheme' -Value 0 -Type DWord
                }
                'Desktop.DisableTransparency' {
                    Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize' -Name 'EnableTransparency' -Value 0 -Type DWord
                }
                'Desktop.HideDesktopIcons' {
                    Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced' -Name 'HideIcons' -Value 1 -Type DWord
                }
                'Desktop.NumLockOnStart' {
                    Set-ItemProperty -Path 'HKCU:\Control Panel\Keyboard' -Name 'InitialKeyboardIndicators' -Value '2' -Type String
                }
                'Desktop.ShowThisPCOnDesktop' {
                    Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\HideDesktopIcons\NewStartPanel' -Name '{20D04FE0-3AEA-1069-A2D8-08002B30309D}' -Value 0 -Type DWord
                }

                # ---- System ----
                'System.DisableGameBar' {
                    Set-ItemProperty -Path 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\GameDVR' -Name 'AppCaptureEnabled' -Value 0 -Type DWord -ErrorAction SilentlyContinue
                    Set-ItemProperty -Path 'HKCU:\System\GameConfigStore' -Name 'GameDVR_Enabled' -Value 0 -Type DWord -ErrorAction SilentlyContinue
                }
                'System.DisableAutoPlay' {
                    Set-ItemProperty -Path 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\AutoplayHandlers' -Name 'DisableAutoplay' -Value 1 -Type DWord
                }

                # ---- Update ----
                'Update.DisableDriverUpdates' {
                    Set-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\DriverSearching' -Name 'SearchOrderConfig' -Value 0 -Type DWord -ErrorAction SilentlyContinue
                }
                'Update.DisableAutoUpdate' {
                    Set-ItemProperty -Path 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU' -Name 'NoAutoUpdate' -Value 1 -Type DWord -ErrorAction SilentlyContinue
                }

                # ---- LockScreen ----
                'LockScreen.DisableLockScreen' {
                    Set-ItemProperty -Path 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\Personalization' -Name 'NoLockScreen' -Value 1 -Type DWord -ErrorAction SilentlyContinue
                }
                'LockScreen.DisableFirstLogonAnimation' {
                    Set-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System' -Name 'EnableFirstLogonAnimation' -Value 0 -Type DWord -ErrorAction SilentlyContinue
                }

                default {
                    Write-Log "Unknown config item: $name (skipped)" -Level Warn -LogFile $LogFile
                }
            }
            Write-Log "Configured: $name" -Level Ok -LogFile $LogFile
        }
        catch {
            Write-Log "Failed to configure $name : $($_.Exception.Message)" -Level Error -LogFile $LogFile
        }
    }
}

if ($changed -eq 0) {
    Write-Log 'No system tweaks enabled. Edit $cfg in Configure-System.ps1 to enable items.' -Level Info -LogFile $LogFile
}
else {
    Write-Log "System configuration finished ($changed item(s)). Restart Explorer or sign out to apply." -Level Info -LogFile $LogFile
}
