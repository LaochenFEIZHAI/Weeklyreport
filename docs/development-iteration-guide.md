# Weeklyreport 开发迭代指南

本文面向已经能够阅读 TypeScript/Python、准备参与 Weeklyreport 开发的工程师。目标是说明一次改动应从哪里开始、必须同步哪些层、如何验证，以及哪些数据一致性约束不能破坏。

如果只想运行系统，请先阅读仓库根目录的 [README](../README.md)；生产操作请阅读 [生产部署指南](production-deployment.md)。

## 1. 先理解四条边界

### 1.1 草稿与公开数据的边界

上传文件先生成 `ImportBatch` 和 `ImportRow` 草稿。只有批次中的每一行都满足以下条件时，后端才允许发布：

- 日期有效，且仍属于批次原有 ISO 周；
- 已关联有效的规范科室；
- 问题描述非空；
- 已确认最终分类；
- `validation_status` 为 `valid`。

不要让公开接口直接读取导入草稿。公开看板只读取当前激活的 `WeekVersion` 对应 `DashboardSnapshot`。

### 1.2 版本与工单的边界

发布不会覆盖原版本的 `Ticket`，而是：

1. 将同周当前激活版本设为 `archived`；
2. 创建递增版本号的 `WeekVersion`；
3. 从已审核导入行复制出该版本的不可变 `Ticket`；
4. 生成 `DashboardSnapshot`；
5. 更新或清除相关 Redis 缓存。

回滚的含义是重新激活历史版本，不是把历史数据复制成一个新版本。

### 1.3 PostgreSQL 与 Redis 的边界

PostgreSQL 是事实数据源，Redis 只是可丢弃缓存。Redis 未配置或暂时不可用时，服务仍应从 PostgreSQL 返回数据。任何会改变公开结果的后端改动，都要检查快照重建与缓存失效是否完整。

### 1.4 前端类型与后端契约的边界

项目当前没有自动生成 TypeScript API 类型。后端的 `app/schemas.py` 与前端的 `src/api/types.ts`、`src/api/adminTypes.ts` 是手工同步的。修改响应字段时必须同步两端，并至少补充一个接口或 E2E 测试。

## 2. 架构与模块职责

### 2.1 前端

| 路径 | 职责 | 常见改动 |
| --- | --- | --- |
| `src/main.tsx` | React 入口、公开/后台顶层分流、404 | 新增顶层页面 |
| `src/router.tsx` | History API 轻量路由 | 导航行为、Link 组件 |
| `src/App.tsx` | 公开看板的数据加载、状态、周切换、图片导出 | 看板交互、统计卡片 |
| `src/components/` | 三个 ECharts 图表 | 图表维度、tooltip、样式 |
| `src/api/dashboard.ts` | 公开接口请求与错误包装 | 公开 API 调用 |
| `src/api/admin.ts` | 登录、导入、断点续传、发布等后台请求 | 后台 API 调用、上传协议 |
| `src/api/types.ts` | 公开响应类型 | 公开契约变化 |
| `src/api/adminTypes.ts` | 后台响应与表单类型 | 后台契约变化 |
| `src/admin/AdminApp.tsx` | 后台登录态、菜单和页面分发 | 新增后台页面、权限导航 |
| `src/admin/*Page.tsx` | 各后台业务页面 | 导入、审核、科室、版本、审计、用户 |
| `src/data/tickets.ts` | 分类联合类型、分类顺序、配色及遗留演示数据 | 分类显示；不是正式数据入口 |
| `src/chartTheme.ts` | ECharts 明暗主题 | 图表主题 |
| `src/index.css`、`src/App.css`、`src/admin/Admin.css` | 全局、公开和后台样式 | 页面视觉 |

### 2.2 后端

