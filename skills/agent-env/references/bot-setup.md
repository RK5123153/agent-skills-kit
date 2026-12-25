# 在目标盘创建机器人

新建机器人的那一刻，它的家目录就落在目标盘上——不做"先建在系统盘再搬走"这种事。

---

## 先看结论

| 结论 | 说明 |
| --- | --- |
| 家目录的根固定在 `%USERPROFILE%\.orca` | 命令行参数和环境变量里都没有改它的入口。唯一的办法是**创建任何机器人之前**先把它做成指向目标盘的 junction |
| 一个机器人一个工作区 | 工作区是就地运行的，没有 per-bot 隔离；共用会让相对路径写入互相覆盖，记忆也会落进同一个命名空间 |
| 三件事只能走界面 | 创建机器人、绑定项目、删除机器人——命令行里没有对应命令 |
| 三件事只能走命令行 | 建 junction、确认 junction 的真实落点、盘点磁盘 |

文中 `<目标盘>`、`<机器人目录名>` 是占位符，示例统一用 `F:\OrcaHome`。

---

## 一、三处数据

| 数据 | 在哪 | 归谁 | 怎么落到目标盘 |
| --- | --- | --- | --- |
| **家目录** | `%USERPROFILE%\.orca\bots\<机器人目录名>\`（`SOUL.md`、`MEMORY.md`、`skills/`、`memory/`、`bot.json`） | 机器人自己 | junction（本章第二节） |
| **工作区** | 创建机器人时指定 | 机器人的产出 | 创建时选目标盘上的目录；**创建后路径不可改** |
| **运行时数据** | `%APPDATA%\orca`（插件、日志、会话）、`~\.claude`、`~\.codex` | Orca 与各代理，所有机器人共用 | 各自搬（本章第六节） |

家目录的目录名由机器人名派生：英文名转小写，中文部分不参与（`GameDevRobot` → `gamedevrobot`）。

---

## 二、创建之前：把家目录根指向目标盘

### 2.1 判断当前形态

```powershell
Get-Item "$env:USERPROFILE\.orca" -ErrorAction SilentlyContinue |
  Select-Object FullName, LinkType, Target
