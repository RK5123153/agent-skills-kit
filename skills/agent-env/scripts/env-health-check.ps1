<#
.SYNOPSIS
    体检「多 Agent 环境」：布局（junction、环境变量）与 claude-mem 记忆库。

.DESCRIPTION
    把文档里写死的断言和这台机器的实际情况逐条对照，报出漂移。
    覆盖六类：

      ① junction 还在不在、指向变没变、目标还在不在
      ② 环境变量设了没、指向的目录在不在
      ③ Agent 钩子配置里有没有指向已不存在目录的路径（静默失效）
      ④ claude-mem 的 worker 在不在、凭据对不对、记忆库在不在长
      ⑤ claude-mem 数据目录下的脚本与配置是否齐全
      ⑥ 文档本身：快照多久没更新

    退出码：0 = 没有 FAIL 项；1 = 有 FAIL。

.EXAMPLE
    pwsh -File env-health-check.ps1
    pwsh -File env-health-check.ps1 -ConfigDir D:\Claude -DataDir D:\ClaudeMem -SpecPath .\layout.json
#>
[CmdletBinding()]
param(
    [string]$ConfigDir,
    [string]$DataDir,
    [string]$ClaudeMemDir,
    [string]$SpecPath,          # JSON：{"junctions":[{"src":..,"target":..}],"envVars":{"NAME":"期望值"}}
    [switch]$SkipNetwork
)

$ErrorActionPreference = 'Continue'
$script:fail = 0
$script:warn = 0

function Ok($msg)   { Write-Host ("  [OK]   " + $msg) }
function Bad($msg)  { Write-Host ("  [FAIL] " + $msg) -ForegroundColor Red;    $script:fail++ }
function Warn($msg) { Write-Host ("  [WARN] " + $msg) -ForegroundColor Yellow; $script:warn++ }
function Head($t)  { Write-Host ""; Write-Host ("== " + $t + " ==") -ForegroundColor Cyan }

if (-not $ConfigDir)     { $ConfigDir     = $env:CLAUDE_CONFIG_DIR }
if (-not $ClaudeMemDir)  { $ClaudeMemDir  = $env:CLAUDE_MEM_DATA_DIR }
if (-not $ConfigDir)     { $ConfigDir     = Join-Path $env:USERPROFILE '.claude' }
if (-not $ClaudeMemDir)  { $ClaudeMemDir  = Join-Path $env:USERPROFILE '.claude-mem' }
if (-not $DataDir)       { $DataDir       = Split-Path -Parent $ConfigDir }

# ── 规格：junction 与环境变量的期望值 ──────────────────────────────────────────
$junctions = @()
$envVars = @{}
if ($SpecPath -and (Test-Path -LiteralPath $SpecPath)) {
    $spec = Get-Content -LiteralPath $SpecPath -Raw | ConvertFrom-Json
    foreach ($j in $spec.junctions) { $junctions += @{ src = $j.src; target = $j.target } }
    if ($spec.envVars) {
        foreach ($p in $spec.envVars.PSObject.Properties) { $envVars[$p.Name] = [string]$p.Value }
    }
} else {
    # 没有规格文件时，用通用约定推导：家目录下的点目录 → 数据目录
    foreach ($name in 'claude', 'claude-mem', 'config', 'codex', 'gemini', 'grok', 'minimax', 'copilot', 'cc-switch') {
        $junctions += @{ src = (Join-Path $env:USERPROFILE ('.' + $name)); target = (Join-Path $DataDir $name) }
    }
    $envVars['CLAUDE_CONFIG_DIR']     = $ConfigDir
    $envVars['CLAUDE_MEM_DATA_DIR']   = $ClaudeMemDir
}