| 路径 | 职责 | 常见改动 |
| --- | --- | --- |
| `backend/app/main.py` | FastAPI 创建、CORS、路由挂载、健康检查 | 中间件、全局配置 |
| `backend/app/api/public.py` | 周次列表与公开看板接口 | 公开读模型 |
| `backend/app/api/admin.py` | 登录、科室、导入、发布、回滚、审计、用户接口 | 后台业务编排 |
| `backend/app/api/deps.py` | Cookie 登录用户解析、角色检查 | 鉴权规则 |
| `backend/app/models.py` | SQLAlchemy 持久化模型 | 表、字段、关系、索引 |
| `backend/app/schemas.py` | Pydantic 请求/响应结构 | API 参数和输出 |
| `backend/app/constants.py` | 分类、角色、状态枚举 | 跨层固定值 |
| `backend/app/services/importer.py` | 文件读取、流水文本拆分、逐行校验、分类编排 | 导入格式和解析规则 |
| `backend/app/services/departments.py` | 科室种子、别名匹配、区域提取、回填 | 科室规范化 |
| `backend/app/services/classifier.py` | OpenAI 兼容的科室/故障分类调用 | LLM 请求和降级 |
| `backend/app/services/snapshots.py` | 聚合看板 payload、持久化和重建快照 | 统计口径 |
| `backend/app/services/cache.py` | Redis 容错缓存 | 缓存键和 TTL |
| `backend/app/services/uploads.py` | 分片临时文件、SHA-256、过期清理 | 断点续传存储 |
| `backend/app/services/audit.py` | 审计记录写入 | 新操作审计 |
| `backend/app/services/week.py` | ISO 周与日期展示 | 周次算法 |
| `backend/migrations/versions/` | Alembic 迁移历史 | 数据库演进 |
| `backend/app/scripts/` | 管理员初始化、演示数据、科室规范化 | 初始化和运维脚本 |

### 2.3 测试与部署

| 路径 | 职责 |
| --- | --- |
| `backend/tests/test_importer.py` | 文件解析与跨周校验 |
| `backend/tests/test_departments.py` | 科室匹配、权限、回填和审计 |
| `backend/tests/test_import_publish.py` | 上传、导入、发布、公开看板和快照 |
| `backend/tests/test_seed.py` | 初始化脚本幂等性 |
| `e2e/admin-dashboard.spec.ts` | 浏览器主业务流程 |
| `scripts/e2e-backend.sh` | E2E 临时 SQLite 后端启动器 |
| `docker-compose.prod.yml` | 生产服务、卷、健康检查和管理员工具容器 |
| `deploy/nginx/default.conf` | 静态站点、SPA fallback、API 反向代理和流式响应 |

## 3. 本地开发基线

首次准备：

```bash
cd backend
cp .env.example .env
docker compose up -d db redis
python3.12 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/alembic upgrade head
.venv/bin/python -m app.scripts.normalize_departments
.venv/bin/python -m app.scripts.seed
```

启动后端：

```bash
cd backend
.venv/bin/uvicorn app.main:app --reload
```

启动前端：

```bash
cp .env.example .env
npm ci
npm run dev
```

开始迭代前建议确认基线：

```bash
git status --short
npm run lint
npm run build
npm run test:backend
```

E2E 首次运行还需要本机已有 Playwright Chromium；缺少时按 Playwright 提示安装。不要把 `.env`、数据库、上传分片、测试报告或构建产物提交到仓库。

## 4. 一次迭代的标准流程

### 4.1 定义验收行为

先用用户可观察的结果描述需求，例如：

- “编辑者上传 50 MiB 文件时，网络中断后重新选择同一文件能从服务端偏移继续”；
- “管理员修改规范科室名后，已发布看板立即显示新名称”；
- “未登录用户访问后台数据接口返回 401”。

同时写清不在本次范围内的事项，避免无意扩大数据迁移或权限边界。

### 4.2 找到最短数据链

按行为从外向内追踪：

```text
页面事件
→ src/api 请求函数
→ FastAPI 路由
→ Pydantic schema
→ service
→ SQLAlchemy model / snapshot / cache
→ API response
→ 页面状态
```

如果改动只涉及样式，不需要触碰后端；如果改动了持久化字段，不能只改前端和 schema。

### 4.3 先补最靠近规则的测试

