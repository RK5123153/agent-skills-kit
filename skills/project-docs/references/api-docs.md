# API 文档配置

给一个项目配 API 文档：**用什么工具、规范从哪来、参考页放哪、改了接口怎么同步。**

---

## 一、先按技术栈选工具

| 技术栈 | 工具 | 规范来源 | 规范地址 | 参考页地址 |
| --- | --- | --- | --- | --- |
| **Spring Boot** | `springdoc-openapi`（注解） | 代码注解 | `/v3/api-docs` | `/swagger-ui.html` |
| Spring Boot（不想写注解） | 手写 `openapi.yaml` | 契约 | 静态文件 | Redoc / Scalar |
| **Node + Express/Fastify** | `swagger-ui-express` / `@asteasolutions/zod-to-openapi` | 契约或 zod schema | 静态 / `/openapi.json` | `/api-docs` |
| **Node 零框架**（手写 `node:http`） | **确定性脚本扫路由表 + 说明写在代码注释里** | 代码 | 静态文件 | 静态页 |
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

---

## 二、零框架后端怎么配（本 Skill 最常遇到的）

手写 `node:http` 路由的项目没有注解可扫，也就没有现成生成器。

**不要因此就用 AI 扫一遍全项目生成**——扫出来的东西既不完整也不准，
而且**必然腐烂**（没人会为了改文档去重扫代码）。
正确做法是：**把接口说明写进代码，让确定性脚本抽出来。**

### 2.1 说明写在路由上方

给每个路由加一组机器可读的注释：

```js
// @api 编辑一条收藏 | 字段按传入的更新，未传的保持原样。
// @param id: 收藏 id
// @body name: 站名
// @body url: 网址
router.add('PATCH', '/api/bookmarks/:id', (req, res) => { ... });
```

脚本用正则把路由表与这些注释一起抽出来，产出规范与参考页。

**为什么这样，而不是另存一份描述文件**（`overrides.yaml` / `overrides.json`）：
另存一份就多了一个**要跟着代码一起改**的地方，两份东西必然漂移。
说明写在路由上方 = 说明和实现**永远待在一起**，改一处就够了。

而且它仍然是「工具自动生成」的：文档的**内容来源是代码**，生成过程是确定性脚本，
没有一步是「人扫一遍代码生成出来的」。

### 2.2 生成物

```text
docs/api/
└─ generated/
   ├─ openapi.json       ← 产物：OpenAPI 3.1 规范
   └─ index.html         ← 产物：人可读的参考页
```

> 规范用 **JSON** 而不是 YAML：零依赖的项目里没有 YAML 解析器，
> 用 JSON 就不必为了写文档引入一个依赖。（已经有 YAML 依赖的项目用 YAML 也行。）

### 2.3 没写说明的端点

脚本给出警告，CI 可以选择让它变成错误。这比「AI 猜一猜」诚实：
它明确指出「这个接口还没有说明」。

---

## 三、渲染器（与生成方式无关）

规范有了，用什么展示：

| 渲染器 | 特点 | 引入方式 |
| --- | --- | --- |
| **Scalar** | 现代、默认深色、内置搜索与「试一下」 | 单个 HTML，引 CDN 或自托管 |
| **Redoc** | 三栏布局，适合大规范 | 单个 HTML，引 CDN 或自托管 |
| Swagger UI | 老牌、兼容性好 | npm 包或 CDN |
| Stoplight Elements | 交互最强 | npm 包 |

> **优先用这些现成的渲染器，不要自己写表格页。**
> 渲染器是别人优化过很多轮的东西（搜索、深浅色、试请求、移动端布局、
> 无障碍），自己搓一份只会又慢又难用 —— 而且它会随着规范变大越来越难维护。

### 3.1 自托管：把官方包从 node_modules 里发出去

引 CDN = 打开文档时要能上网。国内网络常常**连不上 jsdelivr**
（实测是 `ERR_CONNECTION_RESET`），文档页就白屏了。

更稳的做法：**npm 装官方包，由自己的服务端把它的浏览器端 bundle 发出去**。

```bash
npm i -D @scalar/api-reference
```

```js
// 服务端：把 node_modules 里的浏览器端 bundle 直接读出来发出去
const SCALAR_BUNDLE = join(ROOT, 'node_modules', '@scalar', 'api-reference',
                            'dist', 'browser', 'standalone.js');

router.add('GET', '/api/docs/scalar.js', (req, res) => {
  res.writeHead(200, {
    'Content-Type': 'text/javascript; charset=utf-8',
    'Cache-Control': 'public, max-age=604800', // 4MB 的大文件，让浏览器缓存住
  });
  res.end(readFileSync(SCALAR_BUNDLE));
});
```

生成的页面外壳只有十几行：

```html
<script id="api-reference" data-url="/api/openapi.json"></script>
<script src="/api/docs/scalar.js"
        onerror="this.onerror=null;this.src='https://cdn.jsdelivr.net/npm/@scalar/api-reference'"></script>
```

本地文件不在时退回 CDN，两头都不吃亏。

**代价**：多一个 devDependency（运行时不需要 node_modules 的话，得自己把 bundle 拷到别处）。
**收益**：不依赖任何 CDN、离线可用、用的是官方渲染器。

### 3.2 完全不想引前端库时

自己渲染一份静态 HTML：脚本已经知道每个端点的方法、路径、参数与说明，
直接生成一个零依赖的表格页即可（无 JS、离线可用、加载快）。
代价是没有「试一下」的交互，而且这份页面要自己维护。

**能用 3.1 就用 3.1** —— 3.2 是实在没法引包时的退路。

---

## 四、规范文件放哪

| 放法 | 适用 | 注意 |
| --- | --- | --- |
| `docs/api/openapi.yaml` | 规范是**源**（契约先行） | 手写维护，CI 校验与实现一致 |
| `docs/api/generated/openapi.json` | 规范是**产物**（从代码生成） | 头部标 `generated-by` + `source-hash` |
| 代码仓外的服务（如 `springdoc` 的 `/v3/api-docs`） | 规范由运行中的服务提供 | 文档里给出**访问地址**即可 |

---

## 五、改了接口怎么同步

| 情况 | 做什么 |
| --- | --- |
| 从代码生成 | 跑生成脚本；CI 里用 `--check` 模式卡住「源改了但没重新生成」 |
| 契约先行 | 改契约 + 改实现；CI 校验两者一致 |
| 框架自带 | 不用管，规范永远跟着代码走 |

无论哪种，生成物的标记格式与校验规则见 [artifacts.md](artifacts.md)。
