# 桌面运维工单看板

基于 React + TypeScript + Vite + ECharts 构建的桌面运维周报可视化看板。

## 功能

- **工单分类占比**：环形饼图展示工单分类（打印机故障与维护、电脑硬件维修、网络故障、软件与系统故障、设备调配与厂商质保）的占比
- **按日期分布**：堆叠柱状图展示一周内每日工单数量（自动隐藏无工单的日期）
- **按科室分布**：横向堆叠柱状图展示各科室工单数量，tooltip 展示科室-区域明细
- **科室索引**：以规范科室名和别名统一历史/新增工单，未知地点进入受限 AI 与人工审核
- **周次切换**：下拉选择器 + 上一周/下一周按钮，支持切换不同周次数据
- **夜间模式**：日间/夜间模式手动切换，自动记忆用户偏好
- **空周状态**：无数据的周次展示占位提示

## 技术栈

| 技术 | 说明 |
|------|------|
| React 19 | UI 框架 |
| TypeScript | 类型安全 |
| Vite | 构建工具 |
| ECharts | 图表库（echarts-for-react） |

## 快速开始

```bash
npm install      # 安装依赖
npm run dev      # 启动开发服务器
npm run build    # 生产构建
```

## 测试

```bash
npm run build          # 前端类型检查 + 构建
npm run test:backend   # 后端 pytest
npm run test:e2e       # Playwright 端到端验收
npm run test:all       # build + 后端测试 + E2E
```

E2E 会自动启动一个临时 SQLite 后端和 Vite 前端，覆盖“公开看板加载 → 后台登录 → 上传周报 → 行内确认分类 → 发布 → 公开看板刷新”的主流程。

## 后端服务

仓库包含一个 FastAPI 后端半成品的完整化实现，位于 `backend/`。它提供周报文件导入、LLM 分类、人工修正、发布版本、回滚、公开 dashboard payload、用户和审计日志接口。

```bash
cd backend
cp .env.example .env
docker compose up -d db redis
python -m pip install -e ".[dev]"
alembic upgrade head
python -m app.scripts.seed
uvicorn app.main:app --reload
```

后端详细说明见 `backend/README.md`，OpenCode/代理对接流程见 `docs/opencode-backend-integration.md`。

## 生产部署

生产部署建议使用仓库根目录的 `docker-compose.prod.yml`：前端由 Nginx 托管，并把 `/api/*` 同源反代到后端容器；后端启动时自动执行 Alembic 迁移。

```bash
cp .env.production.example .env.production
# 编辑 .env.production，至少修改 POSTGRES_PASSWORD、JWT_SECRET、ADMIN_PASSWORD、FRONTEND_ORIGIN
docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build
docker compose --env-file .env.production -f docker-compose.prod.yml --profile tools run --rm bootstrap-admin
```

> **管理员初始化不可省略：** `ADMIN_PASSWORD` 只是 `bootstrap-admin` 的输入，
> 普通的 `docker compose up` 不会自动创建管理员，也不会自动修改数据库中已有管理员的
> 密码。首次部署必须执行上面的 `bootstrap-admin` 命令。如果之后修改了
> `ADMIN_PASSWORD`，需显式重置：

```bash
docker compose --env-file .env.production -f docker-compose.prod.yml --profile tools run --rm \
  -e ADMIN_RESET_PASSWORD=true bootstrap-admin
```

登录时使用 `ADMIN_USERNAME`，密码只填写 `.env.production` 中 `=` 后的实际值；配置值
带引号时不要把引号复制到登录框。

完整上线、备份、恢复和安全配置说明见 `docs/production-deployment.md`。

## 后台管理 UI

前端已接入后台管理页面，入口为 `http://localhost:5173/admin/login`。本地联调请使用 `localhost` 启动前端，默认后端 CORS 来源是 `FRONTEND_ORIGIN=http://localhost:5173`。

seed 后默认管理员账号：

```text
用户名：admin
密码：change-me
```

后台功能包括：

- **导入管理**：下载模板、上传周报文件、查看导入批次，并删除不再需要的 `draft` 草稿
- **断点续传与实时进度**：文件按分片上传；网络中断、刷新页面或 API 重启后，重新选择同一文件即可从服务端已接收位置继续，并显示校验、解析、识别分类和写库阶段
- **自动解析周报**：支持表格模板，也支持 `6.22 科室问题描述...` 这类纯文本流水周报
- **批次审核**：行内编辑日期、科室、区域、描述和最终分类，保存后发布为公开看板版本
- **科室索引**：管理员维护规范名、别名、区域提示和启用状态，其他角色只读查看
- **版本管理**：按周查看已发布版本，并支持管理员回滚
- **审计日志**：查看登录、导入、发布、回滚等操作记录
- **用户管理**：管理员可新增用户、调整角色/启用状态、重置密码

## 数据结构

工单数据定义在 `src/data/tickets.ts`，每条工单包含以下字段：

```typescript
interface Ticket {
  id: number          // 工单 ID
  week: string        // ISO 周次，如 "2026-W27"
  date: string        // 日期，如 "6.29"
  dept: string        // 科室
  area: string        // 区域（"—" 表示未细分）
  category: Category  // 工单分类
  desc: string        // 工单描述
}
```

新增周报数据时，只需向 `tickets` 数组追加带 `week` 字段的记录，周次列表会自动扩展，无需修改其他文件。

## 项目结构

```
src/
├── api/
│   ├── dashboard.ts         # 公开看板 API client
│   ├── types.ts             # 公开接口响应类型
│   ├── admin.ts             # 后台管理 API client
│   └── adminTypes.ts        # 后台管理接口类型
├── admin/                   # 后台管理 UI 页面与样式
├── data/tickets.ts          # 工单结构化数据
├── components/
│   ├── CategoryPie.tsx      # 工单分类占比（环形饼图）
│   ├── DateBar.tsx          # 按日期分布（堆叠柱状图）
│   └── DeptBar.tsx          # 按科室分布（横向堆叠柱状图）
├── chartTheme.ts            # 图表配色（日间/夜间）
├── router.tsx               # 轻量路由（公开看板 + admin）
├── weekUtils.ts             # ISO 周次工具函数
├── App.tsx                  # 看板主页面
├── App.css                  # 看板样式
└── index.css                # 全局样式与主题变量
```

辅助目录：

```
backend/                     # FastAPI 后端、迁移、seed、pytest
deploy/nginx/                # 生产前端 Nginx 反代配置
docs/                        # 对接与生产部署文档
e2e/                         # Playwright 端到端验收测试
scripts/                     # 本地测试辅助脚本
```

## 主题

采用 CSS 自定义属性 + `data-theme` 属性实现日间/夜间模式切换。图表配色通过 `chartTheme.ts` 管理，与页面主题联动。