- 纯解析或匹配规则：优先写 pytest 单元测试。
- 权限、事务、发布状态：写 FastAPI 客户端接口测试。
- 前后端组合和用户主流程：补 Playwright。
- 视觉微调：至少执行构建并人工检查公开页和后台页的明暗主题。

### 4.4 小步实现并逐层验证

一次提交尽量只包含一个可解释的业务变化。仓库已有提交使用 `feat:`、`fix:`、`docs:` 等前缀，可继续采用，例如：

```text
feat: add import row search
fix: invalidate week cache after rollback
docs: explain local migration workflow
```

### 4.5 完成 Definition of Done

一次迭代至少满足：

- 用户路径可操作，加载、空数据、失败和权限不足状态均有处理；
- 后端校验不能只依赖前端；
- 数据库变更有向前迁移；
- 公开数据变化会同步快照并处理缓存；
- 新增敏感操作会写审计日志；
- API 类型在前后端同步；
- 相关测试通过，文档和环境示例已更新；
- `git status` 中不包含密钥、数据库、上传文件或测试产物。

## 5. 常见改动剧本

### 5.1 修改公开看板

只改变已有 payload 的展示方式时：

1. 修改 `src/App.tsx` 或 `src/components/`；
2. 如改变字段消费方式，同步 `src/api/types.ts`；
3. 检查明暗主题、空周、加载失败和图片导出；
4. 运行 `npm run lint` 与 `npm run build`。

如果需要新增统计口径：

1. 在 `backend/app/services/snapshots.py` 生成新字段；
2. 更新 `backend/app/schemas.py`（若该响应已有对应 schema）和 `src/api/types.ts`；
3. 在 `test_import_publish.py` 断言新聚合结果；
4. 在前端读取并展示；
5. 考虑已有数据库中的旧快照如何重建。当前可复用 `rebuild_snapshots`，但生产执行方式必须在部署说明中写清。

不要在浏览器端重新发明与后端不同的业务统计口径。当前图表为了 ECharts 展示会从 `tickets` 做局部计算；新增正式统计字段时，应优先让快照成为统一契约。

### 5.2 新增后台页面或接口

后端顺序：

1. 在 `schemas.py` 定义请求/响应；
2. 将业务规则放入合适的 `services/` 模块；
3. 在 `api/admin.py` 编排事务、权限和审计；
4. 为成功、无权限、无效输入补接口测试。

前端顺序：

1. 在 `adminTypes.ts` 同步类型；
2. 在 `admin.ts` 增加请求函数，继续使用 `adminFetch` 统一处理 Cookie、401/403 和错误详情；
3. 新建页面组件；
4. 在 `AdminApp.tsx` 添加路由和按角色显示的菜单；
5. 为关键用户路径补 E2E。

仅隐藏菜单不是权限控制。每个受限写接口都必须使用 `require_roles(...)`。

### 5.3 修改数据库结构

1. 修改 `backend/app/models.py`；
2. 必要时同步 `schemas.py` 和前端类型；
3. 在 `backend/` 下生成新迁移：

```bash
.venv/bin/alembic revision --autogenerate -m "describe change"
```

4. 人工审查生成文件，确认外键、索引、默认值、空值策略和 SQLite/PostgreSQL 兼容性；
5. 在本地数据库升级：

```bash
.venv/bin/alembic upgrade head
.venv/bin/alembic current
```

6. 使用全新测试数据库运行 pytest 和 E2E；
7. 如需回填历史数据，把过程设计为幂等，并为重复执行补测试。

迁移文件一旦用于共享或生产环境，不要修改旧 revision；继续新增 revision。生产 API 容器启动时会自动执行 `alembic upgrade head`，因此迁移必须能在无人交互的情况下安全完成。

### 5.4 修改导入格式或解析规则

入口位于 `backend/app/services/importer.py`：

- `read_rows` 决定支持的扩展名和表格/流水文本回退；
- `_read_*` 负责读取文件；
- `_split_*`、`_extract_dept` 负责流水文本拆分；
- `parse_import_file` 负责逐行结构校验、科室解析和故障分类；
- `make_template_*` 负责下载模板。

