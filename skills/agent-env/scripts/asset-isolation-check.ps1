<#
.SYNOPSIS
    体检生图资产库的环境隔离：每个机器人一个库、库不在系统盘、全局指针指向已知库、
    没被环境变量锁死、配了 MCP 实例的机器人只能看到自己的库。

.DESCRIPTION
    只读检查，不改任何东西。检查项：
      1. 资产根目录下每个库的结构齐全（图片 / 索引 / 运行时 / 配置）
      2. 库都不在系统盘
      3. 全局指针 location.json 指向某个已知库，且不在系统盘
      4. 用户级 IMAGE_ASSETS_ROOT 没设（设了会把面板锁死、让「只切换」失效）
      5. 给了 -Bot / -Root 时：该机器人的库是已知库；它名下的 MCP 工具命令里的 --root 必须等于自己的库
      6. 索引记录指向的图片都存在（坏记录会被插件静默跳过）

    退出码：0 = 没有 FAIL；1 = 有 FAIL。

.EXAMPLE
    pwsh -File asset-isolation-check.ps1 -AssetsRoot F:\assets
    pwsh -File asset-isolation-check.ps1 -AssetsRoot F:\assets -Bot GameDevRobot -Root F:\assets\GameDevRobot
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$AssetsRoot,
    [string[]]$Bot = @(),
    [string[]]$Root = @()
)

$ErrorActionPreference = 'Continue'
$script:fail = 0
$script:warn = 0

function Ok($m)   { Write-Host ("  [OK]   " + $m) }
function Bad($m)  { Write-Host ("  [FAIL] " + $m) -ForegroundColor Red;    $script:fail++ }
function Warn($m) { Write-Host ("  [WARN] " + $m) -ForegroundColor Yellow; $script:warn++ }
function Head($t) { Write-Host ""; Write-Host ("== " + $t + " ==") -ForegroundColor Cyan }

# 用 pwsh -File 调用时，-Bot a,b 会被当成一个带逗号的字符串；这里统一拆开
$Bot  = @($Bot  | ForEach-Object { $_ -split ',' } | Where-Object { $_.Trim() })
$Root = @($Root | ForEach-Object { $_ -split ',' } | Where-Object { $_.Trim() })

$sysDrive = if ($env:SystemDrive) { $env:SystemDrive.ToUpper() } else { 'C:' }
function On-SystemDrive([string]$p) {
    $u = $p.ToUpper()
    return ($u -eq $sysDrive) -or $u.StartsWith($sysDrive + '\')
}

$assetsRoot = [System.IO.Path]::GetFullPath($AssetsRoot)
if (-not (Test-Path -LiteralPath $assetsRoot)) {
    Write-Error ("资产根目录不存在: " + $assetsRoot)
    exit 1
}

# ── 1. 库目录 ─────────────────────────────────────────────────────────────────
Head "库目录"
$libs = @(Get-ChildItem -LiteralPath $assetsRoot -Directory -Force -ErrorAction SilentlyContinue |
          Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName '图片') })
