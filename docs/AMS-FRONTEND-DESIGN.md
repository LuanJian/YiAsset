# YiAsset 前端页面设计规范

> 版本：v1.0 · 2026-12-27
> 配套文档：[AMS-YIDESK-INTEGRATION.md](./AMS-YIDESK-INTEGRATION.md)（后端打通规范）
> 适用：`YiAsset/web/` 全部页面（后台 admin / 系统 system / 员工端 portal）

---

## 0. 这份规范要解决什么

对现状做了一次实测盘点，主要问题是**同类元素各写一套**，不是审美问题：

| 项 | 现状 | 问题 |
|---|---|---|
| 表单弹窗宽度 | **8 种**：420 / 440 / 460 / 480 / 500 / 520 / 560 / 620 px | 同一类表单宽度随机，视觉不成体系 |
| 操作列按钮 | 全局 **0 处**使用 `.row-actions` 容器 | 按钮间距靠 EP 默认 `margin-left`，且按权限 `v-if` 增删导致列宽跳动 |
| 按钮形态 | **47 处** `link` 文字按钮 | 与表格密度不匹配，可点区域小 |
| 分页默认 | 10 行/页，无行数选择 | 台账类页面翻页次数多 |
| 全局样式 | `styles.css` 仅 30 行，无 token 体系 | 颜色/间距/圆角散落各处硬编码 |
| 主色 | `#409eff`（EP 默认）硬编码在 3 处 | 无法统一调整 |

本文档给出**可执行的最小收敛方案**：不重写页面，只把上述几类元素统一到明确档位。

---

## 1. 设计 Token（先落地这一层）

### 1.1 现状

`src/styles.css` 只有 30 行，无 CSS 变量；颜色直接写 `#409eff`、`#909399`、`#f5f7fa`。

### 1.2 要求

新建 `src/styles/tokens.css`，在 `main.js` 里**早于** `styles.css` 引入，通过覆盖 Element Plus 变量实现全局统一（EP 2.x 支持 CSS 变量覆盖，无需 SCSS）：

```css
:root {
  /* 主色：沿用 EP 默认蓝，避免全站色相跳变；将来换品牌色只改这一处 */
  --el-color-primary: #409eff;

  /* 文字层级 */
  --ams-text-1: #303133;   /* 主要 */
  --ams-text-2: #606266;   /* 次要 */
  --ams-text-3: #909399;   /* 辅助/说明 */
  --ams-text-4: #c0c4cc;   /* 占位/禁用 */

  /* 背景与描边 */
  --ams-bg-page: #f5f7fa;
  --ams-bg-card: #ffffff;
  --ams-border: #ebeef5;

  /* 圆角：卡片与弹窗统一 8px，小控件 4px */
  --ams-radius-lg: 8px;
  --ams-radius-sm: 4px;

  /* 间距：4 的倍数，只用这四档 */
  --ams-gap-xs: 4px;
  --ams-gap-sm: 8px;
  --ams-gap-md: 14px;
  --ams-gap-lg: 20px;

  /* 字号（对标 YiDesk） */
  --ams-fs-xs: 11px;        /* 极小辅助：消息时间、页脚、打印备注 */
  --ams-fs-sm: 12px;        /* 说明/提示/标签/统计标签/图表图例 */
  --ams-fs-sub: 13px;       /* 次要正文、区块小标题、详情次要值 */
  --ams-fs-md: 14px;        /* 正文/表格/表单/按钮/菜单/页签（EP 默认） */
  --ams-fs-lg: 15px;        /* 页面顶栏标题/卡片标题/详情标题 */
  --ams-fs-logo: 16px;      /* 品牌 Logo */
  --ams-fs-stat-sm: 22px;   /* 次级统计数字、登录品牌标题、统计卡图标 */
  --ams-fs-xl: 24px;        /* 统计数字（主） */
}
```

**规则**：
- 禁止在 `.vue` 的 `<style>` 里硬编码上面这些颜色值，一律用 `var(--ams-*)` 或 `var(--el-color-*)`。
- 禁止新增 `--ams-gap-*` 之外的间距值（如 `13px`、`17px`）。
- 例外：一次性微调（如 `margin-top: 2px`）允许，但不得用于重复出现 3 次以上的场景。

### 1.3 迁移方式

先加 `tokens.css` 并全局引入，**页面样式暂不改动**（视觉无变化），后续改动触及哪个页面就顺手替换哪个，避免一次性全量改引入风险。

