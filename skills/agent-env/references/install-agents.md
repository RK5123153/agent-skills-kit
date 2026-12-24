# 安装多 Agent 到自定义目标盘

从零把整套 Agent 环境装到目标盘的操作手册。**顺序不能反**：第 1 阶段（目录 / 环境变量 / junction）
必须全部在第 2 阶段之前完成，否则会产生需要搬运的残留数据。

---

## 一、阶段一：先摆好骨架

### 1.1 选盘、定目录

先量三件事：

```powershell
Get-PSDrive -PSProvider FileSystem | Select-Object Name,@{n='FreeGB';e={[math]::Round($_.Free/1GB,1)}}
```

- 选一块非系统盘，记作 `$TARGET`。
- 看系统盘上现有 Agent 目录各占多少（`Get-ChildItem ~ -Directory -Force` + 逐个量）。
- 确认目标盘空间够：CLI 加依赖缓存几十 GB 起，桌面应用另算。

定出标准目录（见 `references/layout-principles.md` 第四节），建好空目录。

### 1.2 设环境变量

决定"文件写到哪"的变量必须是**用户级环境变量**（进程启动时生效）。
写在项目级设置里会被 CLI 丢弃并告警。

```powershell
function Set-UserEnv($name, $value) {
  [Environment]::SetEnvironmentVariable($name, $value, 'User')
  Set-Item -Path "env:$name" -Value $value      # 当前会话也生效
}
```

变量清单见 `assets/env-vars.md`。设完**重开终端、重启 IDE、重启 Claude Code**。

### 1.3 建 junction

**先建链接再安装**。建之前确认要占用的程序已退出（见下）。

```powershell
$links = @{
  "$env:USERPROFILE\.claude"     = "$env:Data\Claude"
  "$env:USERPROFILE\.claude-mem" = "$env:Data\claude-mem"
  "$env:USERPROFILE\.config"     = "$env:Data\config"
  # …按 assets/junction-checklist.md 补齐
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
  cmd /c mklink /J "$src" "$dst"
  "linked: $src -> $dst"
}
```

用 `cmd /c mklink /J` 而不是 `New-Item -ItemType Junction`：后者要求目标必须已存在，
而且跟 `Remove-Item` 配合时容易出问题（删 junction 会去动目标目录的内容）。

### 1.4 关掉占用目录的程序【人工】

junction 会**改名**原目录，被占用的目录改名会报「拒绝访问」。

| 程序 | 怎么关 |
| --- | --- |
| VS Code / Cursor | 关掉全部窗口，确认托盘没图标 |
| IntelliJ 全家 | File → Exit，确认托盘没残留 |
| 桌面端 Agent 客户端 | 完全退出，不是最小化 |
| 终端里正在跑的 Agent | 退出该会话 |
| provider 切换器 | 退出应用（它会重写配置文件） |

这一步要人来操作，脚本应停下来提醒。

### 阶段一验收

```powershell
$env:CLAUDE_CONFIG_DIR                 # 应等于目标路径
Get-Item "$env:USERPROFILE\.claude","$env:USERPROFILE\.claude-mem" -Force |
  Select-Object Name,LinkType,Target    # 应为 Junction
cd $env:USERPROFILE\.claude && (Get-ChildItem).Count   # 能列到内容 = 链接通
```

---

## 二、阶段二：装工具链

### 2.1 包管理器

有更上层的包管理器就用它。一个工具管 node/python/go/rust/uv，还能按项目目录自动切版本，
比只管一种语言的版本管理器强。

```powershell
# mise 本体（安装路径也要在目标盘上）
$env:MISE_INSTALL_PATH = "$TARGET\mise\bin"
irm https://mise.run | iex
Set-UserEnv 'MISE_INSTALL_PATH' "$TARGET\mise\bin"

mise use -g node@22
mise use -g uv@latest
```

bun 没有更上层的包管理器，用官方脚本（能把安装目录一起指到目标盘）：

```powershell
$env:BUN_INSTALL = "$TARGET\bun"
powershell -c "irm bun.sh/install.ps1 | iex"
Set-UserEnv 'BUN_INSTALL' "$TARGET\bun"
```

git、ripgrep 这类系统工具用 winget 或 scoop。

### 2.2 npm 全局目录（CLI 的落点）

所有 npm 装的 CLI 都落在这里。**它由两处共同决定，两处都得对**：

```text
%APPDATA%\npm\npmrc          ← 系统级
%USERPROFILE%\.npmrc         ← 用户级，优先级更高
```

```powershell
npm config set prefix "$env:NpmGlobal"
npm config set cache  "$env:Cache\npm-cache"
Set-UserEnv 'NPM_CONFIG_PREFIX' $env:NpmGlobal
```