if ($libs.Count -eq 0) { Warn ("资产根目录下没有库（应含「图片」子目录）: " + $assetsRoot) }
foreach ($lib in $libs) {
    $missing = @('图片', '索引', '运行时', '配置') | Where-Object { -not (Test-Path -LiteralPath (Join-Path $lib.FullName $_)) }
    if ($missing.Count -gt 0) {
        Warn ("{0} 缺子目录：{1}" -f $lib.Name, ($missing -join '、'))
    } elseif (On-SystemDrive $lib.FullName) {
        Bad ("{0} 在系统盘上：{1}" -f $lib.Name, $lib.FullName)
    } else {
        Ok ("{0}  {1}" -f $lib.Name, $lib.FullName)
    }
}
$known = @($libs | ForEach-Object { $_.FullName.TrimEnd('\') })

# ── 2. 全局指针 ───────────────────────────────────────────────────────────────
Head "全局指针（面板上的「当前」）"
$locator = if ($env:APPDATA) { Join-Path $env:APPDATA 'openchamber-image-assets\location.json' } else { $null }
if (-not $locator -or -not (Test-Path -LiteralPath $locator)) {
    Warn "没有 location.json：面板会回落到出厂默认（用户主目录，在系统盘）。在面板里「只切换」到某个库即可。"
} else {
    $loc = $null
    try { $loc = Get-Content -LiteralPath $locator -Raw | ConvertFrom-Json } catch { $loc = $null }
    if (-not $loc -or -not $loc.root) {
        Bad "location.json 读不出来或没有 root"
    } else {
        $ptr = [System.IO.Path]::GetFullPath([string]$loc.root).TrimEnd('\')
        if ($known -contains $ptr) { Ok ("指向已知库：" + $ptr) } else { Bad ("指向未知位置：{0}（不在 {1} 的库集合里）" -f $ptr, $assetsRoot) }
        if (On-SystemDrive $ptr) { Bad ("指针指向系统盘：" + $ptr) }
    }
}

# ── 3. 环境变量 ───────────────────────────────────────────────────────────────
Head "环境变量"
$envRoot = [Environment]::GetEnvironmentVariable('IMAGE_ASSETS_ROOT', 'User')
if ($envRoot) {
    Bad ("用户级 IMAGE_ASSETS_ROOT 已设（{0}）。它优先级最高，会把面板锁死、让「只切换」失效；而且它是全局的，不能按机器人隔离。确认要锁就接受这个后果，否则删掉它。" -f $envRoot)
} else {
    Ok "用户级 IMAGE_ASSETS_ROOT 未设（面板可切换）"
}

# ── 4. 机器人 → 库 ────────────────────────────────────────────────────────────
if ($Bot.Count -gt 0 -or $Root.Count -gt 0) {
    Head "机器人 → 库"
    if ($Bot.Count -ne $Root.Count) {
        Bad "-Bot 与 -Root 的个数必须相同"
    } else {
        for ($i = 0; $i -lt $Bot.Count; $i++) {
            $b = $Bot[$i]
            $r = [System.IO.Path]::GetFullPath($Root[$i]).TrimEnd('\')
            if ($known -notcontains $r) { Bad ("{0} 的库不在已知库里：{1}" -f $b, $r); continue }

            $detail = $null
            if (Get-Command orca -ErrorAction SilentlyContinue) {
                try {
                    $own = (& orca bot tools --bot $b --json 2>$null | Out-String | ConvertFrom-Json).result.own
                    $hit = @($own | Where-Object { $_.detail -like '*asset-mcp-launch*' })
                    if ($hit.Count -gt 0) { $detail = [string]$hit[0].detail }
                } catch { }
            }
            if (-not $detail) {
                Ok ("{0} → {1}（没配 MCP 实例：走命令行按 --root 读写）" -f $b, $r)
                continue
            }
            $m = [regex]::Match($detail, '--root\s+"?([^"\s]+)"?')
            if (-not $m.Success) {
                Bad ("{0} 的 MCP 命令里没有 --root：{1}" -f $b, $detail)
            } elseif ([System.IO.Path]::GetFullPath($m.Groups[1].Value).TrimEnd('\') -ne $r) {
                Bad ("{0} 的 MCP 实例指向别的库：{1}（应为 {2}）" -f $b, $m.Groups[1].Value, $r)
            } else {
                Ok ("{0} → {1}（MCP 实例已钉在自己的库）" -f $b, $r)
            }
        }
    }
}

# ── 5. 索引记录 ───────────────────────────────────────────────────────────────
Head "索引记录"
foreach ($lib in $libs) {
    $idx = Join-Path $lib.FullName '索引'
    $total = 0
    $bad = 0
    foreach ($f in @(Get-ChildItem -LiteralPath $idx -Filter '*.json' -File -ErrorAction SilentlyContinue)) {
        $total++
        try {
            $rec = Get-Content -LiteralPath $f.FullName -Raw | ConvertFrom-Json
            if (-not $rec.id -or -not $rec.file) { $bad++; continue }
            if (-not (Test-Path -LiteralPath (Join-Path $lib.FullName ([string]$rec.file)))) { $bad++ }
        } catch { $bad++ }
    }
    if ($bad -gt 0) {
        Warn ("{0}：{1}/{2} 条索引记录无效（缺 id/file 或图片不存在），插件会静默跳过它们" -f $lib.Name, $bad, $total)
    } else {
        Ok ("{0}：{1} 条索引记录有效" -f $lib.Name, $total)
    }
}

Write-Host ""
Write-Host "提醒：面板的「回到默认」会把库指回 <用户主目录>\openchamber-image-assets（系统盘），不要点。"
if ($script:fail -eq 0) {
    Write-Host ("结论：没有 FAIL" + $(if ($script:warn) { "，有 " + $script:warn + " 处 WARN" } else { "" }) + "。") -ForegroundColor Green
    exit 0
}
Write-Host ("结论：" + $script:fail + " 处 FAIL，" + $script:warn + " 处 WARN。") -ForegroundColor Red
exit 1
