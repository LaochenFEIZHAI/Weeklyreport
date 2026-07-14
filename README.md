# Weeklyreport · 桌面运维工单周报系统

Weeklyreport 是一个面向桌面运维团队的周报管理与可视化系统。它将 Excel、CSV 或流水文本周报导入后台，经过科室规范化、故障分类和人工审核后发布为不可变周版本，并在公开看板中展示分类、日期和科室维度的统计结果。

项目不是单纯的静态图表：正式数据源是 PostgreSQL 中的已发布版本。`src/data/tickets.ts` 目前主要提供前端分类类型与配色，不能通过修改该文件发布新周报。

## 核心能力

- 公开看板：周次切换、分类占比、日期分布、科室分布、明暗主题和 PNG 导出。
- 周报导入：支持 `.xlsx`、`.xlsm`、`.csv`、`.txt`、`.md`，并限制单文件只包含一个 ISO 周次。
- 断点续传：浏览器按 1 MiB 分片上传，刷新、断网或 API 重启后可通过同一文件继续。
- 科室规范化：使用规范科室、别名和区域提示统一历史写法；无法可靠识别的记录进入人工确认。
- 辅助分类：可调用 OpenAI 兼容的 `/chat/completions` 接口；未配置模型时仍可完全人工审核。
- 发布与回滚：每次发布创建新的周版本，归档旧版本；管理员可重新激活历史版本。
- 权限与审计：提供 `admin`、`editor`、`viewer` 三种角色，并记录登录、导入、修正、发布、回滚等操作。
- 生产部署：Nginx、FastAPI、PostgreSQL、Redis 通过 Docker Compose 统一编排。

## 系统数据流

```mermaid
flowchart LR
    A["周报文件"] --> B["后台分片上传"]
    B --> C["解析与校验"]
    C --> D["科室规范化"]
    D --> E["可选 LLM 分类"]
    E --> F["人工审核草稿"]
    F --> G["发布周版本"]
    G --> H["PostgreSQL 工单与快照"]
    H --> I["Redis 缓存"]
    I --> J["公开 React 看板"]
    H --> J
```

发布是数据可见性的边界：导入批次处于 `draft` 时不会影响公开看板，只有全部行都有效且分类、科室均已确认后才能发布。

## 技术栈

| 层级 | 技术 |
| --- | --- |
| 前端 | React 19、TypeScript 6、Vite 8、ECharts 6、html2canvas |
| 后端 | Python 3.12、FastAPI、Pydantic、SQLAlchemy 2 |
| 数据 | PostgreSQL 16、Redis 7（可选缓存） |
| 数据库迁移 | Alembic |
| 测试 | pytest、SQLite 测试夹具、Playwright、oxlint |
| 部署 | Docker Compose、Nginx |

## 页面入口

| 地址 | 用途 |
| --- | --- |
| `http://localhost:5173/` | 本地公开看板 |
| `http://localhost:5173/admin/login` | 本地后台登录 |
| `http://localhost:8000/docs` | FastAPI 自动接口文档 |
| `http://localhost:8000/healthz` | 后端健康检查 |

## 本地开发

### 1. 环境要求

- Node.js 24（与前端 Docker 构建镜像一致）
- Python 3.12 或更高版本
- Docker 与 Docker Compose（用于 PostgreSQL、Redis）

### 2. 启动后端

```bash
cd backend
cp .env.example .env
docker compose up -d db redis

python3.12 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/alembic upgrade head
.venv/bin/python -m app.scripts.normalize_departments
.venv/bin/python -m app.scripts.seed
.venv/bin/uvicorn app.main:app --reload
```

后端启动在 `http://localhost:8000`。`seed` 是幂等的，会创建示例管理员和 `2026-W27` 演示周，不会在重复执行时重复插入。

本地示例账号来自 `backend/.env`，默认值为：

```text
用户名：admin
密码：change-me
```

### 3. 启动前端

另开一个终端，在仓库根目录执行：

```bash
cp .env.example .env
npm ci
npm run dev
```

前端通过 `VITE_API_BASE_URL` 访问后端。默认示例配置为 `http://localhost:8000`；后端的 `FRONTEND_ORIGIN` 必须与浏览器实际访问前端的来源完全一致。

### 4. 全容器后端方式

如果不需要后端热更新，也可以让开发 Compose 同时启动 API、数据库和 Redis：

```bash
cd backend
cp .env.example .env
docker compose up -d --build
```

前端仍按上一节在宿主机启动。

## 日常使用流程

1. 登录 `/admin/login`。
2. 在“科室索引”中确认规范科室、别名和区域提示。
3. 在“导入”页下载模板，或直接选择已有周报文件。
4. 打开导入批次，修正日期、科室、区域、描述和最终分类。
5. 确保所有行均为 `valid` 后发布。
6. 前往公开看板选择对应周次验证统计结果。
7. 如需恢复旧数据，由管理员在“版本”页执行回滚。

表格格式的必填列为 `日期`、`科室`、`问题描述`，`区域` 可留空。日期使用 `YYYY-MM-DD`。同一文件中的日期必须属于同一个 ISO 周。

流水文本也可直接导入，例如：

```text
6.22 内二科电脑没网络，5口交换机坏，换新的。
6.23 骨二科电脑能启动，画面不显示，清洁内存解决。
```

未配置 LLM 时，解析出的行会进入 `needs_review`，审核人员选择最终分类后即可发布。

## 角色权限