prefix 写在 `.npmrc` 里而不是只靠环境变量，所以**谁执行 `npm i -g` 都落到目标盘**——
你、切换器、脚本都一样。这是"第三方工具也能装对"的关键。

> `NPM_CONFIG_PREFIX` 和 `.npmrc` 的 `prefix` 是一回事，写同一个值最稳。

### 阶段二验收

```powershell
node -v; npm -v; bun -v; uv --version; git --version
npm root -g                            # 应等于 $env:NpmGlobal\node_modules
```

---

## 三、装 Agent CLI

```powershell
npm i -g @anthropic-ai/claude-code     # Claude Code CLI
npm i -g @openai/codex                 # Codex CLI
npm i -g @google/gemini-cli            # Gemini CLI
npm i -g opencode-ai                   # OpenCode
```

**数据目录是另一回事**，由环境变量决定，CLI 启动时读。所以一个 CLI 装完长这样：

```text
程序本体  $TARGET\...\npm\node_modules\<包>\bin\<cli>.exe
数据      $TARGET\...\data\<agent>\     （环境变量或配置目录指向这里）
```

### 不是 npm 包的那些

有的 Agent 自带原生安装器，**原生就支持指定安装目录，不用 junction**——
安装之前把对应的安装目录变量设好即可。这类安装器通常还会把自己加进 PATH。

### 装完确认谁生效

PATH 上可能同时有多个来源（npm 那份、桌面应用自带的那份）。
装了多个来源时，**PATH 顺序决定谁生效**，升级也要认准同一个。

---

## 四、桌面应用与 IDE

桌面应用没有 npm prefix 那回事——**装到哪儿由安装器说了算**，切换器改不了。
所以只有两条路：装的时候自己选路径，或者装完再搬。

桌面应用一般有三块，**三块都得处理**，漏一块就还在系统盘长：

```text
程序本体   %LOCALAPPDATA%\Programs\<app>\      → apps\<app>
CLI        %LOCALAPPDATA%\<app>\bin\            → apps\<app>\bin（PATH 指过来）
用户数据   %APPDATA%\<app>\                     → data\<app>
```

装完才发现落在系统盘，两条路：

- **一条是 junction**，把那个目录换成指向目标盘的链接（和阶段一一样）；
- **另一条是卸载重装**，装的时候选路径。重装会丢这个应用的配置（登录状态、扩展、设置），
  所以只对"配置不多、但占用大"的应用用。

判断标准：**这个应用会持续长大**（编辑器的扩展、索引、缓存）就值得处理；
只是几十兆的程序本体就别折腾了。

### IDE 的扩展目录

扩展目录是最容易长到几十 G 的地方，单独指出来：

```powershell
code --extensions-dir "$env:Apps\vscode-extensions"
cursor --extensions-dir "$env:Apps\cursor-extensions" --user-data-dir "$env:Data\cursor-userdata"
```

JetBrains 官方支持搬配置和索引（`idea.properties` 里的 `idea.config.path` / `idea.system.path` 等），
比 junction 可靠，但**必须先完全退出所有实例**再改。

### IDE 插件接入

VS Code / Cursor 装 Claude Code 扩展，它继承配置目录环境变量，数据自动落到目标盘。
要显式指定就加扩展设置里的 `environmentVariables`，**必须绝对路径**，扩展不展开 `~`。

环境变量和 junction 两条腿都要有：环境变量只对新启动的进程生效，
有的插件会用写死路径，或者在环境变量生效前就把 CLI 拉起来了。junction 是最后的兜底。

---

## 五、装完的验收清单

```powershell
# ① 工具链
node -v; npm -v; bun -v; uv --version

# ② Agent CLI 都在目标盘
where claude; where codex; where opencode
npm root -g                                    # → $env:NpmGlobal\node_modules
claude --version

# ③ 链接生效
Get-Item "$env:USERPROFILE\.claude","$env:USERPROFILE\.claude-mem" -Force |
  Select-Object Name,LinkType,Target

# ④ 环境变量
$env:CLAUDE_CONFIG_DIR; $env:CLAUDE_MEM_DATA_DIR

# ⑤ 链接可写：在源路径写一个文件，看目标目录有没有出现
'test' | Out-File "$env:USERPROFILE\.claude\_t.txt"; Start-Sleep 1
Test-Path "$env:Data\Claude\_t.txt"      # True 才算通；测完两边都删

# ⑥ 历史可见：两侧计数应一致
(Get-ChildItem "$env:USERPROFILE\.claude\projects" -Recurse -Filter *.jsonl).Count
(Get-ChildItem "$env:Data\Claude\projects"  -Recurse -Filter *.jsonl).Count
```

第 ⑥ 条计数有差异通常是因为 `skills/` 里有指向别处的软链，跟随链接的计数会偏大——
不是数据丢了，用不带 `-L` 的计数就行。

记忆库那一半的验收见 `references/claude-mem.md`。