```

| 结果 | 含义 | 怎么做 |
| --- | --- | --- |
| 找不到路径 | 还没建过家目录根 | 直接建目标目录 + 建 junction |
| `LinkType = Junction` | 已经指向某块盘 | 指向对了就跳过；想换盘就 `cmd /c rmdir` 拆掉重联 |
| `LinkType` 为空 | Orca 自己建出来的真实目录 | 里面通常还没有机器人数据：改名让开，再建 junction |

### 2.2 建 junction

```cmd
mkdir F:\OrcaHome\.orca
mklink /J "%USERPROFILE%\.orca" "F:\OrcaHome\.orca"
```

PowerShell 的等价写法（要求目标目录已存在）：

```powershell
New-Item -ItemType Directory -Path 'F:\OrcaHome\.orca' -Force | Out-Null
New-Item -ItemType Junction -Path "$env:USERPROFILE\.orca" -Target 'F:\OrcaHome\.orca' | Out-Null
```

真实目录要先改名让开：`Rename-Item -LiteralPath "$env:USERPROFILE\.orca" -NewName '.orca.before'`。

**拆 junction 只能用 `cmd /c rmdir "<联接路径>"`**。Windows PowerShell 5.1 的 `Remove-Item` 拆不了目录联接，带 `-Recurse` 还可能把目标目录里的内容一起删掉。

### 2.3 确认生效

```powershell
Get-Item "$env:USERPROFILE\.orca" | Select-Object FullName, LinkType, Target
```

`LinkType` 是 `Junction`、`Target` 指向目标盘就对了。再建一个机器人试一次，看家目录是不是直接出现在目标盘上——这比看属性更实在。

### 2.4 已经建过机器人的机器

只有"`.orca` 里已经有机器人数据"的机器才需要搬运：

1. **运行状态下先搬大头**（Orca 不用退出）：
   `robocopy "$env:USERPROFILE\.orca" 'F:\OrcaHome\.orca' /E /COPY:DAT /DCOPY:DAT /R:1 /W:1 /XJ /MT:8`
   退出码 0–3 表示完成且无错误；4–7 有差异或个别失败，逐行看；8 以上是失败。
2. **完全退出 Orca 后补一次增量**：同一条命令再跑一遍，把上一步之后新增或修改的文件补齐。少了这一步，目标盘里的会话数据库会缺最后一小段写入。
3. **改名并建 junction**：Orca 运行中改名会报"拒绝访问"（会话和日志文件被占着）。
4. **验收**：启动 Orca，确认机器人能正常对话、`MEMORY.md` 读得到；确认无误再删 `.orca.backup`。

回滚：`cmd /c rmdir "%USERPROFILE%\.orca"` 后把备份目录改回原名。

---

## 三、界面与命令的分工

| 事项 | 界面 | 命令 |
| --- | --- | --- |
| 创建机器人 | 聊天里的创建卡片，点「Create bot」（可先 Edit） | `orca bot create --offer …`（只出卡片，不建） |
| 绑定项目 | 设置 → 机器人 → 项目 | **无**（`orca bot set` 只能改默认 agent / 模型 / 思考强度） |
| 删除机器人 | 设置 → 机器人 → 删除 | **无**（没有 `orca bot rm`） |
| 删除项目 | 项目列表里删 | **无**（`orca worktree rm` 拒绝删项目根工作区） |
| 登记目录为项目 | 侧边栏新建入口 | `orca repo add --path <目录> --kind folder` |
| 工作区改名 / 备注 / 状态 | 侧边栏与看板 | `orca worktree set --display-name / --comment / --workspace-status` |
| 移除工作区条目 | 右键 → 移除 | `orca worktree rm --worktree 'folder:<标识>'` |
| 建 junction、查真实落点、盘点磁盘 | — | `mklink /J`、`Get-Item … LinkType,Target`、`Get-PSDrive` |

---

## 四、创建机器人

```bash
orca bot create --offer --name 'GameDevRobot' \
  --purpose '一句话职责：写清范围与禁止事项，会成为 SOUL.md 的第一行' \
  --agent claude --model 'sonnet' \
  --watches '看什么' --does '做什么' --reports '汇报什么' \
  --worktree 'id:<仓库标识>::<工作区路径>'
