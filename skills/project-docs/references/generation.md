# 生成物配方

> **前提**：生成必须是**确定性**的 —— 同样的输入永远得到同样的输出，
> 且能被校验脚本判断「过期了」。
> 「AI 扫一遍全项目生成」不是生成，是一次性猜测：既不完整也不准，
> 而且**必然腐烂**（没人会为了改文档去重扫代码）。

---

## 一、API 文档

### 1.1 先按技术栈选工具

| 技术栈 | 工具 | 规范来源 | 规范地址 | 参考页地址 |
| --- | --- | --- | --- | --- |
| **Spring Boot** | `springdoc-openapi`（注解） | 代码注解 | `/v3/api-docs` | `/swagger-ui.html` |
| Spring Boot（不想写注解） | 手写 `openapi.yaml` | 契约 | 静态文件 | Redoc / Scalar |
| **Node + Express/Fastify** | `swagger-ui-express` / `@asteasolutions/zod-to-openapi` | 契约或 zod schema | 静态 / `/openapi.json` | `/api-docs` |
| **Node 零框架**（手写 `node:http`） | **确定性脚本扫路由表 + 手写描述覆盖层** | 代码（脚本提取） | 静态文件 | 静态页 |
| Node + NestJS | `@nestjs/swagger` | 代码装饰器 | `/api-json` | `/api/docs` |
| Node + tRPC | `@trpc/server` 的 schema 导出 | 类型定义 | 导出 JSON | Redoc |
| **Python FastAPI** | 内置 | 函数签名 + 类型注解 | `/openapi.json` | `/docs` |
| Python Flask | `flask-smorest` / `apispec` | 装饰器 | 静态 / `/openapi.json` | 静态页 |
| Python Django | `drf-spectacular` | 视图集 | `/api/schema/` | `/api/docs/` |
| **Go** | `swaggo/swag`（注解） | 代码注解 | `/swagger/doc.json` | `/swagger/index.html` |
| Go（契约优先） | `oapi-codegen` / `ogen` | `openapi.yaml` | 静态 | Redoc / Scalar |
| **Rust** | `utoipa`（注解） | 代码注解 | `/utoipa/openapi.json` | Redoc / Scalar |
| .NET (ASP.NET) | `Swashbuckle.AspNetCore` | 注解 | `/swagger/v1/swagger.json` | `/swagger` |
| Ruby on Rails | `rswag` / `rspec-openapi` | RSpec | 静态 | Redoc |
| PHP Laravel | `l5-swagger` | 注解 | `/api/docs.json` | `/api/documentation` |
| **Flutter / Dart** | `openapi-generator`（`dart` 生成器） | `openapi.yaml` | 静态 | Redoc / Scalar |

**Flutter 特别说明**：Flutter 前端通常**消费**别人写的 API，规范由服务端提供。
需要从规范生成 Dart 客户端时用
`npx @openapitools/openapi-generator-cli generate -i openapi.yaml -g dart`，
产物进 `lib/api_client/`（生成物，与手写代码分离）。

### 1.2 渲染器（与生成方式无关）

规范有了，用什么展示：

| 渲染器 | 特点 | 引入方式 |
| --- | --- | --- |
| **Scalar** | 现代、默认深色、内置搜索与「试一下」 | 单个 HTML，引 CDN 或自托管 |
| **Redoc** | 三栏布局，适合大规范 | 单个 HTML，引 CDN 或自托管 |
| Swagger UI | 老牌、兼容性好 | npm 包或 CDN |
| Stoplight Elements | 交互最强 | npm 包 |

> 引入 CDN = 打开文档时要能上网。**自托管**（把单个 HTML 放进仓库）更稳，
> 代价是仓库多一个几百 KB 的文件。局域网自部署项目建议自托管。

### 1.3 零框架后端的做法（本 Skill 最常遇到的）

手写 `node:http` 路由的项目没有注解可扫，也就没有现成生成器。
**不要因此就用 AI 扫一遍**——正确的做法是：**把接口说明写进代码，让脚本抽出来。**

#### 1.3.1 说明写在路由上方

给每个路由加一组机器可读的注释：

```js
// @api 编辑一条收藏 | 字段按传入的更新，未传的保持原样。
// @param id: 收藏 id
// @body name: 站名
// @body url: 网址
router.add('PATCH', '/api/bookmarks/:id', (req, res) => { ... });
```

