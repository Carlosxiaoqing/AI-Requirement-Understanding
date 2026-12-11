#!/usr/bin/env python3
"""Persist case records and derive readable checklists using the standard library."""

import argparse
import copy
import hashlib
import json
import os
import sys
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path


SECTIONS = ("sources", "facts", "questions", "tasks", "decisions")
STATUSES = {"todo", "doing", "waiting", "blocked", "done", "canceled"}
LABELS = {
    "todo": "待开始", "doing": "进行中", "waiting": "等待反馈",
    "blocked": "受阻", "done": "已完成", "canceled": "已取消",
}
FACT_LABELS = {
    "confirmed": "已确认", "user_reported": "用户转述", "inferred": "推测",
    "unverified": "待确认", "disputed": "存在冲突",
}


def now():
    return datetime.now(timezone.utc).isoformat()


def require_text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} 需要非空文字")


def require_strings(value, field):
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError(f"{field} 需要字符串列表")


def atomic_write(path, text):
    descriptor, temporary = tempfile.mkstemp(prefix=".write-", dir=str(path.parent))
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


@contextmanager
def writer_lock(directory):
    lock = directory / ".state.lock"
    try:
        descriptor = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as error:
        raise ValueError("事项正在写入或有残留锁，请先确认写入进程状态再恢复") from error
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(json.dumps({"pid": os.getpid(), "created_at": now()}))
        yield
    finally:
        lock.unlink()


