"""Decision and coverage checks for both distributed package layouts."""

import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "skills/rc-web-context"
detector = runpy.run_path(str(BASE / "scripts/detect_channels.py"))
decide = detector["decide"]
report = detector["coverage_report"]
BROWSER = dict(browser_use_available=True, has_target_url=True)
SHARED = dict(visible=True, target_matches=True)
WINDOW = dict(connector_enabled=True, profile_isolated=True, authorized=True, target_matches=True)
TOOLS = dict(WINDOW, tools_listed=13, read_tool_available=True)


class ChannelSelectionTests(unittest.TestCase):
    def test_nonisolated_or_foreign_refused_before_discovery(self):
        for update in [dict(visible_foreign_tabs=34), dict(profile_isolated=False), dict(authorized=False)]:
            web = {**TOOLS, **update}
            result = decide(dict(BROWSER, webmcp=web))
            self.assertTrue(result["refused"])
            self.assertEqual(result["channel"], "browser_use_open")
            self.assertEqual(decide({"webmcp": web})["channel"], "ask_user")

    def test_unknown_isolation_is_not_evidence_of_foreign_tabs(self):
        web = dict(TOOLS)
        del web["profile_isolated"]
        result = decide({"webmcp": web})
        self.assertIn("无法确认", result["refused"][0])
        self.assertEqual(result["channel"], "ask_user")

    def test_matching_shared_first(self):
        obs = dict(BROWSER, shared_target_page=SHARED, webmcp=TOOLS)
        self.assertEqual(decide(obs)["channel"], "browser_use_shared")
        obs.update(page_read_quality="missing")
        self.assertEqual(decide(obs)["channel"], "webmcp_window")

    def test_url_without_matching_page(self):
        obs = dict(BROWSER, shared_target_page=dict(visible=True, target_matches=False))
        self.assertEqual(decide(obs)["channel"], "browser_use_open")
        obs.update(current_page_only=True, webmcp=TOOLS)
        self.assertEqual(decide(obs)["channel"], "ask_user")

    def test_adequate_read_stops(self):
        obs = dict(BROWSER, page_read_quality="ok", webmcp=TOOLS)
        self.assertEqual(decide(obs)["channel"], "report")

    def test_independent_reasons_to_supplement(self):
        for update in (dict(page_read_quality="conflict"), dict(page_read_quality="complex"),
                       dict(page_read_quality="ok", large_payload=True), dict(webmcp_requested=True),
                       dict(page_read_quality="ok", coverage={"impact": "critical"})):
            self.assertEqual(decide(dict(BROWSER, webmcp=TOOLS, **update))["channel"], "webmcp_window")

    def test_no_target_no_navigation(self):
        web = dict(TOOLS)
        del web["target_matches"]
        self.assertEqual(decide({"webmcp": web})["channel"], "ask_user")
        self.assertEqual(decide({"webmcp": web, "has_target_url": True})["channel"], "webmcp_open")
        web.update(target_matches=False)
        self.assertEqual(decide({"webmcp": web, "has_target_url": True})["channel"], "ask_user")
        self.assertEqual(decide({})["channel"], "ask_user")

    def test_no_tool_execution_without_discovery_and_suitable_query(self):
        self.assertEqual(decide({"webmcp": WINDOW})["channel"], "discover")
        web = dict(WINDOW, tools_listed=3)
        self.assertEqual(decide({"webmcp": web})["channel"], "fallback")

    def test_empty_discovery_then_safe_reload_only_once(self):
        web = dict(WINDOW, tools_listed=0, page_ready=True, safe_to_reload=True, unsaved_changes=False)
        for attempt, expected in enumerate(("retry_discovery", "retry_reload", "fallback")):
            self.assertEqual(decide({"webmcp": dict(web, site_retry=attempt)})["channel"], expected)

    def test_unsaved_or_unknown_edit_state_never_reloads(self):
        web = dict(WINDOW, tools_listed=0, site_retry=1, page_ready=True, safe_to_reload=True)
        for data in (web, dict(web, unsaved_changes=True), dict(web, page_ready=False, unsaved_changes=False)):
            self.assertEqual(decide({"webmcp": data})["channel"], "fallback")

    def test_denial_or_login_prevents_switch(self):
        for flag in ("access_denied", "login_required"):
            obs = dict(BROWSER, webmcp=TOOLS, **{flag: True})
            self.assertEqual(decide(obs)["channel"], "ask_user")

    def test_invalid_signals_rejected(self):
        for web in (dict(profile_isolated="false"), dict(tools_listed=True), dict(site_retry=-1),
                    dict(visible_foreign_tabs="0"), dict(authorized=1), dict(url="private")):
            with self.assertRaises(ValueError):
                decide({"webmcp": {**TOOLS, **web}})

    def test_cache_never_grants_access(self):
        scope = dict(session="demo", site="private", task="task1", connection="one")
        with tempfile.TemporaryDirectory() as d:
            def run(web):
                return decide({"webmcp": web}, d, reuse=True, scope=scope)
            run(TOOLS)
            self.assertNotIn("private", (Path(d) / "channels.json").read_text())
            self.assertTrue(run(WINDOW)["previously_seen_tools"])
            self.assertEqual(run(WINDOW)["channel"], "discover")
            self.assertEqual(run(dict(TOOLS, authorized=False))["channel"], "ask_user")
            self.assertFalse((Path(d) / "channels.json").exists())
            self.assertFalse((Path(d) / "state.json").exists())

    def test_negative_cache_scoped_and_expires(self):
        scope = dict(session="demo", site="demo", task="task1", connection="one")
        with tempfile.TemporaryDirectory() as d, patch("time.time", return_value=1000) as clock:
            def run(**change):
                return decide({"webmcp": WINDOW}, d, reuse=True, scope={**scope, **change})["channel"]
            decide({"webmcp": dict(WINDOW, tools_listed=0, site_retry=2)}, d, scope=scope)
            self.assertEqual(run(), "fallback")
            for key in scope:
                self.assertEqual(run(**{key: "other"}), "discover")
            clock.return_value = 1300
            self.assertEqual(run(), "discover")
            (Path(d) / "channels.json").write_text("invalid")
            self.assertEqual(run(), "discover")

    def test_coverage_nine_unread_attachments(self):
        summary = report(dict(body="full", status="partial", discussion="full",
                              attachments_total=9, attachments_read=0, impact="critical"))
        for phrase in ("正文已读", "状态部分已读", "讨论已读", "附件已读 0/9", "未读 9 个"):
            self.assertIn(phrase, summary["summary"])
        self.assertIn("补齐", summary["action"])

    def test_unknown_attachment_counts_and_impact(self):
        self.assertIn("总数未确认", report({})["summary"])
        self.assertIn("确认无附件", report(dict(attachments_total=0))["summary"])
        self.assertEqual(report(dict(impact="sufficient"))["impact"], "unknown")
        self.assertIn("暂缓", report(dict(impact="conflict"))["action"])
        with self.assertRaises(ValueError):
            report(dict(attachments_total=1, attachments_read=2))

    def test_agent_and_workflow_integration(self):
        text = (ROOT / "skills/rc-web-context/SKILL.md").read_text(encoding="utf-8")
        for token in ("## 选择读取通道", "非隔离", "覆盖范围", "detect_channels.py", "未保存"):
            self.assertIn(token, text)
        self.assertIn("附件", (ROOT / "专家说明.txt").read_text(encoding="utf-8"))
        self.assertTrue((BASE / "references/channel-signals.md").exists())


if __name__ == "__main__":
    unittest.main()