# ── ① junction ────────────────────────────────────────────────────────────────
Head "junction"
foreach ($j in $junctions) {
    if (-not (Test-Path -LiteralPath $j.src)) { Bad ("不存在: " + $j.src); continue }
    $i = Get-Item -LiteralPath $j.src -Force
    if ($i.LinkType -ne 'Junction') {
        # 有意摘掉的 junction 会留下一个只装少量配置的真实目录（小体积）；
        # 应用把链接重建成了普通目录、且里面在长数据，才是真问题。
        $bytes = (Get-ChildItem -LiteralPath $j.src -Recurse -File -Force -ErrorAction SilentlyContinue |
                  Measure-Object Length -Sum).Sum
        if ($bytes -lt 1MB) {
            Warn ("不是 junction，但里面只有 {0:N0} KB（可能是有意摘掉的链接）: {1}" -f ($bytes / 1KB), $j.src)
        } else {
            Bad ("不是 junction 且里面有 {0:N1} MB 数据（应用重建了目录?）: {1}" -f ($bytes / 1MB), $j.src)
        }
        continue
    }
    $t = ($i.Target -join ',')
    if (-not (Test-Path -LiteralPath $t)) { Bad ("目标目录不存在: " + $j.src + " -> " + $t); continue }
    if ($j.target -and $t -ne $j.target) { Warn ("指向变了: " + $j.src + " -> " + $t + "（规格写的是 " + $j.target + "）") }
    else { Ok ($j.src + " -> " + $t) }
}

# ── ② 环境变量 ────────────────────────────────────────────────────────────────
Head "环境变量"
foreach ($k in $envVars.Keys) {
    $v = [Environment]::GetEnvironmentVariable($k, 'User')
    if (-not $v) { Warn ("$k 没设（用户级）"); continue }
    if ($envVars[$k] -and $v -ne $envVars[$k]) { Warn ("$k = $v （规格写的是 " + $envVars[$k] + "）") }
    elseif (-not (Test-Path -LiteralPath $v)) { Bad ("$k 指向的目录不存在: " + $v) }
    else { Ok ("$k = $v") }
}

# ── ③ 钩子里的失效路径（静默故障）─────────────────────────────────────────────
Head "Agent 钩子配置里的失效路径"
$hookFiles = @()
if (Test-Path -LiteralPath $DataDir) {
    $hookFiles = Get-ChildItem -Path $DataDir -Recurse -Filter 'hooks.json' -File -ErrorAction SilentlyContinue |
                 Where-Object { $_.FullName -notlike '*\work-view\*' }
}
$stale = 0
foreach ($f in $hookFiles) {
    $text = Get-Content -LiteralPath $f.FullName -Raw
    # 抽出命令里出现的绝对路径，逐个确认存在
    foreach ($m in [regex]::Matches($text, '[A-Za-z]:[\\/][^"'']{6,200}?(?:\.cjs|\.js|\.exe)')) {
        $p = $m.Value -replace '/', '\'
        if (-not (Test-Path -LiteralPath $p)) {
            Bad ("钩子指向不存在的文件: " + $p + "   ← " + $f.FullName)
            $stale++
        }
    }
}
if ($stale -eq 0) { Ok ("检查了 " + $hookFiles.Count + " 个 hooks.json，没有失效路径") }

# ── ④ claude-mem ──────────────────────────────────────────────────────────────
Head "claude-mem 记忆库"
$cmExe = $null
foreach ($cand in @((Join-Path $ClaudeMemDir 'bin\claude-mem.exe'),
                    (Join-Path $ClaudeMemDir 'local\bin\claude-mem.exe'),
                    (Join-Path $ClaudeMemDir 'local\bin\claude-mem.cmd'))) {
    if (Test-Path -LiteralPath $cand) { $cmExe = $cand; break }
}
if ($cmExe) {
    $status = & $cmExe status 2>&1 | Out-String
    if ($status -match 'Worker is running') {
        Ok ("worker 在跑: " + (($status -split "`n" | Where-Object { $_ -match 'PID|Port|Version' }) -join ' | ').Trim())
    } else { Bad "worker 没在跑" }
} else { Warn ("没找到 worker 可执行文件（试过 bin\ 与 local\bin\）: " + $ClaudeMemDir) }