```

- `--offer` 只在主人聊天里出一张卡片，**点「Create bot」之后才真正创建**。
- `--agent` 填错会列出全部可选值；`--model` 的合法取值以 `orca agent models --agent claude` 为准。
- `--worktree` 的四种写法：`path:<目录>`（没登记过的目录）、`id:<仓库标识>::<路径>`、`name:<工作区名>`、`folder:<标识>`。
  **已登记过的目录优先用 `id:` 绑定**，不会多出一份重复记录；用 `orca worktree ps` 查标识。
- **同名机器人不能重复创建**（报 `Your owner already has a bot named X`）——重建必须先在界面里删掉旧的。
- 工作区路径创建后**不可更改**（`orca worktree set` 对文件夹工作区只认显示名、备注、状态、已读）。选错了只能删掉机器人重建。
- 卡片上出现 `shell: "C:\Users\..."` 是它当时正在执行的命令行，与数据存在哪里无关。

---

## 五、一个机器人一个工作区

**为什么**：folder 型项目是就地运行的，Orca 不给每个机器人隔离的工作区。两个机器人共用一个目录时——

- 相对路径写入会互相覆盖（`setup\notes.md` 这种名字，谁后写谁赢）；
- claude-mem 的 project 键取的是**工作目录名**，共用目录等于记忆落进同一个命名空间，检索会串味；
- 将来这个目录若变成 git 仓库，多个机器人在同一仓库里提交会互相干扰。

**怎么做**：

1. 每个机器人一个专属目录（如 `<目标盘>\OrcaHome\{installs,game-dev,annotation}`），用 `orca repo add --path <目录> --kind folder` 登记。
2. 创建机器人时用 `--worktree` 绑它；已经建好的机器人只能在界面里改绑定。
3. 机器人写文件一律用绝对路径或以自己工作区为根的相对路径，**不往父目录写**；共享区（脚本、说明）只读为主。
4. 机器人的家永远在 `.orca\bots\<名字>\`，不受工作区绑定影响。

---

## 六、其余数据

### 6.1 Orca 运行时数据（`%APPDATA%\orca`）

插件本体、插件数据、日志、会话、各代理的运行时家目录都在这里。搬法和家目录一样（robocopy → 改名 → junction），但有三条额外提醒：

- 这是 Electron 应用的用户数据目录，Orca 升级或"重置用户数据"可能整个重建它，联接会随之失效——重建后重新联一次。
- 里面是 Chromium 缓存，搬到目标盘后第一次启动会慢一点。
- **Orca 的终端宿主 daemon 独立于窗口存活**：它加载的 `Orca.exe` 若在旧盘上，那个文件就一直被占用、删不掉——要让旧盘副本能删，得在任务管理器结束那个 daemon 进程。
- `MoveFileEx(MOVEFILE_DELAY_UNTIL_REBOOT)`（"重启时删除"）在有些机器上一律失败，这时改走注册表
  `HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\PendingFileRenameOperations`（登记完记得撤掉条目）。

### 6.2 代理运行时

| 运行时 | 环境变量 | 作用 |
| --- | --- | --- |
| Claude Code | `CLAUDE_CONFIG_DIR` | 配置、会话、插件缓存的根目录 |
| Codex | `CODEX_HOME` | Codex 的运行时家目录 |

有官方环境变量就直接改落点，比做 junction 干净。`.claude` 里的 traces 追踪日志会一直长，单独规划空间。

### 6.3 生图资产库

每个机器人一个库、互不干扰——方案见 `asset-library.md`。

---

## 七、验收

| 数据 | 目标盘上应该看到 | 怎么查 |
| --- | --- | --- |
| 机器人家目录 | `.orca\bots\` 下每个机器人目录 | `Get-ChildItem "$env:USERPROFILE\.orca\bots" -Directory` |
| 机器人记忆 | 每个机器人目录里的 `MEMORY.md`、`SOUL.md` | `Get-ChildItem "$env:USERPROFILE\.orca\bots\<机器人目录名>"` |
| 工作区 | 机器人干活的目录 | `orca worktree ps` |
| Orca 运行时数据 | 目标盘上 `orca-runtime\` 下的 `plugins`、`plugins-data` | `Get-ChildItem '<目标盘>\orca-runtime'` |
| 代理运行时 | 目标盘上的 `.claude` 目录 | `Get-Item '<目标盘>\.claude' \| Select-Object LinkType,Target` |

**静态检查不够，让机器人写一次再看文件时间**：在对话里让它记一条新记忆，然后

```powershell
Get-Item "$env:USERPROFILE\.orca\bots\<机器人目录名>\MEMORY.md" |
  Select-Object FullName, LastWriteTime, Length
