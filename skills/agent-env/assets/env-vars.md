# 环境变量清单（模板）

> 把 `$TARGET` / `$Pkg` / `$Data` 换成你自己的实际路径。
> 决定"文件写到哪"的变量必须是**用户级环境变量**——写在项目级设置里会被 CLI 丢弃并告警。

```powershell
$TARGET = 'E:'
$Pkg    = "$TARGET\claudeMemoryDeployPackage"
$Data   = "$Pkg\data"

function Set-UserEnv($name, $value) {
  [Environment]::SetEnvironmentVariable($name, $value, 'User')   # 永久
  Set-Item -Path "env:$name" -Value $value                       # 当前会话也生效
}
```

---

## 一、Agent 的家

| 变量 | 值 | 管什么 |
| --- | --- | --- |
| `CLAUDE_CONFIG_DIR` | `$Data\Claude` | Claude Code 全部：会话、projects、memory、plugins |
| `CLAUDE_MEM_DATA_DIR` | `$Data\claude-mem` | claude-mem 的数据库、向量库、日志 |
| `CODEX_HOME` | `$Data\codex` | Codex CLI 数据 |
| `GEMINI_CLI_HOME` | `$Data\gemini` | Gemini CLI / Antigravity 配置（有的版本不认这个变量，靠 junction 兜住） |
| `GROK_HOME` | `$Data\grok` | Grok 数据 |
| `XDG_CONFIG_HOME` | `$Data\config` | OpenCode / Muse 等 XDG 应用 |
| `NPM_CONFIG_PREFIX` | `$Pkg\npm` | npm 全局——所有 CLI 的程序本体落这里 |

## 二、工具链自己的目录

| 变量 | 值 | 管什么 |
| --- | --- | --- |
| `MISE_INSTALL_PATH` | `$TARGET\mise\bin` | 包管理器本体 |
| `MISE_DATA_DIR` / `MISE_CACHE_DIR` / `MISE_CONFIG_DIR` / `MISE_STATE_DIR` | `$TARGET\mise\{data,cache,config,state}` | 它管理的语言环境 |
| `BUN_INSTALL` | `$TARGET\bun` | bun |
| `UV_INSTALL_DIR` | `$TARGET\uv` | uv 本体 |
| `UV_CACHE_DIR` / `UV_TOOL_DIR` | `$Pkg\cache\uv*` | uv 的 Python 环境与缓存（**默认在系统盘，会慢慢长回来**） |

## 三、缓存

| 变量 | 值 | 管什么 |
| --- | --- | --- |
| `HF_HOME` | `$Pkg\cache\huggingface` | 模型缓存 |
| `PLAYWRIGHT_BROWSERS_PATH` | `$Pkg\cache\ms-playwright` | 浏览器二进制 |
| `PUPPETEER_CACHE_DIR` | `$Pkg\cache\puppeteer` | 无头浏览器 |

## 四、可选

| 变量 | 值 | 管什么 |
| --- | --- | --- |
| `IMAGE_ASSETS_ROOT` | `$Data\assets` | 生图插件的资产库根目录；设了插件面板会显示"已锁"，**需要重启才生效** |
| `MUSE_INSTALL_DIR` | `$Pkg\apps\muse` | Muse Code 的安装目录（这类自带安装器的 Agent 用） |

---

## 五、设置之后

```powershell
# 作用域是进程启动时：改完要重开终端、重启 IDE、重启 Claude Code
# 长驻进程（worker、daemon）不会自动跟进，要单独重启

# 验收
$env:CLAUDE_CONFIG_DIR
$env:CLAUDE_MEM_DATA_DIR
npm root -g                            # 应等于 $Pkg\npm\node_modules
```

**PATH 也要加**：npm 全局目录、各类启动器所在目录要进**用户级** PATH。
别设成机器级——会影响别的用户账户。