### 1.4 字号体系（对标 YiDesk）

以 YiDesk 实际界面与源码为基准（Element Plus 默认 14px 正文，不额外覆盖），全站只允许以下 8 档，统一走 `--ams-fs-*` Token：

| Token | 字号 | 字重 | 用途 | YiDesk 对应 |
|---|---|---|---|---|
| `--ams-fs-xs` | 11px | 400 | 消息时间、页脚、打印备注、未读圆点 | 侧栏页脚 11px / 极小徽标 |
| `--ams-fs-sm` | 12px | 400 | 说明/提示（`.muted`、`.tips`、`.hint`）、标签、统计标签、图表图例、附件名 | `.muted` 12px、`.stat-label` 12px、alert 描述 12px |
| `--ams-fs-sub` | 13px | 400/600 | 次要正文、区块小标题（如权限模块名）、详情次要值、公告摘要 | `.gd-section-title` 13px 600、详情编号 13px、alert 标题 13px |
| `--ams-fs-md` | 14px | 400 | 正文、表格、表单、按钮、菜单、页签、消息标题、列表主文字 | Element Plus 默认 14px |
| `--ams-fs-lg` | 15px | 600 | 页面顶栏标题、卡片/图表标题、详情标题、公告标题 | `.header-title` 15px 600、`.detail-title` 15px 600 |
| `--ams-fs-logo` | 16px | 600 | 侧栏/门户品牌 Logo | `.logo` 16px 600 |
| `--ams-fs-stat-sm` | 22px | 600 | 次级统计数字（待办数、我的资产概览）、登录品牌标题、统计卡图标 | 登录品牌 22px、次级统计 22px |
| `--ams-fs-xl` | 24px | 600 | 统计卡主数字 | `.stat-value` 24px 700 |

**落地规则**：
- 全局在 `styles.css` 统一：`body` 14px；`h3` 15px/600（卡片与区块标题）；`h4` 14px/600（弹窗内小节标题）；`.el-table` 14px；`.el-alert__title` 13px、`.el-alert__description` 12px（与 YiDesk `App.vue` 一致）。
- 组件内只允许写 `var(--ams-fs-*)`，禁止再出现 10px / 15px / 20px 等游离字号；打印窗口（独立文档，不继承页面变量）允许写字面量，但取值须落在本表档位内（14 / 13 / 11）。
- 移动端（≤768px）：表格 12px、统计卡数字 22px；输入类控件字号统一提升到 16px（iOS 聚焦不自动放大，与 YiDesk 一致）。

---

## 2. 弹窗宽度：收敛为三档

### 2.1 现状问题

8 种宽度：420 / 440 / 460 / 480 / 500 / 520 / 560 / 620。其中 420、440、460、480、500 五档差异肉眼不可辨，属于无意义细分。

### 2.2 规定档位

**只允许三个宽度，按字段数分档：**

| 档位 | 宽度 | 适用 | 判定标准 |
|---|---|---|---|
| 窄 | `480px` | 单字段确认、简单表单 | 字段 ≤ 3 个，且无 textarea |
| 中 | `560px` | 常规表单 | 字段 4–7 个，textarea ≤ 2 行 |
| 宽 | `720px` | 复杂表单、含横向排列内容 | 字段 ≥ 8 个；**或**含 textarea ≥ 3 行；**或**含单选/复选组、多控件并排 |

**升级规则（重要）**：只要弹窗内**有横向排列的内容**（单选组、复选组、日期范围、多列布局），宽度不足就会换行 —— 这种情况**直接升到 720px**，不要保留 500/520 这种中间值。

### 2.3 落地方式

在 `styles.css` 定义三个语义类，页面用 class 而非直接写 width：

```css
/* 弹窗三档宽度：优先用 class，避免各页各写一个 px 值 */
.dlg-sm { --el-dialog-width: 480px; }
.dlg-md { --el-dialog-width: 560px; }
.dlg-lg { --el-dialog-width: 720px; }
```

```vue
<!-- 正确 -->
<el-dialog v-model="visible" class="dlg-md" title="编辑资产">

<!-- 错误：直接写任意 px -->
<el-dialog v-model="visible" width="520px" title="编辑资产">
```

### 2.4 存量改造清单

按 `grep -o 'width="[^"]*"' | sort | uniq -c` 得到的分布，逐一归入三档：

