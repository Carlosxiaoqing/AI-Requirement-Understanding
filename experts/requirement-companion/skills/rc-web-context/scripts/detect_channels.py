#!/usr/bin/env python3
"""Select one next action from host observations. No browser or network access."""

import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path

CACHE_NAME = "channels.json"
TTL_SECONDS = 300
SCOPES = ("session", "site", "task", "connection")
READ_STATES = {"full": "已读", "partial": "部分已读", "unread": "未读",
               "unknown": "未确认", "absent": "确认无此项", "na": "不适用"}
IMPACT = {"sufficient": "可以按已核实的要求拆分。",
          "minor": "标注非关键缺口，继续推进。",
          "critical": "先补齐关键依据，仅列不受影响的步骤。",
          "conflict": "先核实冲突，暂缓受影响的决定。",
          "unknown": "先判断缺失信息是否影响目标或验收条件。"}


def count(value, name):
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a nonnegative integer")
    return value


def validate_fields(data, flags, others=()):
    if not isinstance(data, dict) or data.keys() - set(flags) - set(others):
        raise ValueError("Expected a JSON object with documented fields only")
    for key in flags:
        if key in data and type(data[key]) is not bool:
            raise ValueError(f"{key} must be a JSON boolean")


def coverage_report(data):
    """Summarize verified readings. An unknown attachment total is not zero."""
    validate_fields(data, (), ("body", "status", "discussion", "attachments_total",
                               "attachments_read", "impact"))
    fields = []
    for key, label in (("body", "正文"), ("status", "状态"), ("discussion", "讨论")):
        state = data.get(key, "unknown")
        if state not in READ_STATES:
            raise ValueError("Invalid reading status")
        fields.append(label + READ_STATES[state])
    total = data.get("attachments_total")
    read = count(data.get("attachments_read", 0), "attachments_read")
    if total is None:
        attachments = f"附件已读 {read} 个，总数未确认"
    elif read > count(total, "attachments_total"):
        raise ValueError("Read attachment count exceeds total")
    elif total == 0:
        attachments = "已确认无附件"
    else:
        attachments = f"附件已读 {read}/{total}，未读 {total - read} 个"
    impact = data.get("impact", "unknown")
    if impact not in IMPACT:
        raise ValueError("Invalid impact")
    if data.get("body") in ("unread", "unknown", None) and impact == "sufficient":
        impact = "unknown"
    return {"summary": "，".join(fields + [attachments]), "impact": impact,
            "action": IMPACT[impact]}


def classify(observation):
    """One step only. The caller supplies fresh evidence after each action."""
    o = observation
    validate_fields(o, ("browser_use_available", "has_target_url", "large_payload",
                        "webmcp_requested", "access_denied", "login_required",
                        "current_page_only", "browser_failed"),
                    ("shared_target_page", "page_read_quality", "webmcp", "coverage"))
    shared = o.get("shared_target_page", {})
    validate_fields(shared, ("visible", "target_matches"))
    web = o.get("webmcp", {})
    validate_fields(web, ("connector_enabled", "authorized", "profile_isolated",
                          "target_matches", "read_tool_available", "safe_to_reload",
                          "unsaved_changes", "page_ready"),
                    ("visible_foreign_tabs", "tools_listed", "site_retry"))
    for key in ("visible_foreign_tabs", "tools_listed", "site_retry"):
        if key in web:
            count(web[key], key)
    if "coverage" in o and not isinstance(o["coverage"], dict):
        raise ValueError("Invalid coverage")
    quality = o.get("page_read_quality", "unread")
    if quality not in ("unread", "ok", "unknown", "missing", "conflict", "complex"):
        raise ValueError("Invalid page_read_quality")

    refused = []
    if web.get("connector_enabled"):
        if web.get("visible_foreign_tabs", 0) > 0:
            refused.append("已发现超出授权范围的页面，停止使用该连接器")
        elif web.get("profile_isolated") is False:
            refused.append("连接器非隔离")
        elif not web.get("profile_isolated"):
            refused.append("无法确认本次连接已隔离")
        if not web.get("authorized"):
            refused.append("未确认独立窗口已获本次任务授权")

    def result(channel, reason, step):
        return {"channel": channel, "reason": reason, "next_step": step,
                "refused": refused, "gaps": [reason] if channel == "ask_user" else []}

    if o.get("access_denied"):
        return result("ask_user", "授权被拒绝或无访问权限", "停止网页操作，使用已提供材料")
    if o.get("login_required"):
        return result("ask_user", "当前页要求登录", "请在对应窗口登录后继续")

    browser = o.get("browser_use_available") and not o.get("browser_failed")
    match = shared.get("visible") and shared.get("target_matches")
    link = o.get("has_target_url") and not o.get("current_page_only")
    requested = o.get("webmcp_requested")
    needs_more = (
        requested or quality in ("missing", "conflict", "complex") or o.get("large_payload")
        or o.get("coverage", {}).get("impact") in ("critical", "conflict")
    )
    if quality != "unread" and not needs_more:
        return result("report", "普通读取已结束", "说明覆盖范围，核对缺口影响")
    if browser and quality == "unread" and (not requested or o.get("current_page_only")):
        if match:
            return result("browser_use_shared", "已共享且目标匹配", "读取已共享目标页")
        if link:
            return result("browser_use_open", "有明确的详情链接", "打开并核对目标再读取")

    if o.get("current_page_only"):
        return result("ask_user", "只允许查看原页面", "请共享该页或提供缺少的内容")
    if web.get("connector_enabled") and not refused and (needs_more or not browser):
        if not web.get("target_matches"):
            if link and "target_matches" not in web:
                return result("webmcp_open", "独立窗口尚未定位目标", "仅打开指定链接，核对实际页面")
            return result("ask_user", "独立窗口目标未确认或不匹配", "确认目标，不操作其他页面")
        if "tools_listed" not in web:
            return result("discover", "尚未取得当前页工具列表", "等待页面就绪后发现目标页工具")
        if web["tools_listed"] == 0:
            attempt = web.get("site_retry", 0)
            if attempt == 0:
                return result("retry_discovery", "暂未发现工具", "等待加载后在原页重新发现一次")
            if (attempt == 1 and web.get("page_ready") and web.get("safe_to_reload")
                    and web.get("unsaved_changes") is False):
                return result("retry_reload", "已确认刷新安全", "仅刷新一次，复核目标后重新发现")
            return result("fallback", "当前页暂未发现工具", "停止重试，沿用已读内容或安全的普通读取")
        if web.get("read_tool_available"):
            return result("webmcp_window", "目标页有适用的查询工具", "仅调用已核实用途和参数的读取工具")
        return result("fallback", "未确认有适用的查询工具", "使用普通读取或说明缺口")
    if requested:
        return result("fallback", "无法安全执行指定的 WebMCP 读取", "说明限制，不声称调用成功")
    if quality != "unread":
        return result("report", "保留已取得的内容", "报告覆盖范围和未能核实的内容")
    if browser:
        return result("ask_user", "缺少匹配目标", "请共享目标页或给出任务链接")
    return result("ask_user", "浏览器操作不可用", "按首次连接指引处理，或接收截图及文字")