| 能力 | `viewer` | `editor` | `admin` |
| --- | :---: | :---: | :---: |
| 查看导入、科室、版本、审计 | ✓ | ✓ | ✓ |
| 上传、修正、删除草稿、发布 |  | ✓ | ✓ |
| 新建或修改科室索引 |  |  | ✓ |
| 回滚周版本 |  |  | ✓ |
| 管理用户 |  |  | ✓ |

后台使用 HttpOnly Cookie `weeklyreport_session` 保存登录状态。生产环境通过 HTTPS 提供服务时必须启用安全 Cookie。

## 常用命令

```bash
# 前端静态检查
npm run lint

# TypeScript 检查与生产构建
npm run build

# 后端测试（要求 backend/.venv 已创建）
npm run test:backend

# 端到端主流程测试
npm run test:e2e

# 构建 + 后端测试 + E2E
npm run test:all
```

E2E 会在隔离端口启动临时 SQLite 后端和 Vite 前端，覆盖“公开看板 → 登录 → 新建科室 → 分片上传 → 审核 → 发布 → 看板刷新 → 删除草稿”的主流程，不会连接生产数据库。

后端单独测试：

```bash
cd backend
.venv/bin/python -m pytest
.venv/bin/ruff check .
```

## 项目结构

```text
Weeklyreport/
├── src/
│   ├── api/                 # 公共与后台 API 客户端、TypeScript 接口类型
│   ├── admin/               # 登录、导入审核、科室、版本、审计、用户页面
│   ├── components/          # ECharts 图表组件
│   ├── App.tsx              # 公开看板状态与页面组合
│   ├── main.tsx             # 前端入口与顶层路由
│   └── router.tsx           # 基于 History API 的轻量路由
├── backend/
│   ├── app/api/             # FastAPI 公共与后台路由
│   ├── app/services/        # 导入、科室、分类、快照、缓存、上传服务
│   ├── app/models.py        # SQLAlchemy 数据模型
│   ├── app/schemas.py       # Pydantic 请求/响应模型
│   ├── migrations/          # Alembic 数据库迁移
│   └── tests/               # 后端单元与接口测试
├── e2e/                     # Playwright 端到端测试
├── deploy/                  # Nginx 与 PostgreSQL 运维辅助配置
├── docs/                    # 开发、对接与生产部署文档
├── docker-compose.prod.yml  # 生产编排
└── package.json             # 前端及统一测试命令
```

## API 概览

公开接口：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/healthz` | 健康检查 |
| `GET` | `/api/public/weeks` | 可选择的周次窗口 |
| `GET` | `/api/public/dashboard?weekKey=2026-W27` | 指定周的看板快照 |

后台接口以 `/api/admin` 为前缀，涵盖登录、科室索引、导入/断点续传、行审核、发布、版本回滚、审计和用户管理。完整参数可在后端启动后查看 `/docs`，或阅读 [backend/README.md](backend/README.md)。

## 生产部署

推荐使用 GitHub Actions 自动构建的 GHCR 镜像，而不是每次复制 `delivery/` 或在生产服务器重新编译源码。

每次代码推送到 `master` 后，工作流会先运行前端检查、后端测试和 Playwright E2E，再发布：

- `ghcr.io/laochenfeizhai/weeklyreport-web:latest`
- `ghcr.io/laochenfeizhai/weeklyreport-api:latest`
- 对应提交的 `sha-xxxxxxx` 精确版本

推送 `v*` 标签时还会发布同名镜像标签并自动创建 GitHub Release，适合生产固定版本与回滚。

首次部署只需克隆仓库并准备一次环境文件：

```bash
git clone https://github.com/LaochenFEIZHAI/Weeklyreport.git
cd Weeklyreport
cp .env.production.example .env.production
# 修改所有示例密码、JWT_SECRET、FRONTEND_ORIGIN 等配置
./scripts/update-production.sh
docker compose --env-file .env.production -f docker-compose.prod.yml --profile tools run --rm bootstrap-admin
```

以后每次更新只需等待 GitHub Actions 中的 `Verify and publish deployment images` 变绿，然后在服务器执行：

```bash
./scripts/update-production.sh
```

部署指定发布版或回滚到旧版本：

```bash
./scripts/update-production.sh v2026.07.14.1
```

GHCR 包为私有时，服务器需要预先执行一次 `docker login ghcr.io`，使用具有 `read:packages` 权限的 GitHub Personal Access Token；也可以在 GitHub Packages 设置中将两个镜像包改为公开。脚本会拉取预构建镜像、运行数据库迁移、重建容器并等待健康检查，不会删除 PostgreSQL、Redis 或断点续传卷。

如果 GitHub 暂时不可用，仍可在仓库根目录执行原来的本地构建兜底：

```bash
docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build
```

生产环境由 Nginx 提供唯一入口，并将 `/api/*` 同源反向代理到 FastAPI。PostgreSQL 是事实数据源，Redis 仅用于缓存；不要在升级时执行 `docker compose down -v`。

上线、HTTPS、安全配置、管理员重置、数据库密码轮换、备份和恢复详见 [生产部署指南](docs/production-deployment.md)。

## 开发文档

- [开发迭代指南](docs/development-iteration-guide.md)：面向参与开发的工程师，说明改动定位、数据迁移、测试策略和交付检查。
- [后端说明](backend/README.md)：后端配置、导入规则和 API 清单。
- [OpenCode/代理对接](docs/opencode-backend-integration.md)：面向编码代理的接口契约和操作护栏。
- [生产部署指南](docs/production-deployment.md)：部署、运维、备份和恢复。

面向零基础开发人员的本地分模块代码解读文档按项目要求不纳入 Git；文件名及排除规则见本地 `.gitignore`。