迭代时必须覆盖：

- UTF-8 BOM 与中文编码；
- 空文件、缺少表头、非法日期；
- 跨 ISO 周文件；
- 编号步骤不能误拆成新工单；
- LLM 未配置、超时或返回非法 JSON；
- 低置信度结果必须保留人工审核路径。

上传大小由 `MAX_UPLOAD_SIZE` 控制。推荐浏览器流程每次只把 1 MiB 分片交给 Nginx；旧的整文件 `/imports/stream` 仍受 Nginx `client_max_body_size` 限制。调整上传策略时要同时核对前端分片、后端限制、Nginx、持久卷和过期清理。

### 5.5 修改分类集合

这是跨层高风险改动，至少同步：

- `backend/app/constants.py` 的 `Category` 和 `CATEGORIES`；
- 数据库迁移中的枚举/约束策略；
- `backend/app/services/classifier.py` 的候选集合；
- `src/data/tickets.ts` 的 `Category`、`categories`、`categoryColors`；
- 前后端测试样例、文档和导入审核下拉框。

先决定历史工单如何映射，再写迁移。不能只在前端增加颜色或只修改 LLM prompt。

### 5.6 修改科室索引

运行时的规范科室和别名保存在数据库，管理员可通过后台维护。`INITIAL_DEPARTMENTS` 用于首次初始化和历史回填，不应成为日常业务编辑入口。

代码层规则变化要重点测试：

- Unicode 全半角、大小写和空格归一化；
- 最长别名优先与别名冲突；
- 区域提示提取；
- 低置信度或未知地点进入唯一的 fallback 科室；
- fallback 科室不能停用、重命名或替换；
- 规范科室重命名会更新历史 `ImportRow`、`Ticket` 并重建受影响快照。

### 5.7 修改登录或权限

登录令牌是 HS256 JWT，放在 HttpOnly、SameSite=Lax Cookie 中。开发时最常见的问题是前端来源与 `FRONTEND_ORIGIN` 不一致。

权限变更必须同时检查：

- `api/deps.py` 的角色依赖；
- 每个路由声明的角色；
- `AdminApp.tsx` 的菜单可见性；
- 页面收到 401/403 时的状态；
- 登录失败、成功、登出及敏感写操作的审计；
- 生产环境 `JWT_SECRET` 与 `SESSION_COOKIE_SECURE`。

### 5.8 修改发布、回滚、快照或缓存

需要同时验证以下不变量：

- 同一周最多一个 `active` 版本；
- 版本号单调递增；
- 发布后的 `Ticket` 来自已确认草稿；
- 快照关联具体版本，而不是只关联周次；
- 回滚后公开接口立即返回目标版本；
- `dashboard:{weekKey}:active` 与 `dashboard:weeks` 正确失效；
- Redis 关闭时结果仍正确。

如果业务要求更强的并发保证，还需要评估数据库级唯一约束或事务锁；当前应用层会归档已激活版本，但数据库没有“每周只能有一个 active”的部分唯一索引。

## 6. 测试策略

### 6.1 快速反馈

```bash
npm run lint
npm run build

cd backend
.venv/bin/ruff check .
.venv/bin/python -m pytest tests/test_importer.py
```

### 6.2 按模块执行

```bash
cd backend
.venv/bin/python -m pytest tests/test_departments.py
.venv/bin/python -m pytest tests/test_import_publish.py
.venv/bin/python -m pytest tests/test_seed.py
```

pytest 使用 SQLite 测试夹具，不要求 PostgreSQL 和 Redis 已启动。涉及 PostgreSQL 专属行为、索引或迁移时，仍要额外在本地 PostgreSQL 上执行 Alembic 升级和真实接口检查。

### 6.3 全链路

```bash
npm run test:all
```

`test:all` 包含前端构建、pytest 和 Playwright，但不包含 `npm run lint` 或后端 Ruff；交付前应单独执行这两项。

Playwright 固定单 worker，自动创建临时 SQLite 文件并使用隔离端口。测试失败时查看 `test-results/` 中的 trace 和截图，该目录不应提交。