脚本用正则把路由表与这些注释一起抽出来，产出规范与参考页。

**为什么这样，而不是另存一份描述文件**：另存一份（`overrides.yaml` / `overrides.json`）
就多了一个**要跟着代码一起改**的地方，两份东西必然漂移。
说明写在路由上方 = 说明和实现**永远待在一起**，改一处就够了。

而且它仍然是「工具自动生成」的：文档的**内容来源是代码**，生成过程是确定性脚本，
没有一步是「人扫一遍代码生成出来的」。

#### 1.3.2 生成物

```text
docs/api/
└─ generated/
   ├─ openapi.json       ← 产物：OpenAPI 3.1 规范
   └─ index.html         ← 产物：人可读的参考页
```

> 规范用 **JSON** 而不是 YAML：零依赖的项目里没有 YAML 解析器，
> 用 JSON 就不必为了写文档引入一个依赖。（已经有 YAML 依赖的项目用 YAML 也行。）

#### 1.3.3 没写说明的端点

脚本给出警告，CI 可以选择让它变成错误。这比「AI 猜一猜」诚实：
它明确指出「这个接口还没有说明」。

### 1.4 规范文件放哪

| 放法 | 适用 | 注意 |
| --- | --- | --- |
| `docs/api/openapi.yaml` | 规范是**源**（契约先行） | 手写维护，CI 校验与实现一致 |
| `docs/api/generated/openapi.json` | 规范是**产物**（从代码生成） | 头部标 `generated-by` + `source-hash` |
| 代码仓外的服务（如 `springdoc` 的 `/v3/api-docs`） | 规范由运行中的服务提供 | 文档里给出**访问地址**即可 |

---

## 二、其它常见生成物

| 生成物 | 工具 | 源 |
| --- | --- | --- |
| 目录树 | `tree -F -I 'node_modules\|dist'`；或自写脚本 | 磁盘 |
| 依赖清单 | `npm ls --json` / `pnpm list --json` / `pip freeze` / `go list -m all` / `cargo tree` | 包管理器 |
| 数据库表结构 | `sqlite3 db .schema` / `pg_dump -s` / `prisma migrate diff` | 库或迁移文件 |
| 配置项表 | 从 JSON Schema / zod / pydantic 模型生成 | 代码里的 schema 定义 |
| CLI 帮助 | `cobra` 自带 `doc` / `typer` | 代码 |
| 类型定义 | `tsc --declaration --emitDeclarationOnly` | 源码 |
| 错误码表 | 从枚举/常量文件生成 | 代码 |
| 变更日志 | `git log --pretty` 或 `git-cliff` / `conventional-changelog` | git 历史 |

**变更日志是特例**：它本质上是 git 历史的另一种呈现。
如果项目用 release notes 管理版本，别在 docs/ 里再维护一份——
让工具从 commit 生成。

---

## 三、生成物的标记格式

所有生成物统一头部标记（三行，解析简单、读着也清楚）：

```markdown
<!-- generated-by: scripts/gen-openapi.mjs -->
<!-- sources: server/routes.mjs, docs/api/overrides.yaml -->
<!-- source-hash: 3f2a1b9c8d2e4f60+a71d0e42b1c9f8a3 -->
<!-- 本文件由脚本生成，请勿手改。要改内容请改源文件后重新生成。 -->
```

| 标记 | 含义 |
| --- | --- |
| `generated-by` | 生成脚本路径（相对项目根） |
| `sources` | 参与生成的源文件，逗号分隔（相对项目根） |
| `source-hash` | 各源文件 sha256 的前 16 位，按 `sources` 的顺序用 `+` 连接 |

`check_docs.py` 读这些标记、重算源文件哈希、对不上就报
「生成物已过期或被人手改过」。

---

## 四、什么时候**不该**生成

| 内容 | 原因 |
| --- | --- |
| 架构决策与理由 | 生成器只能产出事实，产不出判断 |
| 踩过的坑 | 同上 |
| 边界与不变量 | 同上 |
| 操作流程 | 生成器做不出「照着做」的叙事 |
| 术语解释 | 同上 |

**生成物是骨架，手写是肉。** 只有骨架没有肉，读者还是读不懂；
只有肉没有骨架，一份份手抄的东西会集体腐烂。