- `420px` / `440px` / `460px` → 按字段数判：≤3 字段用 `dlg-sm`，否则 `dlg-md`
- `480px` → 保持（已是 `dlg-sm`）
- `500px` / `520px` → `dlg-md`
- `560px` → 保持（`dlg-md`）
- `620px` → `dlg-lg`

**判据**：不要按字段数机械套，先看弹窗里有没有横向排列的元素（用 `getBoundingClientRect().top` 比对子项是否在同一行）。有横向排列就升 720。

---

## 3. 表格行内操作列

### 3.1 现状问题

全局 0 处使用 `.row-actions`，操作列直接平铺按钮：

```vue
<!-- 现状：AssetList.vue:58 -->
<el-table-column label="操作" width="230" fixed="right">
  <template #default="{ row }">
    <el-button link type="primary" @click="openDetail(row)">详情</el-button>
    <el-button v-if="auth.hasPerm('asset:update')" link @click="openEdit(row)">编辑</el-button>
    ...
```

三个问题：
1. **列宽随权限跳变**：低权限用户少两个按钮，列内容左对齐但宽度固定 230px，出现大片空白；高权限用户按钮挤到换行。
2. **按钮间距依赖 EP 默认**：`el-button + el-button` 有 `margin-left: 12px`，与自定义 gap 混用会不一致。
3. **按状态 `v-if` 隐藏按钮**：同一行的按钮位置随状态改变，用户找不到。

### 3.2 规定

```css
/* styles.css 追加 */
.row-actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--ams-gap-xs);
  flex-wrap: nowrap;          /* 不换行：列宽算足 */
}
.row-actions .el-button + .el-button {
  margin-left: 0;             /* 去掉 EP 默认左边距，交给 gap */
}
```

```vue
<!-- 正确 -->
<el-table-column label="操作" width="240" fixed="right">
  <template #default="{ row }">
    <div class="row-actions">
      <el-button size="small" type="primary" plain @click="openDetail(row)">查看</el-button>
      <el-button v-if="auth.hasPerm('asset:update')" size="small" @click="openEdit(row)">编辑</el-button>
      <!-- 不可操作时保留按钮并置灰，不要 v-if 隐藏 -->
      <el-tooltip :disabled="canDelete(row)" content="在用资产不能删除" placement="top">
        <span>
          <el-button size="small" type="danger" plain :disabled="!canDelete(row)" @click="del(row)">删除</el-button>
        </span>
      </el-tooltip>
    </div>
  </template>
</el-table-column>
```

**四条硬规则**：

1. **按钮组必须包 `.row-actions`** —— 否则间距与对齐不可控。
2. **按状态变化的按钮用 `:disabled` + tooltip，不用 `v-if`** —— 位置固定，操作列不会重排。`v-if` 只用于**按权限**整组消失的场景。
3. **列宽按实际像素算，留余量**：`按钮宽之和 + gap × (n-1) + 单元格内边距约 24px`。中文小按钮约 48px，四按钮即 `4×48 + 3×4 + 24 = 228px` → 取 240px。
4. **按钮形态统一**：

| 场景 | 写法 |
|---|---|
| 行内主操作（查看/详情） | `size="small" type="primary" plain` |
| 行内次操作（编辑） | `size="small"` |
| 行内危险操作（删除/报废） | `size="small" type="danger" plain` |
| 筛选栏主操作（新增/导出） | 默认尺寸 `type="primary" plain`，与同排输入框 32px 对齐 |
| 弹窗底部确认 | 默认尺寸 `type="primary"`，取消用默认 |

**不再使用 `link` 形态做行内操作**：可点区域过小（约 40×20px），不符合触控热区要求；已有 `link` 按钮的页面在改造时一并替换为 `small` 描边按钮。

---

### 3.3 列宽规范（2026-12-29 补充）

表格字号为 14px 后，列宽必须按「内容实测宽度 + 16px 单元格内边距」给足，不能沿用旧的窄宽度。统一规则：

| 列类型 | 写法 | 建议宽度 |
|---|---|---|
| 勾选列 | `width` | 42 |
| 单号 / 编号（如 `LY20261227008`） | 固定 `width` | 125–140 |
| 日期时间（`YYYY-MM-DD HH:MM:SS`） | 固定 `width` | 165（日期 110；带逾期标签 180） |
| 姓名（含 4–5 字） | 固定 `width` + `show-overflow-tooltip` | 80–90 |
| 状态标签 | 固定 `width` | 78–92 |
| 金额 / 数值 | 固定 `width` | 80–95 |
| 操作列 | 固定 `width="fixed=right"`，按 §3.2 按钮实宽 + 16px 内边距 | 125–250 |
| 文本列（名称 / 标题 / 说明 / 原因 / 路径） | **`min-width` + `show-overflow-tooltip`** | 100–240 |

