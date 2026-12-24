# junction 清单（模板）

> 把 `$Data` 换成目标数据目录。**先建链接再安装**，否则安装器写出来的数据会落在系统盘。
> junction 不合并目录：目标里已有内容时，老路径那份仍留在原处，得自己先搬。

---

## 一、建哪些链接

| 系统盘路径 | 指向 | 管的是什么 |
| --- | --- | --- |
| `~\.claude` | `$Data\Claude` | Claude Code 全部：会话、projects、memory、plugins |
| `~\.claude-mem` | `$Data\claude-mem` | claude-mem 运行时数据 |
| `~\.config` | `$Data\config` | OpenCode / Muse 等 XDG 应用 |
| `~\.codex` | `$Data\codex` | Codex 桌面版数据（CLI 走 `CODEX_HOME`，这里补桌面版） |
| `~\.gemini` | `$Data\gemini` | Gemini CLI / Antigravity 配置 |
| `~\.grok` | `$Data\grok` | Grok 数据（摘掉它可以让某些切换器只显示一处安装） |
| `~\.minimax` | `$Data\minimax` | MiniMax Code 配置 |
| `~\.copilot` | `$Data\copilot` | Copilot in VS Code 配置 |
| `~\.cc-switch` | `$Data\cc-switch` | 切换器自己的库（SQLite + WAL，一直在长） |
| `~\.cursor` | `$Data\cursor` | Cursor 数据（更新后可能重建目录，要复查） |
| `~\.vscode\extensions` | `$Apps\vscode-extensions` | VS Code 扩展本体 |
| `%APPDATA%\Code` | `$Data\vscode-user` | VS Code 用户数据 |
| `%APPDATA%\Cursor` | `$Data\cursor-user` | Cursor 用户数据 |
| `%LOCALAPPDATA%\uv` | `$Cache\uv` | uv 的 Python 环境（**默认在系统盘，会长回来**） |
| `%APPDATA%\npm` | `$Pkg\npm` | npm 全局 |

---

## 二、一次建完

```powershell
$Data = 'E:\claudeMemoryDeployPackage\data'
$Pkg  = 'E:\claudeMemoryDeployPackage'
$Apps = "$Pkg\apps"
$Cache = "$Pkg\cache"

$links = @{
  "$env:USERPROFILE\.claude"     = "$Data\Claude"
  "$env:USERPROFILE\.claude-mem" = "$Data\claude-mem"
  "$env:USERPROFILE\.config"     = "$Data\config"
  "$env:USERPROFILE\.codex"      = "$Data\codex"
  "$env:USERPROFILE\.gemini"     = "$Data\gemini"
  "$env:USERPROFILE\.minimax"    = "$Data\minimax"
  "$env:USERPROFILE\.copilot"    = "$Data\copilot"
  "$env:USERPROFILE\.cc-switch"  = "$Data\cc-switch"
  "$env:APPDATA\npm"             = "$Pkg\npm"
  "$env:LOCALAPPDATA\uv"         = "$Cache\uv"
}

foreach ($src in $links.Keys) {
  $dst = $links[$src]
  if (Test-Path $src) {
    $item = Get-Item $src -Force
    if ($item.LinkType) { "skip（已是链接）: $src"; continue }
    $bak = "$src.bak-$(Get-Date -Format yyyyMMdd-HHmmss)"
    Rename-Item $src $bak
    "backed up: $src -> $bak"
  }
  New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null
  cmd /c mklink /J "$src" "$dst"
  "linked: $src -> $dst"
}
```

**用 `cmd /c mklink /J`**，不要用 `New-Item -ItemType Junction`：后者要求目标必须已存在，
而且跟 `Remove-Item` 配合时容易出问题（删 junction 会去动目标目录的内容）。

---

## 三、建之前要关掉的程序【人工】

junction 会**改名**原目录，被占用的目录改名会报「拒绝访问」。

| 程序 | 怎么关 | 不关会怎样 |
| --- | --- | --- |
| VS Code / Cursor | 关掉全部窗口，确认托盘没图标 | 目录改名失败 |
| IntelliJ 全家 | File → Exit，确认托盘没残留 | 同上 |
| 桌面端 Agent 客户端 | 完全退出，不是最小化 | 同上 |
| 终端里正在跑的 Agent | 退出该会话 | 同上 |
| provider 切换器 | 退出应用 | 它会重写配置文件，改了也白改 |

实测 IDE 开着不一定锁住目录，但保险起见还是建议全关：脚本先尝试改名，失败再找你。

---

## 四、验收

```powershell
Get-Item "$env:USERPROFILE\.claude","$env:USERPROFILE\.claude-mem" -Force |
  Select-Object Name, LinkType, Target

# 能列到内容 = 链接通
cd $env:USERPROFILE\.claude && (Get-ChildItem).Count

# 写穿测试：在源路径写文件，看目标目录有没有出现
'test' | Out-File "$env:USERPROFILE\.claude\_t.txt"; Start-Sleep 1
Test-Path "<目标>\Claude\_t.txt"      # True 才算通；测完两边都删
```

**定期复查**：应用升级或自修复可能把链接换成普通目录。

```powershell
Get-Item "$env:USERPROFILE\.*" -Force | Where-Object { $_.LinkType -eq 'Junction' } |
  Select-Object Name, Target
```

---

## 五、回滚

```powershell
cmd /c rmdir "$env:USERPROFILE\.claude"          # 只摘链接，目标内容不动
Rename-Item "$env:USERPROFILE\.claude.bak-<日期>" ".claude"
```