```

修改时间跟着更新，就证明写入走的是目标盘。

---

## 八、重建流程（删旧建新）

### 8.1 开工前查清四件事

1. **家目录有哪些文件**：`Get-ChildItem "$env:USERPROFILE\.orca\bots" -Directory`
2. **工作区标识**：`orca worktree ps`
3. **它是不是还在干活**：看 `MEMORY.md` 的最后修改时间
4. **要带走的文件**：`MEMORY.md`、`memory/`（决策记录与归档）、`skills/`（自己的技能）、`SOUL.md`（身份与职责）

### 8.2 三处最容易丢东西的地方

- **还在干的机器人会被打断**——删除前先让它收工并交接。
- **记忆不会自动跟过去**——`MEMORY.md` 里往往是全部决策记录。
- **聊天记录会一起没**——删除机器人连带清掉聊天，需要留的结论先抄进 `MEMORY.md`。

### 8.3 步骤

1. **备份要带走的文件**（只挑有价值的）：`MEMORY.md`、`memory/`、`SOUL.md`、`skills/`。`.agents/`、`.claude/`、`tmp/` 是运行时产物，重新生成就行。
2. **在界面里删机器人**（设置 → 机器人 → 删除）。
3. **移除旧工作区条目**（可选，条目从 Orca 移除、磁盘文件不动）：`orca worktree rm --worktree 'folder:<工作区标识>'`。
4. **清掉旧家目录**：确认备份到位后 `Remove-Item "$env:USERPROFILE\.orca\bots\<机器人目录名>" -Recurse -Force`。
5. **重新创建**：`orca bot create --offer --name … --purpose … --worktree 'id:<仓库标识>::<工作区路径>'`，点卡片确认。
6. **确认新家目录落在目标盘**：`Get-ChildItem "$env:USERPROFILE\.orca\bots" -Directory`。
7. **把记忆放回去**：拷回 `MEMORY.md` 与 `memory/`。
8. **修正 `SOUL.md` 里过时的路径**（首行由 `--purpose` 写入，创建时已经写对）。
9. **重新关联服务**：GitHub、Linear 关联不随重建保留，到设置里重连。

### 8.4 验收

- `orca bot list` 能看到新机器人，职责里写的是新工作区位置
- `orca worktree ps` 里它挂着原来的工作区
- 新家目录的 `MEMORY.md` 和备份一致，读一遍确认决策记录还在
- 在新对话里让它记一条东西，`MEMORY.md` 的修改时间随之更新

---

## 九、常见问题

| 现象 | 原因 | 改法 |
| --- | --- | --- |
| 建完机器人，家目录还在系统盘 | junction 没建好 | 查 `Get-Item "$env:USERPROFILE\.orca"` 的 `LinkType` 与 `Target` |
| 改名 `.orca` 报"拒绝访问" | Orca 还在跑，占着会话和日志文件 | 完全退出（含托盘后台进程）再试 |
| 机器人删了，目录还在 | 删除只清记录 | `orca worktree rm` 清工作区条目，再手工删目录 |
| 工作区路径选错了 | 路径创建后不可改 | 删掉机器人重新建 |
| 创建卡片报"已有同名机器人" | 同名不能重复创建 | 先在界面里删掉旧的 |
| `Remove-Item` 拆 junction 失败 | 5.1 拆不了目录联接 | 用 `cmd /c rmdir "<联接路径>"` |
| 搬完 Orca 启动变慢 / 插件读不到数据 | 运行时目录联接后目标不存在，或被 Electron 重置 | 确认目标存在；重置了就重新联一次 |

---

## 十、命令速查

| 场景 | 命令 |
| --- | --- |
| 查盘符空间 | `Get-PSDrive -PSProvider FileSystem` |
| 查家目录根是不是联接 | `Get-Item "$env:USERPROFILE\.orca" \| Select-Object FullName, LinkType, Target` |
| 建 / 拆 junction | `mklink /J "<原路径>" "<目标路径>"` / `cmd /c rmdir "<联接路径>"` |
| 复制目录树 | `robocopy <源> <目标> /E /XJ /R:1 /W:1` |
| 查机器人 / 工作区 | `orca bot list` / `orca worktree ps` |
| 登记目录为项目 | `orca repo add --path <目录> --kind folder` |
| 创建机器人 | `orca bot create --offer --name <名称> --purpose <职责> --worktree 'id:<标识>::<路径>'` |
| 查可用模型 | `orca agent models --agent claude` |
| 移除工作区条目 | `orca worktree rm --worktree 'folder:<标识>'` |
