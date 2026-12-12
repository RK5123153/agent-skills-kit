# 技术栈附加条款

按项目形态叠加：语言、框架、前后端三类各取一条；前后端分离项目同时用到两个框架时，框架类可取两条。

条款描述的是项目既有约定，不是本次需求；与本次任务无关的条款不粘贴。条款之间出现矛盾时，以对齐产物的「范围」与「约束」两节为准。

## 编程语言

### Python

- 依赖管理沿用项目现有方式（uv、poetry 或 pip），新增依赖需先说明理由并等待确认。
- 保持类型注解完整，覆盖参数与返回值，不用 `# type: ignore` 掩盖问题。
- 异常捕获具体类型，不写裸 `except`，不吞异常；对外抛出的异常保持稳定语义。
- 确认函数是同步还是异步，不在事件循环中调用阻塞式 I/O。
- 测试使用 pytest 并复用现有 fixture；改动前先运行现有测试确认基线。
- 遵守项目已有的 ruff、black、mypy 配置。
- 不在模块导入阶段执行网络或文件 I/O。

### TypeScript 与 JavaScript

- 不使用 `any`，不加 `@ts-ignore` 与 `eslint-disable`；确需类型断言时说明理由。
- 明确模块体系（ESM 或 CJS），不混用；不随意修改 tsconfig。
- 新增依赖锁定版本并说明用途，优先复用项目已有工具库。
- 注意类型擦除：编译期类型在运行时不存在，不用 `instanceof` 判断接口类型。
- 处理空值、空数组与未 await 的 Promise；未 await 的 Promise 抛出的错误不会被当前调用栈捕获。
- 遵守项目已有的 eslint 与 prettier 配置。

### Java

- 确认目标 JDK 版本，不使用高于该版本的语言特性。
- 保持分层依赖方向，Controller 不直接调用 Repository。
- 业务异常与系统异常分开处理，不写 `catch (Exception e)` 吞掉错误。
- 明确事务边界；注意 `@Transactional` 在同类内部自调用时失效。
- 并发安全：优先使用不可变对象与线程安全集合，资源用 try-with-resources 管理。
- 不擅自升级 Maven 或 Gradle 依赖版本。

### Go

- 错误必须处理，不吞掉；包装错误使用 `fmt.Errorf` 搭配 `%w`。
- `context.Context` 贯穿调用链，超时与取消需实际生效。
- 注意 goroutine 泄漏、channel 的关闭方与并发竞态，验证时运行 `go test -race`。
- 接口定义在使用方，保持小而精；不为尚未出现的需求做抽象。
- 避免循环依赖；改动后运行 gofmt、go vet 与 go test。

### Rust

- 可恢复错误不使用 `unwrap` 与 `expect`，改用 `Result`；错误库沿用项目现有的 thiserror 或 anyhow。
- 优先借用，避免无谓的 clone；生命周期优先由编译器推导。
- 异步运行时与 feature flag 与项目保持一致，不引入第二个运行时。
- 使用 `unsafe` 需写明理由；改动后运行 cargo fmt、cargo clippy 与 cargo test。

### C# 与 .NET

- 确认目标框架与 nullable 上下文；异步调用全链路使用 async 与 await，界面事件处理器之外不写 async void。
- 依赖注入注册与配置来源（appsettings、环境变量）保持既有方式，不硬编码。
- EF Core 的数据迁移需可回滚；注意 N+1 查询与变更跟踪行为。
- `CancellationToken` 需向下传递。

### C 与 C++

- 仅 C++：所有权与生命周期使用 RAII 或智能指针管理，不裸用 new 与 delete。
- 仅 C：分配与释放成对出现，统一出口释放资源；函数注释写明所有权的转移方。
- 明确目标平台与编译器；排查未定义行为、越界访问与整数溢出。
- 头文件或 ABI 变更需单独说明影响面；构建系统改动保持最小。

### 无专属条款的语言

- 先说明该语言与该项目对同类功能的标准写法，再按该写法实现。
- 说明项目对错误处理、并发、类型与依赖管理的既有约定。

## 框架

### React 与 Next.js

- 状态归属：可放在 URL 或父组件的状态不进全局 store；服务端数据走数据获取层，不手写 `useEffect` 拉取。
- 派生状态由计算得出，不使用 `useState` 与 `useEffect` 组合。
- `useEffect` 依赖数组保持正确；列表 key 保持稳定，不用索引。
- 性能先保证正确，`memo` 与 `useMemo` 仅在有证据表明需要时添加。
- 组件拆分遵循现有目录约定。
- 仅 Next.js：先判断组件属于服务端还是客户端，能不写 `use client` 就不写。
- 仅 Next.js：说明路由、缓存与 revalidate 行为。

### Vue 与 Nuxt

- 避免响应式丢失：解构 reactive 对象、遗漏 ref 的 `.value`。
- 复用逻辑抽取为组合式函数，全局状态归属 Pinia。
- 防范服务端渲染水合不一致：随机数、时间与浏览器 API 仅在 `onMounted` 中使用。
- 模板中不写复杂表达式。

