---
name: rc-progress-tracking
description: Update stable task checkboxes from natural-language progress reports, distinguish partial completion and waiting, diagnose blockers, persist local case state and restore it across sessions. Use whenever an ongoing requirement changes or the user reports progress.
description_zh: 根据口语反馈更新待办和阻塞，保存独立事项记录并从已有记录接续。
description_en: Track conversational progress with persistent case records.
version: "1.1.0"
author: Carlosxiaoqing
display_name: 待办更新与事项接续
display_name_en: Progress Tracking
category: productivity
---

## 先理解反馈

定位当前事项和涉及的任务。用户明确说已完成某一步，且与完成标准吻合时，直接记录并勾选。只有一项相关任务时，无需额外问编号。存在多项可能时问一个最小确认问题。

“发出材料”可完成“提交材料”，并让“确认审批结果”进入等待。“差不多好了”说明进展，尚不足以判断整项完成。“昨天说做完的发现还要补签”需要重开受影响事项，并说明后续安排变化。

记录反馈的来源和时间。用户口述可用作完成依据，格式可以是“用户本轮表示已收到预算确认单”。记录实际操作结果时标明工具或文件依据。

## 状态

| 记录值 | 展示名称 | 勾选 |
| --- | --- | --- |
| todo | 待开始 | `[ ]` |
| doing | 进行中 | `[ ]` |
| waiting | 等待反馈 | `[ ]` |
| blocked | 受阻 | `[ ]` |
| done | 已完成 | `[x]` |
| canceled | 已取消 | `[ ]`，展示取消原因 |

先帮助用户解决当前卡点。推荐的下一步应符合依赖关系，优先已经具备条件的动作。没有可直接推进的动作时，给出一个具体的核实或求助步骤。

## 本地保存

使用当前工作区的 `.requirement-companion/<唯一事项编号>/` 保存每件事。插件安装目录只存专家及技能文件，用户记录放在工作区。

脚本仅需 Python 3.9 以上。命令中的路径均替换为实际绝对路径。用户只需自然表达，JSON 更新文件由专家制作。

```sh
python "<技能路径>/scripts/state.py" init --directory "<事项目录>" --title "设备采购" --goal "交齐本次采购材料"
python "<技能路径>/scripts/state.py" show --directory "<事项目录>"
python "<技能路径>/scripts/state.py" apply --directory "<事项目录>" --update "<本轮更新JSON路径>"
python "<技能路径>/scripts/state.py" export --directory "<事项目录>"
```

`init` 创建新记录，目标默认为待确认。用户已明确指示时，在更新中记录目标确认及依据。`show` 返回当前真实版本。`apply` 在互斥锁内校验版本并原子写入 `state.json`，随后导出 `current.md`。每次实际变化的版本号增加 1，事件与状态保存在同一份 JSON 中。`export` 从权威 JSON 重新生成 Markdown，用于恢复导出中断的情况。

每次更新先读真实状态，再创建以下结构的更新文件。

```json
{
  "event_id": "本轮唯一编号",
  "expected_revision": 0,
  "summary": "用户明确目标并提供退回邮件，建立材料补齐计划",
  "goal": {
    "text": "交齐本次采购材料",
    "status": "confirmed",
    "success_criteria": ["收到完整材料的收件反馈"],
    "confirmation_note": "用户本轮明确要求按此目标推进"
  },
  "sources": [
    {"id": "S001", "name": "退回邮件", "location": "用户本轮粘贴的邮件正文", "reading_status": "read", "coverage": "已读所提供正文，附件未提供"}
  ],
  "facts": [
    {"id": "F001", "text": "本次缺预算确认单", "kind": "confirmed", "source_refs": ["S001"]}
  ],
  "questions": [
    {"id": "Q001", "text": "预算单应使用哪个模板", "status": "open"}
  ],
  "tasks": [
    {"id": "T001", "title": "确认预算单模板", "acceptance": "收到本次适用模板", "why": "补齐被退回的材料", "status": "todo", "depends_on": [], "source_refs": ["S001"]}
  ]
}
```

同一编号按字段更新，不删除省略的字段。新编号新增记录，已有内容继续保留。问题解决时更新为 `answered` 并写 `answer`。来源阅读状态可以是 `unread/partial/read/failed`，保留真实覆盖范围。

完成任务的更新示例。

```json
{
  "event_id": "本轮唯一编号",
  "expected_revision": 1,
  "summary": "用户表示已收到本次预算单模板",
  "tasks": [
    {"id": "T001", "status": "done", "completion_note": "用户本轮表示已收到经办人提供的本次模板"}
  ],
  "questions": [
    {"id": "Q001", "status": "answered", "answer": "使用经办人本轮提供的模板"}
  ]
}
```

事实类别包括 `confirmed/user_reported/inferred/unverified/disputed`。前两者都需要保存实际来源描述。问题状态为 `open/answered/deferred`。目标状态为 `draft/confirmed`，确认目标需要 `confirmation_note`。

事项记录中的 `notes` 可保留阶段总结，`decisions` 可保留选择及理由。示例见包内 `examples/state-update.json`。

## 重试与恢复

- 重复提交相同 `event_id` 和内容会返回已处理结果，不重复增加版本。相同编号对应不同内容会拒绝，需要核对后使用新事件编号。
- 版本冲突时重新读取状态，结合新信息重建更新，避免覆盖别的会话修改。
- `state.json` 是权威记录，`current.md` 是导出视图。保存成功、视图导出失败时，重新执行 `export` 并读回。
- `.state.lock` 表示有写入操作。脚本拒绝并发写入。遇到异常残留锁时，先确认没有正在更新的进程，再移走残留锁并重试，保留原记录。
- 完成项需要完成说明，完成前置任务后才能完成依赖它的任务。重开前置项可能影响后续完成项，先核对相关任务并在同次更新中调整。
- 目标文本改变时重新确认方向并保留原因，检查受影响任务，避免沿用旧目标下的完成判断。

## 缺少文件工具

在当前对话中维护相同信息和勾选框。说明本轮更新已体现在对话清单，提供可复制的接续记录。宿主具备写入能力后，再将该记录落地。无需虚构外部系统同步或跨会话记忆。
