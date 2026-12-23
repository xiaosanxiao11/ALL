---
name: aal-propose
description: 通过 AAL 工作台的只读快照与变更提案接口，为建筑方案文本编排（页规格／大纲）提交结构化修改提案；不改正式文件、不直接调编辑接口。
whenToUse: 用户希望调整 AAL 项目的页规格、页型、页序、块网格或大纲标题时；或需要查看 AAL 当前修订号与页面摘要时。
---

# AAL 变更提案协作

## 边界

- **只读快照＋写提案**，不直接改 `inputs\`、`outputs\` 下的正式文件。
- **不直接调编辑接口**（`/api/spec/*`、`/api/outline`）：那是人审批后才走的通道。
- **不调用 InDesign**、不触发出件与校验。
- 正文与数据来自项目输入；提案可改文字，不生成正文、不补造数据。
- 提案须经**人工审批**才生效；本 skill 不提供自动批准。

## 工作台地址

默认 `http://127.0.0.1:8770`（运行中的 AAL 工作台）。若连不上，先让用户启动工作台，不要另起服务。

## 流程

1. **取快照**：`GET /api/snapshot`。拿到 `revision`（页规格修订号）、`spec.sheets`（页 id／节／页型／块数／块角色）、`outline.chapters`（章节目录）、`files` 三处哈希。记住 `revision`，它就是提案的 `base_revision`。
2. **写提案**：构造一份提案对象，用 `POST /api/proposal` 提交。只写 `<workdir>\提案\提案-<id>.json`，不碰其他文件。
3. **交人审批**：把提案 id、目标对象、改动前后与理由交给用户；由用户在工作台或调用 `POST /api/proposal/decide` 决定。
4. **读结果**：`GET /api/proposal/list` 或 `POST /api/proposal/get {"id": ...}` 看状态。批准后提案里带 `applied` 与 `revision_after`。

## 提案格式

```json
{
  "schema_version": 1,
  "id": "20261218-a1b2c3d4",
  "author": "dsh-agent",
  "created_at": "2026-12-18T15:20:00+0800",
  "base_revision": 3,
  "reason": "第二节标题与大纲不一致",
  "ops": [
    {"action": "spec/text", "payload": {"page": "B-01", "block": 0, "item": 1, "text": "新标题"}}
  ],
  "status": "pending"
}
```

- `id` 只允许字母、数字、点、下划线、连接号，不超过 64 位；建议 `日期-随机`。
- `base_revision` 必须等于取快照时的 `revision`，否则审批时会被判过期。
- `status` 固定写 `pending`。

### 动作白名单（`ops[].action`）

| 动作 | 必填 payload 字段 | 说明 |
| :-- | :-- | :-- |
| `spec/block` | `page`、`block` | 另给 `col`／`span`／`row`／`rows` 至少一项；figure 不支持 row／rows |
| `spec/text` | `page`、`block`、`text` | 改块文字；有 `items` 的块须给 `item` 下标 |
| `spec/page` | `page`、`action` | `action`＝`duplicate`／`remove`／`move`（move 另需 `direction`） |
| `spec/page_type` | `page`、`page_type` | `A`（三段式）↔`B`（图文分栏） |
| `spec/split` | `page`、`at_row` | 按行号把一页拆成两页 |
| `spec/merge` | `page`、`with_page` | 仅相邻同节可并 |
| `spec/drag` | `page`、`block`、`x`、`y` | 位置与尺寸；越界自动夹紧 |
| `spec/section` | `page` | 另给 `section_id` 或 `section`，二者并存时须一致 |
| `outline` | `action` | `rename_chapter`／`rename_section`／`move_chapter`／`move_section` |

### 被禁止的动作（提交即拒，勿尝试）

`/api/spec`（整份覆盖）、`/api/context`（切项目）、`/api/projects/create`（建档）、`/api/build`（出件）、`/api/verify`（校验）、`/api/notes`（整份覆盖批注）、`/api/spec/reset`（丢弃副本）。这些须由人在工作台里做。

## 常见失败

| 现象 | 含义 | 处置 |
| :-- | :-- | :-- |
| 400「动作被禁止」 | 用了白名单外的动作 | 改用白名单动作，或交给人在工作台操作 |
| 400「动作不在白名单」 | 动作名写错或不存在 | 对照上表 |
| 400「缺字段」 | payload 少必填项 | 补齐后重新提交 |
| 409「提案已过期」 | 取快照后项目被改过，`base_revision` 已旧 | 重新取快照，按新 `revision` 重写提案；原提案标 `stale` 作废 |
| 400「已是 approved／rejected／stale 状态」 | 已决提案不能再动 | 重建一份新提案 |

## 不要做的事

- 不要在没有用户批准时声称提案已生效；只有审批通过才有写回。
- 不要用 `/api/spec` 等被禁接口绕过提案。
- 不要把 `revision` 写死；每次取快照都重新读。
