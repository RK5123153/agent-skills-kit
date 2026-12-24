<#
.SYNOPSIS
    体检 claude-mem 观察器的网关凭据：比对 .env 与 Claude Code settings.json 里的 token，
    并用 .env 里的 token 实打一次网关。

.DESCRIPTION
    解决这一类症状：
      钩子报 "Claude Code could not authenticate the observer … Run /login"，
      但 Claude Code 自己完全正常（因为 CLI 用的是 settings.json 里的现行凭据）。
    实际原因几乎总是同一个：**网关 token 轮换了，claude-mem 的 .env 还留着旧的**，
    观察器拿旧 token 去调网关，日志里是 `API Error: 401 invalid api key`，
    `authMethod=Gateway auth token (from ~/.claude-mem/.env)`。
    走网关时 "/login" 是误导——那是给 Anthropic 订阅登录用的提示。

    本脚本只打印 token 的长度和 SHA256 前 12 位指纹，不打印明文。

.EXAMPLE
    pwsh -File claude-mem-gateway-check.ps1
    pwsh -File claude-mem-gateway-check.ps1 -ConfigDir D:\Claude -DataDir D:\ClaudeMemData
#>
[CmdletBinding()]
param(
    [string]$ConfigDir,
    [string]$DataDir,
    [switch]$NoNetwork      # 只比对指纹，不打网关
)

$ErrorActionPreference = 'Continue'

function Get-Fingerprint([string]$s) {
    if (-not $s) { return 'none' }
    $sha = [Security.Cryptography.SHA256]::Create()
    return [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($s))).Replace('-', '').Substring(0, 12)
}

function Read-EnvPair([string]$path) {
    $res = @{ BaseUrl = $null; Token = $null }
    if (-not (Test-Path -LiteralPath $path)) { return $res }
    foreach ($line in Get-Content -LiteralPath $path) {
        if ($line -match '^\s*ANTHROPIC_BASE_URL\s*=\s*(.+?)\s*$') { $res.BaseUrl = $Matches[1].Trim('"', "'") }
        if ($line -match '^\s*ANTHROPIC_AUTH_TOKEN\s*=\s*(.+?)\s*$') { $res.Token = $Matches[1].Trim('"', "'") }
    }
    return $res
}

if (-not $ConfigDir) { $ConfigDir = $env:CLAUDE_CONFIG_DIR }
if (-not $DataDir)   { $DataDir   = $env:CLAUDE_MEM_DATA_DIR }
if (-not $ConfigDir) { $ConfigDir = Join-Path $env:USERPROFILE '.claude' }
if (-not $DataDir)   { $DataDir   = Join-Path $env:USERPROFILE '.claude-mem' }

$settingsPath = Join-Path $ConfigDir 'settings.json'
$envPath      = Join-Path $DataDir '.env'

Write-Output "=== claude-mem 网关凭据体检 ==="
Write-Output ("配置目录 : " + $ConfigDir)
Write-Output ("记忆目录 : " + $DataDir)
Write-Output ''

# ── 1. Claude Code 正在用的凭据（真身在 settings.json 的 env 块）────────────────
$cli = @{ BaseUrl = $null; Token = $null }
if (Test-Path -LiteralPath $settingsPath) {
    $j = Get-Content -LiteralPath $settingsPath -Raw | ConvertFrom-Json
    if ($j.env) {
        $cli.BaseUrl = [string]$j.env.ANTHROPIC_BASE_URL
        $cli.Token   = [string]$j.env.ANTHROPIC_AUTH_TOKEN
        if (-not $cli.Token) { $cli.Token = [string]$j.env.ANTHROPIC_API_KEY }
    }
}
Write-Output '[1] Claude Code settings.json'
if ($cli.Token) {
    Write-Output ("    BASE_URL = " + $cli.BaseUrl)
    Write-Output ("    TOKEN len={0} fp={1}" -f $cli.Token.Length, (Get-Fingerprint $cli.Token))
} else {
    Write-Output '    没有 ANTHROPIC_AUTH_TOKEN —— CLI 走的是 Anthropic 订阅登录，本脚本不适用。'
}

# ── 2. claude-mem 的 .env（观察器用的）──────────────────────────────────────────
$mem = Read-EnvPair $envPath
Write-Output '[2] claude-mem .env'
if ($mem.Token) {
    Write-Output ("    BASE_URL = " + $mem.BaseUrl)
    Write-Output ("    TOKEN len={0} fp={1}" -f $mem.Token.Length, (Get-Fingerprint $mem.Token))
} else {
    Write-Output '    没有 ANTHROPIC_AUTH_TOKEN —— 观察器会退回登录态模式（authMethod=Claude）。'
}

# ── 3. 指纹比对 ────────────────────────────────────────────────────────────────
$verdict = 'unknown'
Write-Output '[3] 比对'
if ($cli.Token -and $mem.Token) {
    if ((Get-Fingerprint $cli.Token) -eq (Get-Fingerprint $mem.Token)) {
        $verdict = 'same'
        Write-Output '    两边一致 ✓'
    } else {
        $verdict = 'stale'
        Write-Output '    不一致 ✗ —— .env 里是旧 token，观察器会拿到 401 invalid api key'
    }
} elseif ($cli.Token -and -not $mem.Token) {
    $verdict = 'missing'
    Write-Output '    .env 缺凭据 ✗ —— 观察器不会走网关'
}

# ── 4. 实打网关 ────────────────────────────────────────────────────────────────
if (-not $NoNetwork -and $mem.Token -and $mem.BaseUrl) {
    Write-Output '[4] 实打网关（用 .env 里的 token）'
    $body = @{ model = 'claude-sonnet-4-5'; max_tokens = 8; messages = @(@{ role = 'user'; content = 'hi' }) } | ConvertTo-Json -Depth 5
    foreach ($style in 'x-api-key', 'bearer') {
        $h = @{ 'content-type' = 'application/json'; 'anthropic-version' = '2023-06-01' }
        if ($style -eq 'x-api-key') { $h['x-api-key'] = $mem.Token } else { $h['Authorization'] = 'Bearer ' + $mem.Token }
        try {
            $r = Invoke-WebRequest -Uri ($mem.BaseUrl.TrimEnd('/') + '/v1/messages') -Method Post -Headers $h -Body $body -TimeoutSec 45 -UseBasicParsing
            Write-Output ("    [{0}] HTTP {1} ✓" -f $style, [int]$r.StatusCode)
        } catch {
            $code = if ($_.Exception.Response) { [int]$_.Exception.Response.StatusCode } else { 'n/a' }
            Write-Output ("    [{0}] HTTP {1} ✗" -f $style, $code)
        }
    }
}

# ── 5. 结论 ────────────────────────────────────────────────────────────────────
Write-Output ''
Write-Output '=== 结论 ==='
switch ($verdict) {
    'same'   { Write-Output '凭据一致。观察器若仍报错，去日志里看真实错误（grep 401 / authMethod）。' }
    'stale'  { Write-Output '修法：把 CLI 的现行凭据抄回 .env，然后重启 worker。'; Write-Output '  python claude-mem-env-restore.py --config-dir <配置目录> --data-dir <记忆目录>'; Write-Output '  npx claude-mem restart' }
    'missing'{ Write-Output '修法：同上，跑一次 env-restore 把凭据写回 .env，再 npx claude-mem restart。' }
    default  { Write-Output '本机看起来是订阅登录模式，或凭据不在预期位置——请直接看 claude-mem 日志里的 authMethod= 那一行。' }
}
