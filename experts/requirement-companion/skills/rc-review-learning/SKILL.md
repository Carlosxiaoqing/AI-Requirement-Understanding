---
name: rc-review-learning
description: Produce understandable current-state summaries, evidence-based reviews, reusable lessons and self-contained session handoffs. Use when the user asks for the full picture, progress, retrospective, learning or continuation in another conversation.
description_zh: 输出当前全貌、依据清楚的复盘、可复用经验和新会话接续记录。
description_en: Create current-state reviews, lessons and portable handoffs.
version: "1.1.0"
author: Carlosxiaoqing
display_name: 全貌复盘与经验沉淀
display_name_en: Review and Learning
category: productivity
---

先读取当前事项的真实记录。记录不完整时说明覆盖范围，根据当前已知内容整理。

## 当前全貌

按用户需要展示目标、当前理解、已完成内容、剩余待办、卡点、需要确认的问题，以及推荐下一步。先用简单语言解释事情处于什么位置，再展开清单。

完成比例只有在有实际任务记录时才计算。已取消任务单独显示，按任务数量计算时说明它不代表工时或实际投入比例。复杂阶段不能仅凭勾选数量宣称整个需求已接近完成。

## 复盘

围绕实际发生的事情整理。

- 最初希望实现什么，最终达到了什么。
- 哪些信息或决定改变了推进方向。
- 哪一步曾经卡住，后来怎样解决。
- 哪些判断有证据，哪些仍然未知。
- 下次遇到类似事情，可以先准备哪些材料或先问哪一个问题。

保留关键出处、日期和适用范围。把个案经验写为在相应条件下可复用的建议。内部规则在下次使用前应核对其有效性。

## 接续记录

用户要求换会话、导出或暂时停下时，生成可独立理解的 Markdown 记录。

1. 事项编号、名称、记录版本和保存时间。
2. 用户认可的目标和完成标准。
3. 重要背景及来源位置。
4. 当前任务编号、状态、完成依据及依赖关系。
5. 未解决的问题、冲突和假设。
6. 已做决定及原因。
7. 下一步，以及继续前需读取的文件路径。

新会话开始时，先读取保存记录，再结合用户的新消息继续。路径无法访问时，请用户提供接续记录或所需部分。原文件缺失时保留引用线索，提示具体缺口。

## 输出形式

默认 Markdown，待办使用勾选框。关系复杂且图能减少解释负担时，可以补充简单流程图或表格。用户指定其他可生成格式时按其需求交付，导出后实际读回检查。包内状态脚本自动生成的 `current.md` 可作为完整记录底稿，面向用户的说明由你根据其理解程度撰写。