### Angular

- 明确使用 signals 还是 RxJS，与项目保持一致；订阅必须退订。
- standalone 与 NgModule 遵循现有结构。
- 表单采用响应式还是模板驱动，与现有写法一致。

### Svelte 与 SvelteKit

- runes 与旧版语法遵循项目现状。
- 数据读取走 load，变更提交走 form actions，遵循现有约定。

### Spring Boot

- 保持 Controller、Service、Repository 分层；DTO 与实体分离，不把实体直接暴露给接口。
- 事务边界明确，注意同类内部自调用导致注解失效。
- 配置走 application.yml 与环境变量，不硬编码；注意 Bean 循环依赖。
- 接口保持向后兼容，错误响应结构与现有一致。

### Django 与 DRF

- 模型变更需同时提供迁移文件，且迁移可回滚。
- 校验放在序列化器，权限走 `permission_classes`，防范越权访问。
- 消除 N+1 查询，使用 `select_related` 与 `prefetch_related`。
- URL、视图与权限结构遵循现有约定。

### FastAPI

- 入参与出参使用 Pydantic 模型；鉴权与数据库会话走依赖注入。
- 端点是同步还是异步需与数据库驱动匹配。
- 明确响应模型与状态码。

### Flask、Express、NestJS、Fastify、Koa

- 保持中间件顺序与统一的错误处理出口。
- 路由、控制器与服务分层；入参校验放在边界层。
- 处理函数内不写业务逻辑。

### Rails

- 遵循约定优先；模型变更配套 migration，参数过滤使用 strong parameters。
- 注意 N+1 查询，使用 includes；路由与控制器结构保持不变。

### Flutter 与 React Native

- 说明 iOS 与 Android 的差异，以及各自需要验证的路径。
- 覆盖生命周期、键盘与安全区、弱网与离线行为。
- 状态管理沿用项目现有方案，不引入新库。

### Electron 与 Tauri

- 仅 Electron：明确主进程与渲染进程的边界；IPC 通道需白名单与参数校验。
- 仅 Electron：preload 暴露的接口保持最小化，不把 Node 能力直接交给渲染层。
- 仅 Tauri：前端调用的命令走 capabilities 白名单，Rust 侧不直接暴露给前端。
- 说明对打包、自动更新与签名的影响。

## 前后端

### 前端

- 四种状态齐全：加载中、成功、空结果、错误；无权限单独处理。
- 无障碍：语义标签、键盘可达、焦点管理、aria 属性、对比度。
- 覆盖响应式断点；文案外置（项目有国际化方案时）。
- 表单：校验时机、错误提示、重复提交防护。
- 处理异步竞态：快速切换、过期响应、乐观更新与回滚。
- 明确浏览器支持范围；包体积不显著增长，需给出预算。
- 不写死模拟数据；不擅自改动设计系统组件。

### 后端

- 接口契约先定稿：路径、方法、入参、出参与错误码；保持向后兼容，破坏性变更单独提出。
- 数据层：表结构变更提供可回滚迁移与索引；说明大数据量下的影响。
- 明确事务边界、并发行为与幂等性（重试是否造成重复写入）。
- 覆盖鉴权与越权（横向与纵向）、输入校验、注入、SSRF、文件上传。
- 错误处理与日志：统一错误码，不泄露内部信息；关键路径有可观测埋点。
- 性能：无 N+1 查询、无无界查询、分页；给出延迟或资源预算。
- 缓存：key 设计、失效时机、击穿与雪崩防护。
- 超时、重试与限流策略；下游失败时的降级行为。

### 全栈

- 先确定契约（OpenAPI 或共享类型），前后端按同一份契约实现。
- 改动顺序：后端先加兼容字段，前端改用新字段，最后删除旧字段。
- 给出联调与回归清单。
- 需要灰度时使用特性开关。

## 场景与附加条款对照

| 项目形态 | 叠加的附加条款 |
| --- | --- |
| React + TypeScript 单页应用 | TypeScript 与 JavaScript、React 与 Next.js、前端 |
| Vue + TypeScript 单页应用 | TypeScript 与 JavaScript、Vue 与 Nuxt、前端 |
| Next.js 全栈应用 | TypeScript 与 JavaScript、React 与 Next.js、全栈 |
| Spring Boot + Vue 管理系统 | Java、Spring Boot、Vue 与 Nuxt、全栈 |
| Django + React 前后端分离 | Python、Django 与 DRF、React 与 Next.js、全栈 |
| FastAPI 服务 | Python、FastAPI、后端 |
| Go 微服务 | Go、后端 |
| Rust 命令行工具 | Rust |
| Electron 桌面应用 | TypeScript 与 JavaScript、Electron 与 Tauri、前端 |
| Tauri 桌面应用 | Rust、Electron 与 Tauri、前端 |
| Flutter 移动应用 | 无专属条款的语言、Flutter 与 React Native、前端 |
| React Native 移动应用 | TypeScript 与 JavaScript、Flutter 与 React Native、前端 |