def serialize(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def load(directory):
    state = json.loads((directory / "state.json").read_text(encoding="utf-8"))
    if state.get("schema_version") != 1:
        raise ValueError("记录格式版本不支持，需要保留原记录并进行兼容迁移")
    validate(state)
    return state


def validate(state):
    if type(state.get("revision")) is not int or state["revision"] < 0:
        raise ValueError("记录版本需要非负整数")
    require_text(state.get("case_id"), "case_id")
    if not isinstance(state.get("notes", ""), str):
        raise ValueError("notes 需要文字")
    if not isinstance(state.get("events"), list):
        raise ValueError("events 需要列表")
    for event in state["events"]:
        if not isinstance(event, dict):
            raise ValueError("events 项目需要对象")
        for key in ("event_id", "fingerprint", "summary", "at"):
            require_text(event.get(key), f"event.{key}")
        if type(event.get("revision")) is not int:
            raise ValueError("event.revision 需要整数")
    require_text(state.get("title"), "title")
    goal = state.get("goal", {})
    require_text(goal.get("text"), "goal.text")
    if goal.get("status") not in {"draft", "confirmed"}:
        raise ValueError("goal.status 需要 draft 或 confirmed")
    if goal["status"] == "confirmed":
        require_text(goal.get("confirmation_note"), "goal.confirmation_note")
    require_strings(goal.get("success_criteria", []), "goal.success_criteria")
    for section in SECTIONS:
        if not isinstance(state.get(section), list):
            raise ValueError(f"{section} 需要列表")
        identifiers = set()
        for item in state[section]:
            if not isinstance(item, dict):
                raise ValueError(f"{section} 的项目需要对象")
            require_text(item.get("id"), f"{section}.id")
            if item["id"] in identifiers:
                raise ValueError(f"{section} 出现重复编号 {item['id']}")
            identifiers.add(item["id"])
            if "source_refs" in item:
                require_strings(item["source_refs"], f"{section}.source_refs")
    for source in state["sources"]:
        require_text(source.get("name"), "source.name")
        if source.get("reading_status", "unread") not in {"unread", "partial", "read", "failed"}:
            raise ValueError("source.reading_status 不受支持")
    for fact in state["facts"]:
        require_text(fact.get("text"), "fact.text")
        if fact.get("kind") not in FACT_LABELS:
            raise ValueError("fact.kind 不受支持")
    for question in state["questions"]:
        require_text(question.get("text"), "question.text")
        if question.get("status", "open") not in {"open", "answered", "deferred"}:
            raise ValueError("question.status 不受支持")
        if question.get("status") == "answered":
            require_text(question.get("answer"), "question.answer")
    for decision in state["decisions"]:
        require_text(decision.get("text"), "decision.text")
    tasks = {task["id"]: task for task in state["tasks"]}
    for task in tasks.values():
        require_text(task.get("title"), "task.title")
        require_text(task.get("acceptance"), "task.acceptance")
        if task.get("status") not in STATUSES:
            raise ValueError(f"任务 {task['id']} 的状态不受支持")
        require_strings(task.get("depends_on", []), "task.depends_on")
        for dependency in task.get("depends_on", []):
            if dependency not in tasks:
                raise ValueError(f"任务 {task['id']} 引用了不存在的前置项 {dependency}")
        if task["status"] == "done":
            require_text(task.get("completion_note"), "task.completion_note")
            if any(tasks[d]["status"] != "done" for d in task.get("depends_on", [])):
                raise ValueError(f"任务 {task['id']} 的前置项尚未完成，需要核对依赖关系或实际状态")
    visited, visiting = set(), set()

    def visit(identifier):
        if identifier in visiting:
            raise ValueError("任务依赖存在循环，需要重新核对步骤")
        if identifier in visited:
            return
        visiting.add(identifier)
        for dependency in tasks[identifier].get("depends_on", []):
            visit(dependency)
        visiting.remove(identifier)
        visited.add(identifier)

    for identifier in tasks:
        visit(identifier)


def one_line(value):
    return " ".join(str(value).splitlines())


def display_time(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed.astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")


def render(state):
    goal = state["goal"]
    lines = [
        f"# {one_line(state['title'])}", "",
        f"事项编号 {state['case_id']} · 记录版本 {state['revision']}", "",
        f"更新时间 {display_time(state['updated_at'])}（北京时间，UTC+8）", "",
        "## 目标与完成标准", "",
        goal["text"], "",
        "目标状态 " + ("已确认" if goal["status"] == "confirmed" else "待确认"), "",
    ]
    for criterion in goal.get("success_criteria", []):
        lines.append(f"- {one_line(criterion)}")
    lines.extend(["", "## 当前待办", ""])
    if not state["tasks"]:
        lines.extend(["当前尚未建立任务。", ""])
    tasks = {task["id"]: task for task in state["tasks"]}
    for task in state["tasks"]:
        checkbox = "x" if task["status"] == "done" else " "
        lines.append(f"- [{checkbox}] {one_line(task['id'])} {one_line(task['title'])}（{LABELS[task['status']]}）")
        lines.append(f"  完成条件 {one_line(task['acceptance'])}")
        for key, label in (("why", "目的"), ("owner", "负责人"), ("due", "时间"), ("notes", "补充"), ("completion_note", "完成依据")):
            if task.get(key):
                lines.append(f"  {label} {one_line(task[key])}")
        if task.get("depends_on"):
            lines.append("  前置事项 " + "、".join(task["depends_on"]))
        if task.get("source_refs"):
            lines.append("  依据 " + "、".join(task["source_refs"]))
        lines.append("")
    available = [
        task for task in state["tasks"]
        if task["status"] in {"todo", "doing"}
        and all(tasks[d]["status"] == "done" for d in task.get("depends_on", []))
    ]
    lines.extend(["## 具备前置条件的事项", ""])
    if available:
        lines.extend(f"- {one_line(t['id'])} {one_line(t['title'])}" for t in available)
    else:
        lines.append("当前没有可自动判定具备前置条件的待开始或进行中事项，需要结合等待项、阻塞与未决问题判断下一步。")
    lines.extend(["", "## 背景与依据", ""])
    for fact in state["facts"]:
        lines.append(f"- {one_line(fact['id'])}（{FACT_LABELS[fact['kind']]}）{one_line(fact['text'])}")
        if fact.get("source_refs"):
            lines.append("  依据 " + "、".join(fact["source_refs"]))
    lines.extend(["", "## 材料及阅读覆盖", ""])
    for source in state["sources"]:
        lines.append(f"- {one_line(source['id'])} {one_line(source['name'])}")
        reading_labels = {"unread": "尚未阅读", "partial": "已读部分内容", "read": "已读所述范围", "failed": "读取失败"}
        for key, label in (
            ("location", "位置"),
            ("url", "网页来源"),
            ("tool_name", "读取工具"),
            ("observed_at", "读取时间"),
            ("reading_status", "阅读状态"),
            ("coverage", "覆盖范围"),
            ("notes", "补充"),
        ):
            if source.get(key):
                value = reading_labels[source[key]] if key == "reading_status" else source[key]
                lines.append(f"  {label} {one_line(value)}")
    lines.extend(["", "## 尚需确认", ""])
    for question in state["questions"]:
        answered = question.get("status") == "answered"
        lines.append(f"- [{'x' if answered else ' '}] {one_line(question['id'])} {one_line(question['text'])}")
        if question.get("status") == "deferred":
            lines.append("  状态 暂缓确认")
        if question.get("answer"):
            lines.append("  已知答复 " + one_line(question["answer"]))
    lines.extend(["", "## 决定与理由", ""])
    for decision in state["decisions"]:
        lines.append(f"- {one_line(decision['id'])} {one_line(decision['text'])}")
        if decision.get("reason"):
            lines.append("  理由 " + one_line(decision["reason"]))
    if state.get("notes"):
        lines.extend(["", "## 补充记录", "", state["notes"]])
    lines.extend(["", "## 变更记录", ""])
    for event in state["events"]:
        lines.append(f"- v{event['revision']} · {display_time(event['at'])}（UTC+8） · {one_line(event['summary'])}")
        if event.get("goal_change"):
            lines.append("  目标变更 " + one_line(event["goal_change"]["before"]) + " → " + one_line(event["goal_change"]["after"]))
        for transition in event.get("task_changes", []):
            previous_label = LABELS.get(transition['before'], "新建")
            lines.append(f"  {transition['id']} {previous_label} → {LABELS[transition['after']]}")
    return "\n".join(lines).rstrip() + "\n"


def export(directory, state):
    atomic_write(directory / "current.md", render(state))


def initialize(directory, title, goal):
    require_text(title, "title")
    require_text(goal, "goal")
    directory.mkdir(parents=True, exist_ok=False)
    timestamp = now()
    state = {
        "schema_version": 1, "case_id": str(uuid.uuid4()), "revision": 0,
        "title": title, "goal": {"text": goal, "status": "draft", "success_criteria": []},
        "created_at": timestamp, "updated_at": timestamp,
        **{section: [] for section in SECTIONS}, "events": [], "notes": "",
    }
    with writer_lock(directory):
        atomic_write(directory / "state.json", serialize(state))
        export(directory, state)
    return state


def upsert(items, updates, section):
    if not isinstance(updates, list):
        raise ValueError(f"{section} 更新需要列表")
    positions = {item["id"]: index for index, item in enumerate(items)}
    seen = set()
    for update in updates:
        if not isinstance(update, dict):
            raise ValueError(f"{section} 更新项目需要对象")
        require_text(update.get("id"), f"{section}.id")
        identifier = update["id"]
        if identifier in seen:
            raise ValueError(f"本次更新重复编号 {identifier}")
        seen.add(identifier)
        if identifier in positions:
            items[positions[identifier]].update(update)
        else:
            positions[identifier] = len(items)
            items.append(copy.deepcopy(update))


def apply_update(directory, update):
    if not isinstance(update, dict):
        raise ValueError("更新文件需要 JSON 对象")
    allowed = {"event_id", "expected_revision", "summary", "title", "goal", "notes", *SECTIONS}
    unknown = set(update) - allowed
    if unknown:
        raise ValueError("未知更新字段 " + ", ".join(sorted(unknown)))
    require_text(update.get("event_id"), "event_id")
    require_text(update.get("summary"), "summary")
    if type(update.get("expected_revision")) is not int:
        raise ValueError("expected_revision 需要整数版本号")
    fingerprint = hashlib.sha256(json.dumps(update, ensure_ascii=False, sort_keys=True, allow_nan=False).encode("utf-8")).hexdigest()
    with writer_lock(directory):
        before = load(directory)
        for event in before["events"]:
            if event["event_id"] == update["event_id"]:
                if event["fingerprint"] != fingerprint:
                    raise ValueError("相同 event_id 对应不同更新内容，请核对后使用新事件编号")
                export(directory, before)
                return before, False
        if update["expected_revision"] != before["revision"]:
            raise ValueError(f"版本冲突，当前版本为 {before['revision']}，请重新读取并合并更新")
        state = copy.deepcopy(before)
        for key in ("title", "notes"):
            if key in update:
                state[key] = update[key]
        if "goal" in update:
            if not isinstance(update["goal"], dict):
                raise ValueError("goal 更新需要对象")
            goal_changed = update["goal"].get("text", state["goal"]["text"]) != state["goal"]["text"]
            if goal_changed:
                state["goal"] = {"text": update["goal"]["text"], "status": "draft", "success_criteria": []}
            state["goal"].update(update["goal"])
        for section in SECTIONS:
            upsert(state[section], update.get(section, []), section)
        if not isinstance(state.get("notes"), str):
            raise ValueError("notes 需要文字")
        validate(state)
        state["revision"] += 1
        state["updated_at"] = now()
        old_tasks = {task["id"]: task["status"] for task in before["tasks"]}
        event = {
            "event_id": update["event_id"], "fingerprint": fingerprint,
            "revision": state["revision"], "at": state["updated_at"],
            "summary": update["summary"], "task_changes": [],
        }
        for task in state["tasks"]:
            old = old_tasks.get(task["id"], "new")
            if old != task["status"]:
                event["task_changes"].append({"id": task["id"], "before": old, "after": task["status"], "completion_note": task.get("completion_note", "")})
        if before["goal"]["text"] != state["goal"]["text"]:
            event["goal_change"] = {"before": before["goal"]["text"], "after": state["goal"]["text"]}
        state["events"].append(event)
        atomic_write(directory / "state.json", serialize(state))
        try:
            export(directory, state)
        except OSError as error:
            raise RuntimeError(f"状态已保存为 v{state['revision']}，Markdown 导出失败，请执行 export 恢复视图。{error}") from error
    return state, True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "show", "apply", "export"):
        command = subparsers.add_parser(name)
        command.add_argument("--directory", required=True, type=Path)
        if name == "init":
            command.add_argument("--title", required=True)
            command.add_argument("--goal", required=True)
        if name == "apply":
            command.add_argument("--update", required=True, type=Path)
    args = parser.parse_args()
    directory = args.directory.resolve()
    applied = None
    if args.command == "init":
        state = initialize(directory, args.title, args.goal)
    elif args.command == "apply":
        update = json.loads(args.update.read_text(encoding="utf-8-sig"))
        state, applied = apply_update(directory, update)
    elif args.command == "export":
        with writer_lock(directory):
            state = load(directory)
            export(directory, state)
    else:
        state = load(directory)
        print(serialize(state), end="")
        return 0
    print(json.dumps({"case_id": state["case_id"], "revision": state["revision"], "applied": applied, "directory": str(directory), "view": str(directory / 'current.md')}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, RecursionError) as error:
        print(f"记录操作未全部完成 {error}", file=sys.stderr)
        sys.exit(2)