def cache_key(scope):
    if not isinstance(scope, dict) or set(scope) != set(SCOPES):
        raise ValueError("Cache requires session, site, task and connection identifiers")
    ids = [scope[k] for k in SCOPES]
    if not all(isinstance(i, str) and i.strip() for i in ids):
        raise ValueError("Missing cache identifier")
    return hashlib.sha256(json.dumps(ids).encode()).hexdigest()


def save_hint(path, hint):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as f:
        temp = Path(f.name)
        json.dump(hint, f)
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def decide(observation, cache_dir=None, reuse=False, *, scope=None):
    """Only cache a short-lived discovery hint, never an authorization or decision."""
    decision = classify(observation)
    if "coverage" in observation:
        decision["coverage"] = coverage_report(observation["coverage"])
    if cache_dir is None:
        return decision
    path = Path(cache_dir) / CACHE_NAME
    key = cache_key(scope)
    now = int(time.time())
    web = observation.get("webmcp", {})
    usable = (web.get("connector_enabled") and not decision["refused"]
              and not observation.get("access_denied") and not observation.get("login_required")
              and web.get("target_matches") is not False)
    if not usable:
        path.unlink(missing_ok=True)
    elif web.get("target_matches") and "tools_listed" in web:
        save_hint(path, {"key": key, "time": now, "tools_seen": web["tools_listed"] > 0,
                         "exhausted": web["tools_listed"] == 0 and decision["channel"] == "fallback"})
    elif reuse:
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
            if (isinstance(old, dict) and old.get("key") == key
                    and type(old.get("time")) is int and 0 <= now - old["time"] < TTL_SECONDS
                    and type(old.get("tools_seen")) is bool):
                decision["previously_seen_tools"] = old["tools_seen"]
                if (decision["channel"] == "discover" and old.get("exhausted") is True
                        and not old["tools_seen"] and not observation.get("webmcp_requested")):
                    decision.update(channel="fallback", reason="同一目标近期已完成重试",
                                    next_step="沿用普通读取，连接或页面变化后重新判断")
        except (OSError, ValueError):
            pass
    return decision


def selftest():
    browser = {"browser_use_available": True, "has_target_url": True}
    web = {"connector_enabled": True, "authorized": True, "profile_isolated": True,
           "target_matches": True, "tools_listed": 1, "read_tool_available": True}
    cases = [
        ({**browser, "webmcp": {**web, "visible_foreign_tabs": 34}}, "browser_use_open"),
        ({**browser, "shared_target_page": {"visible": True, "target_matches": True}}, "browser_use_shared"),
        (browser, "browser_use_open"),
        ({**browser, "page_read_quality": "ok", "webmcp": web}, "report"),
        ({"webmcp": {**web, "tools_listed": 0}}, "retry_discovery"),
        ({}, "ask_user"),
        ({**browser, "page_read_quality": "missing", "webmcp": web}, "webmcp_window"),
        ({"webmcp": {**web, "tools_listed": 0, "site_retry": 1, "page_ready": True,
                     "safe_to_reload": True, "unsaved_changes": False}}, "retry_reload"),
    ]
    failed = [i for i, (data, expected) in enumerate(cases, 1)
              if decide(data)["channel"] != expected]
    print(json.dumps({"cases": len(cases), "failed_cases": failed}))
    return int(bool(failed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="observation JSON or - for stdin")
    parser.add_argument("--cache", type=Path, help="private case directory")
    parser.add_argument("--reuse", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest or len(sys.argv) == 1:
        return selftest()
    if not args.input:
        parser.error("Specify --input PATH or --input -")
    try:
        data = json.loads(sys.stdin.read() if str(args.input) == "-" else args.input.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object")
        scope = data.pop("scope", None)
        print(json.dumps(decide(data, args.cache, args.reuse, scope=scope), ensure_ascii=False))
    except (ValueError, OSError, TypeError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
