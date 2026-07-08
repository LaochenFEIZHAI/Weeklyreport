# 桌面运维工单看板

基于 React + TypeScript + Vite + ECharts 构建的桌面运维周报可视化看板。

## 功能

- **四大分类占比**：环形饼图展示工单分类（打印机故障与维护、电脑硬件维修、软件与系统故障、设备调配与厂商质保）的占比
- **按日期分布**：堆叠柱状图展示一周内每日工单数量（自动隐藏无工单的日期）
- **按科室分布**：横向堆叠柱状图展示各科室工单数量，tooltip 展示科室-区域明细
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
├── data/tickets.ts          # 工单结构化数据
├── components/
│   ├── CategoryPie.tsx      # 四大分类占比（环形饼图）
│   ├── DateBar.tsx          # 按日期分布（堆叠柱状图）
│   └── DeptBar.tsx          # 按科室分布（横向堆叠柱状图）
├── chartTheme.ts            # 图表配色（日间/夜间）
├── weekUtils.ts             # ISO 周次工具函数
├── App.tsx                  # 看板主页面
├── App.css                  # 看板样式
└── index.css                # 全局样式与主题变量
```

## 主题

采用 CSS 自定义属性 + `data-theme` 属性实现日间/夜间模式切换。图表配色通过 `chartTheme.ts` 管理，与页面主题联动。