**硬规则**：

1. **每张表只让「主文本列」用 `min-width` 吸收剩余宽度**，其余列一律固定 `width` —— 否则空列会吃掉整行空间，出现「大量空白」，而主列被挤到换行。
2. **长文本列必须加 `show-overflow-tooltip`**：超长时省略号 + 悬浮显示，禁止撑高行高。
3. **操作列必须按按钮实际宽度算足**（`.row-actions` 为 `nowrap`，算窄会被裁切）；`操作` 列不参与 `min-width` 分配。
4. **窄桌面隐藏次要列**：≤1480px 用 `v-if="!bp.narrow"` 隐藏次要文本列（如部门、审批意见、采购理由、净值、申请原因、原因），保证 1440 视口下无横向滚动、无换行。
5. **禁止用 CSS `display:none` 隐藏 `el-table-column` 单元格**：会破坏 `colgroup` 与单元格的对应关系导致列错位；列显隐一律用 `v-if`。

**验收口径**（1440×900 实测）：所有表格 `scrollWidth == clientWidth`（无横向滚动）；无单元格换行（`cell.height ≤ lineHeight × 1.6`，进度条等非文本单元格除外）；`.row-actions` 无裁切；1920 视口展开全部列后同样无换行、无滚动。

---

## 4. 分页

### 4.1 现状

后台列表页统一 `page_size: 10`，无行数选择器，一页 10 条导致台账类页面翻页频繁。

### 4.2 规定

新建 `src/utils/pager.js` 集中常量，**禁止各页各写数字**：

```js
export const PAGER_DEFAULT_SIZE = 30
export const PAGER_SIZES = [30, 50, 100, 200]
export const PAGER_LAYOUT = 'total, sizes, prev, pager, next, jumper'
export const PAGER_LAYOUT_MOBILE = 'total, sizes, prev, pager, next'
```

```vue
<el-pagination
  v-model:current-page="query.page"
  v-model:page-size="query.page_size"
  :page-sizes="PAGER_SIZES"
  :total="total"
  :layout="isMobile ? PAGER_LAYOUT_MOBILE : PAGER_LAYOUT"
  @size-change="onPageSizeChange"
/>
```

**后端配套**：接口 `page_size` 默认值改 30，上限夹到 200（超出按 200 处理，不要报错）。改行数时前端把 `page` 重置为 1 再请求，否则会停在不存在的页上。

---

## 5. 表单

### 5.1 label 宽度按字数定，不写死一个值

现状多为固定 `label-width="90px"` 或 `100px`。四字标签（如「已用席位」）在 90px 下刚好，六字标签（如「供应商/来源」）会挤。

**规则**：`label-width = 字数 × 14 + 16`，四字 72px、五字 86px、六字 100px。同一表单内**取最长标签的值统一**，不要逐项不同。

### 5.2 必填与校验

- 必填字段加 `required`（或 `:rules`），**前后端都要校验**，前端校验只为体验，不能作为唯一防线。
- 数字字段用 `el-input-number` 并设 `:min`，不要用 `el-input` 让用户输入非法值。
- 日期字段用 `el-date-picker` 并设 `value-format="YYYY-MM-DD"`，与后端存储格式一致，避免前端格式化差异。

### 5.3 弹窗底部按钮

固定两个：`取消`（默认）+ 确认（`type="primary"`，文案明确如「保存」「提交申请」）。**不要用「确定」这种模糊文案**。

---

## 6. 状态与文案

### 6.1 状态映射集中管理

现状：`src/utils/status.js` 已有集中映射，**继续保持**。新增状态时必须同时更新：
1. `status.js` 的文案与 tag 类型映射
2. 后端对应常量（如 `DEVICE_STATUS`）

禁止在 `.vue` 模板里内联写状态判断与颜色映射（如 `:type="row.status==='in_use'?'success':'info'"`）。

### 6.2 空状态

列表无数据用 `el-empty`，描述文案要**指导下一步**，不要只写「暂无数据」。

现状问题：现有 5 处空状态基本都是「暂无公告」「暂无附件」「暂无可领用的耗材」这类，用户看不出该做什么。