### 6.4 测试数据原则

- 测试应自己创建用户、科室、批次和文件，不依赖开发数据库当前内容；
- 需要 LLM 结果时使用可控 fake/monkeypatch，不发真实网络请求；
- 时间、周次和版本号使用固定值，避免跨年或周一边界导致波动；
- 同时断言数据库状态与公开 API，不只断言 HTTP 200。

## 7. 调试手册

### 前端提示“网络连接失败”

依次检查：

```bash
curl -f http://localhost:8000/healthz
```

- 根目录 `.env` 的 `VITE_API_BASE_URL` 是否正确；
- 后端是否监听 8000；
- 修改 `.env` 后是否重启 Vite。

### 登录成功但后续接口 401

- 浏览器访问前端的来源是否精确等于 `FRONTEND_ORIGIN`；
- 前端后台请求是否继续设置 `credentials: include`；
- 本地 HTTP 是否误设 `SESSION_COOKIE_SECURE=true`；
- Cookie 名是否与后端设置一致。

### 导入后不能发布

- 查看批次每行的 `validation_errors`；
- 确认日期没有被修改到另一 ISO 周；
- fallback 科室必须人工改为有效规范科室；
- `final_category` 不能为空；
- 已发布批次不能再次修正或发布。

### 修改科室后公开看板仍是旧值

- 确认修改的是规范科室名，而不只是别名；
- 查看审计日志中的 `rebuiltSnapshots`；
- 暂停 Redis 后直接请求接口，区分快照问题与缓存问题；
- 检查 `rebuild_snapshots` 是否覆盖受影响版本。

### 数据库迁移失败

```bash
cd backend
.venv/bin/alembic current
.venv/bin/alembic heads
.venv/bin/alembic history
```

先确认数据库当前 revision 和代码 head，不要删除生产卷或直接手改 `alembic_version`。需要修复时新增可审查的迁移。

## 8. 文档与配置同步清单

| 改动 | 至少同步 |
| --- | --- |
| 新环境变量 | `.env.example`、`.env.production.example`、`core/config.py`、Compose、README/部署文档 |
| 新 API | schema、前端类型与 client、后端 README 或接口文档、测试 |
| 新页面 | `AdminApp.tsx` 路由/菜单、权限说明、E2E（关键流程） |
| 新数据库字段 | model、Alembic、schema、类型、测试、备份/迁移说明（如有影响） |
| 新分类 | 后端枚举、迁移、LLM、前端类型/颜色、测试、文档 |
| 新上传规则 | 前端分片、后端配置、Nginx、卷、过期清理、部署文档 |
| 新敏感操作 | 角色校验、审计事件、权限表、接口测试 |

## 9. 交付前检查

```bash
git diff --check
npm run lint
npm run build
npm run test:backend
cd backend && .venv/bin/ruff check .
cd .. && npm run test:e2e
git status --short
```

合并到 `master` 后不再手工复制 `delivery/`：GitHub Actions 会在上述检查和 E2E 通过后发布 `latest` 与 `sha-*` 两组 GHCR 镜像。需要形成稳定版本时推送 `v*` 标签，工作流会额外发布同名镜像并创建 GitHub Release。生产服务器等待工作流变绿后只执行：

```bash
./scripts/update-production.sh
```

如需锁定版本或回滚，向脚本传入 `v*` 或 `sha-*` 标签。不要为了升级执行 `docker compose down -v`。

生产变更还要确认：

- 在备份上验证迁移和恢复；
- `.env.production` 未提交，示例密码已替换；
- `FRONTEND_ORIGIN` 与外部访问地址一致；
- HTTPS 环境已设置 `SESSION_COOKIE_SECURE=true`；
- PostgreSQL、Redis 和 `upload-data` 卷不会在升级时被删除；
- 首次部署已执行 `bootstrap-admin`；
- GitHub Actions 已成功发布目标版本的 web/api 镜像；
- 公共看板、后台登录、上传、发布、回滚和健康检查均完成烟测。