function Get-Fp([string]$s) {
    if (-not $s) { return 'none' }
    $sha = [Security.Cryptography.SHA256]::Create()
    return [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($s))).Replace('-', '').Substring(0, 12)
}
$envFile = Join-Path $ClaudeMemDir '.env'
$sjFile  = Join-Path $ConfigDir 'settings.json'
$memTok = $null
foreach ($l in (Get-Content -LiteralPath $envFile -ErrorAction SilentlyContinue)) {
    if ($l -match '^\s*ANTHROPIC_AUTH_TOKEN\s*=\s*(.+?)\s*$') { $memTok = $Matches[1].Trim('"', "'") }
}
$cliTok = $null
if (Test-Path -LiteralPath $sjFile) {
    $j = Get-Content -LiteralPath $sjFile -Raw | ConvertFrom-Json
    if ($j.env) { $cliTok = [string]$j.env.ANTHROPIC_AUTH_TOKEN }
}
if ($memTok -and $cliTok) {
    if ((Get-Fp $memTok) -eq (Get-Fp $cliTok)) { Ok ("观察器凭据与 CLI 一致 (fp=" + (Get-Fp $memTok) + ")") }
    else { Bad "观察器凭据与 CLI 不一致 → 跑 claude-mem-env-restore.py 再 npx claude-mem restart" }
} elseif (-not $SkipNetwork) {
    Warn ("没取到两边的 token（.env 或 settings.json 的 env 块缺）")
}

$db = Join-Path $ClaudeMemDir 'claude-mem.db'
if (Test-Path -LiteralPath $db) {
    $py = @'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
print(c.execute("select count(*) from observations").fetchone()[0])
'@
    $tmp = Join-Path $env:TEMP ('cm_count_' + [guid]::NewGuid().ToString('N').Substring(0, 6) + '.py')
    Set-Content -LiteralPath $tmp -Value $py -Encoding UTF8
    $n = (python $tmp $db 2>$null | Select-Object -Last 1)
    Remove-Item $tmp -Force -ErrorAction SilentlyContinue
    if ($n -match '^\d+$') { Ok ("observations = " + $n) } else { Warn "读不到 observation 数量" }
} else { Bad ("记忆库文件不存在: " + $db) }

# ── ⑤ 数据目录下的脚本与配置 ──────────────────────────────────────────────────
Head "记忆库目录下的文件"
foreach ($f in @('.env', 'settings.json', 'bin')) {
    $p = Join-Path $ClaudeMemDir $f
    if (Test-Path -LiteralPath $p) { Ok ($f) } else { Warn ("缺失: " + $p) }
}

# ── ⑥ 文档快照 ────────────────────────────────────────────────────────────────
Head "文档"
$snapshot = Join-Path (Split-Path -Parent $PSScriptRoot) 'references' 'snapshot.md'
if (Test-Path -LiteralPath $snapshot) {
    $txt = Get-Content -LiteralPath $snapshot -Raw
    if ($txt -match '(\d{4}-\d{2}-\d{2}) 更新') {
        $d = [datetime]::Parse($Matches[1])
        $days = [int]((Get-Date) - $d).TotalDays
        if ($days -gt 45) { Warn ("快照已 " + $days + " 天没更新（最后更新 " + $Matches[1] + "）") }
        else { Ok ("快照最后更新 " + $Matches[1] + "（" + $days + " 天前）") }
    }
}

Write-Host ""
if ($script:fail -eq 0) {
    Write-Host ("结论：没有 FAIL 项" + $(if ($script:warn) { "，有 " + $script:warn + " 处 WARN" } else { "" }) + "。") -ForegroundColor Green
    exit 0
} else {
    Write-Host ("结论：" + $script:fail + " 处 FAIL，" + $script:warn + " 处 WARN。上面标 FAIL 的先修。") -ForegroundColor Red
    exit 1
}