| 场景 | 文案 |
|---|---|
| 列表为空且用户有权限新增 | 「还没有资产，点右上角「新增」开始登记」 |
| 列表为空因筛选 | 「没有符合条件的记录，试试清空筛选条件」 |
| 无权限 | 「当前岗位无此模块权限，请联系管理员」 |
| 员工端名下无资产（现状已达标） | 「您名下暂无资产，可前往「资产查询」申请领用」 |

### 6.3 危险操作确认

删除、报废、批量修改等不可逆操作必须二次确认，并在确认框里**说明后果**：

```js
await ElMessageBox.confirm(
  `确认删除资产「${row.name}」？删除后无法恢复，关联的流转记录也会一并删除。`,
  '删除确认',
  { type: 'warning', confirmButtonText: '确认删除' }
)
```

不要只写「确认删除吗？」——用户看不出删掉什么、后果是什么。

---

## 7. 反馈与加载

| 场景 | 做法 |
|---|---|
| 表格/列表加载 | `v-loading` 绑在表格上，不要整页遮罩 |
| 提交按钮 | `:loading` 绑在按钮上，防重复提交 |
| 成功 | `ElMessage.success`，简短说明结果（含数量，如「已导入 21 台」） |
| 失败 | `ElMessage.error`，**显示后端返回的 detail**，不要吞掉或统一写「操作失败」 |
| 长任务（导入/导出） | 按钮 `:loading` + 完成后提示条数，不要用全屏 loading |

**错误文案规则**：后端返回的错误信息是给用户看的，直接展示；只有技术异常（500）才用通用文案。

---

## 8. 响应式

### 8.1 断点

使用 `composables/useBreakpoint.js` 暴露的响应式 `bp`：

- `bp.mobile`：`max-width: 768px`（与 EP 移动端断点一致），用于移动端适配块与次要列隐藏
- `bp.narrow`：`max-width: 1480px`，窄桌面（1440 等）隐藏次要列，避免多列表格挤压换行或横向滚动

表格列显隐必须写 `v-if="!bp.mobile"` / `v-if="!bp.narrow"`，**不要**用 CSS `display:none` 隐藏列（会导致 `colgroup` 错位）。

### 8.2 移动端必做项

| 项 | 要求 |
|---|---|
| 弹窗 | `max-width: calc(100vw - 24px)`，不要横向溢出 |
| 筛选栏 | `flex-wrap: wrap`，输入框不被压成单字宽 |
| 表格次要列 | `v-if="!bp.mobile"` 隐藏（如 SN、备注、邮箱、最后登录） |
| 分页 | 去掉 jumper，居中 |
| 触控热区 | 行内按钮高度 ≥ 28px（`size="small"` 满足） |

### 8.3 员工端（portal）

员工端以手机为主，需额外注意：
- 卡片列表优于表格（`MyAssets.vue` 已是卡片，保持）
- 底部主操作按钮固定可见（提交申请、签收）
- 扫码入口用大按钮

---

## 9. 代码组织

### 9.1 目录约定

```
src/
  styles/
    tokens.css       # 设计 token（新增）
    styles.css       # 全局类：page-card / toolbar / row-actions / 移动端
  composables/
    useBreakpoint.js # 响应式断点 bp.mobile / bp.narrow（列显隐用 v-if）
  utils/
    status.js        # 状态映射（已有）
    pager.js         # 分页常量（新增）
  components/        # 跨页面复用组件（MsgBell / ProfileDialog / QrScanner）
  views/
    admin/           # 资产管理员
    system/          # 系统管理员
    portal/          # 员工端
```

### 9.2 scoped 样式

- 页面私有样式放 `<style scoped>`，**不要**为了省事写全局类。
- 出现在 **3 个以上页面**的类名（如 `.row-actions`）必须提到全局 `styles.css`，不要在各自 scoped 里重复定义。
  - 现状：`.muted` 已在全局 `styles.css` 定义且各页无重复，**这条已达标**，新增公共类照此办理。
- `:deep()` 只用于穿透 EP 组件内部结构，不得用于规避 scoped。

### 9.3 组件抽取阈值

同一段模板在 **3 处以上**出现，抽成 `components/` 下的组件。常见候选：
- 状态 tag（`<el-tag :type="statusTag(row.status)">{{ statusText(row.status) }}</el-tag>`）→ `StatusTag.vue`
- 统计卡片行 → `StatCards.vue`
- 分页（带 sizes）→ `TablePager.vue`

---

## 10. 存量改造优先级

按「改动小、收益大」排序，建议分三批：

### 批次一（P0，纯样式，无逻辑风险）

1. 新增 `styles/tokens.css` 并在 `main.js` 引入
2. `styles.css` 追加 `.row-actions` 与 `.dlg-sm/md/lg` 三档宽度类
3. 新增 `utils/pager.js` 分页常量

### 批次二（P1，逐页替换）

4. 弹窗宽度：8 种 → 三档（按 §2.4 清单，注意横向排列内容升 720）
5. 操作列：包 `.row-actions`、`link` → `small` 描边、状态类按钮改 `:disabled` + tooltip
6. 分页：接 `pager.js` 常量，后端默认 30

### 批次三（P2，体验优化）

7. 空状态文案按 §6.2 改写（现有 5 处多为「暂无 XX」，缺指导）
8. 抽 `StatusTag.vue` / `TablePager.vue` 组件，消除页面内重复模板
9. 统计卡片行抽 `StatCards.vue`

> `.muted` 等公共类已在全局定义且无重复，无需处理。

---

## 11. 验收方式

样式改动**必须实测**，不能凭代码推断：

| 项 | 怎么验 |
|---|---|
| 弹窗宽度 | 打开每个弹窗，读 `getBoundingClientRect().width`，确认落在 480/560/720 |
| 操作列不换行 | 量按钮宽之和 + gap + 16px 内边距 ≤ 列宽；1440px 下无换行、无裁切 |
| 表格不横向滚动 | 读容器 `clientWidth` 与 `scrollWidth`，两者相等（1440px 与 1920px） |
| 列宽不换行 | 1440px 与 1920px 下逐单元格比对 `cell.height ≤ lineHeight × 1.6`，无换行 |
| 按钮不错位 | 量同一行各按钮的 `top` 值，应唯一（差 1px 属亚像素，用行高交叉确认） |
| 移动端 | 768px 下弹窗不溢出、筛选栏折行、次要列隐藏 |

**禁止**用 `element.click()` 或构造事件自证交互通过 —— 交互类改动要真实鼠标点击验证。

---

## 12. 与 YiDesk 保持一致的项（跨系统统一）

以下约定两套系统相同，便于运维在两套系统间切换时不用重新适应：

| 项 | 统一值 |
|---|---|
| 按钮形态 | 行内：查看 `small primary plain` / 编辑 `small` / 删除 `small danger plain` |
| 操作列 | 统一 `.row-actions`，靠右，gap 4px |
| 弹窗宽度 | 480 / 560 / 720 三档 |
| 分页 | 默认 30，可选 30/50/100/200 |
| 状态 tag | `effect="plain"`，按语义分层（success 正常 / warning 待处理 / danger 异常 / info 已归档） |
| 说明文字 | `.muted` 统一 12px `#909399` |
| 断点 | 768px |
| 错误提示 | 直接展示后端 detail |

**不要求统一的项**（各自技术栈差异，属合理差异）：
- 主色：AMS 用 EP 默认 `#409eff`，YiDesk 用 `#2f6fed` —— 保持各自品牌色，不做统一
- 布局框架：AMS 用 `el-container` + 侧栏，YiDesk 用自定义 sidebar —— 不统一
- 图表库配色：各自主题

---

## 附录：常见反例对照

| 反例 | 问题 | 正确写法 |
|---|---|---|
| `<el-button link>删除</el-button>` | 可点区域过小 | `<el-button size="small" type="danger" plain>删除</el-button>` |
| `<el-button v-if="row.status!=='报废'">报废</el-button>` | 按钮位置随状态跳变 | `:disabled="row.status==='报废'"` + tooltip 说明原因 |
| `<el-table-column label="操作" width="230">` 直接平铺按钮 | 间距不可控、易换行 | 包 `.row-actions` 并核算列宽 |
| `width="520px"` | 无意义中间档 | `class="dlg-md"` 或 `dlg-lg` |
| `color: #909399` 硬编码 | 无法统一调整 | `var(--ams-text-3)` |
| `ElMessage.error('操作失败')` | 用户不知道错在哪 | `ElMessage.error(e.response?.data?.error || '操作失败')` |
| `<el-tag :type="row.status==='in_use'?'success':'info'">` | 映射散落各处 | 用 `status.js` 集中映射 |
| 整页 `v-loading` | 加载时无法操作其他区域 | 绑在表格/卡片上 |
