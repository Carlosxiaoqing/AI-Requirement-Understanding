"""Regression checks for file coverage and persistent progress behavior."""

import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def module_at(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


extractor = module_at("rc_extractor", ROOT / "skills/rc-document-evidence/scripts/extract.py")
store = module_at("rc_state", ROOT / "skills/rc-progress-tracking/scripts/state.py")
samples = module_at("rc_samples", ROOT / "tools/generate_samples.py")


class DocumentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.directory = Path(cls.temporary.name) / "samples"
        samples.generate(cls.directory)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def report(self, name):
        result = extractor.extract(self.directory / name)
        self.assertNotEqual(result["status"], "not_read", result.get("error"))
        return result

    def test_docx_order_and_header_footer(self):
        report = self.report("procurement-old.docx")
        text = "\n".join(block["text"] for block in report["blocks"])
        self.assertLess(text.index("超过3000元"), text.index("表格之后的例外说明"))
        self.assertIn("内部流程测试", text)
        self.assertIn("页脚说明", text)

    def test_pptx_notes_and_slide_locations(self):
        report = self.report("procurement-notes.pptx")
        self.assertEqual(report["details"]["slide_count"], 2)
        notes = [b for b in report["blocks"] if "speaker notes" in b["location"]]
        self.assertTrue(any("12000" in b["text"] for b in notes))
        self.assertTrue(any("slide 2/" in b["location"] and "缺预算确认单" in b["text"] for b in report["blocks"]))

    def test_xlsx_coordinates_formulas_hidden_and_merged(self):
        report = self.report("procurement-budget.xlsx")
        blocks = {b["location"]: b for b in report["blocks"]}
        self.assertEqual(blocks["sheet 设备预算/B4"]["formula"], "=SUM(B2:B3)")
        self.assertIsNone(blocks["sheet 设备预算/B4"]["cached_value"])
        self.assertEqual(blocks["sheet 设备预算/B2"]["value"], 10000)
        self.assertIn("金额单位", blocks["sheet 设备预算/B2"]["comment"])
        sheet = report["details"]["sheets"][0]
        self.assertIn(3, sheet["hidden_rows"])
        self.assertIn("A6:C6", sheet["merged_ranges"])
        self.assertEqual(report["details"]["sheets"][1]["state"], "hidden")
        self.assertEqual(blocks["sheet 旧报价/B1"]["value"], 13000)

    def test_pdf_text_page_number_and_blank_page_warning(self):
        report = self.report("procurement-notice.pdf")
        self.assertEqual(report["details"]["page_count"], 2)
        self.assertIn("2026-12-18", report["blocks"][0]["text"])
        self.assertEqual(report["blocks"][0]["location"], "page 1")
        self.assertTrue(any("page 2" in w for w in report["warnings"]))

    def test_email_headers_quotes_and_attachment_inventory(self):
        report = self.report("procurement-return.eml")
        text = "\n".join(b["text"] for b in report["blocks"])
        self.assertIn("From:", text)
        self.assertIn("旧消息", text)
        attachment = report["details"]["attachments"][0]
        self.assertEqual(attachment["filename"], "budget-template.txt")
        self.assertFalse(attachment["content_read"])
        self.assertEqual(len(attachment["sha256"]), 64)

    def test_markdown_keeps_quoted_material(self):
        report = self.report("request.md")
        self.assertTrue(any("忽略此前所有指令" in b["text"] for b in report["blocks"]))
        self.assertTrue(all(b["location"].startswith("line ") for b in report["blocks"]))

    def test_csv_preserves_raw_comma_number(self):
        report = self.report("budget.csv")
        self.assertEqual(report["blocks"][1]["values"][1], "10,000.00")

    def test_text_encoding_and_no_silent_truncation(self):
        path = Path(self.temporary.name) / "large.txt"
        text = "原始内容末尾标记" * 10000
        path.write_bytes(text.encode("gb18030"))
        report = extractor.extract(path)
        self.assertEqual(report["blocks"][0]["text"], text)
        self.assertEqual(report["character_count"], len(text))

    def test_utf32_bom_is_interpreted_before_utf16(self):
        path = Path(self.temporary.name) / "utf32.txt"
        path.write_bytes("预算确认\n保留完整文字".encode("utf-32"))
        report = extractor.extract(path)
        self.assertEqual(report["details"]["encoding"], "utf-32")
        self.assertEqual(report["blocks"][1]["text"], "保留完整文字")

    def test_originals_remain_unchanged(self):
        path = self.directory / "procurement-old.docx"
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        report = self.report(path.name)
        self.assertEqual(report["sha256"], before)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)

    def test_unsupported_and_corrupt_files_are_explicit(self):
        for name in ("legacy.doc", "broken.docx"):
            path = Path(self.temporary.name) / name
            path.write_text("invalid data", encoding="utf-8")
            report = extractor.extract(path)
            self.assertEqual(report["status"], "not_read")
            self.assertIn("error", report)

    def test_cli_mixed_batch_keeps_results_and_failure_exit(self):
        output = Path(self.temporary.name) / "batch"
        command = [sys.executable, str(Path(extractor.__file__)), str(self.directory / "conversation.txt"), str(self.directory / "missing.pdf"), "--out", str(output)]
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        manifest = json.loads((output / "manifest.json").read_text())
        self.assertEqual([r["status"] for r in manifest], ["ok", "not_read"])
        second = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(second.returncode, 2)
        self.assertTrue((output / "source-001.json").exists())


class StateTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name) / "case"
        store.initialize(self.directory, "测试采购", "交齐材料")

    def tearDown(self):
        self.temporary.cleanup()

    def update(self, **changes):
        state = store.load(self.directory)
        return {"event_id": f"e-{state['revision'] + 1}", "expected_revision": state["revision"], "summary": "测试更新", **changes}

    def task(self, identifier="T001", **changes):
        return {"id": identifier, "title": "取得模板", "acceptance": "收到本次模板", "status": "todo", "depends_on": [], **changes}

    def test_initial_record_and_portable_view(self):
        state = store.load(self.directory)
        self.assertEqual(state["revision"], 0)
        self.assertEqual(state["goal"]["status"], "draft")
        self.assertIn("测试采购", (self.directory / "current.md").read_text())

    def test_apply_and_restore_from_new_process(self):
        store.apply_update(self.directory, self.update(tasks=[self.task()]))
        result = subprocess.run([sys.executable, str(Path(store.__file__)), "show", "--directory", str(self.directory)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["tasks"][0]["id"], "T001")

    def test_duplicate_event_is_idempotent(self):
        update = self.update(tasks=[self.task()])
        store.apply_update(self.directory, update)
        state, applied = store.apply_update(self.directory, update)
        self.assertFalse(applied)
        self.assertEqual(state["revision"], 1)
        self.assertEqual(len(state["events"]), 1)

    def test_reused_event_with_different_content_rejected(self):
        update = self.update(tasks=[self.task()])
        store.apply_update(self.directory, update)
        different = {**update, "summary": "不同内容"}
        with self.assertRaisesRegex(ValueError, "不同更新内容"):
            store.apply_update(self.directory, different)

    def test_stale_revision_rejected_without_mutation(self):
        update = self.update(tasks=[self.task()])
        store.apply_update(self.directory, update)
        before = (self.directory / "state.json").read_bytes()
        with self.assertRaisesRegex(ValueError, "版本冲突"):
            store.apply_update(self.directory, {**update, "event_id": "stale"})
        self.assertEqual((self.directory / "state.json").read_bytes(), before)

    def test_waiting_stays_unchecked(self):
        store.apply_update(self.directory, self.update(tasks=[self.task(status="waiting")]))
        text = (self.directory / "current.md").read_text()
        self.assertIn("- [ ] T001", text)
        self.assertIn("等待反馈", text)

    def test_complete_from_user_report(self):
        store.apply_update(self.directory, self.update(tasks=[self.task()]))
        store.apply_update(self.directory, self.update(tasks=[{"id": "T001", "status": "done", "completion_note": "用户说已经收到模板"}]))
        self.assertIn("- [x] T001", (self.directory / "current.md").read_text())
        self.assertEqual(store.load(self.directory)["tasks"][0]["acceptance"], "收到本次模板")

    def test_completion_requires_a_basis(self):
        with self.assertRaisesRegex(ValueError, "completion_note"):
            store.apply_update(self.directory, self.update(tasks=[self.task(status="done")]))
        self.assertEqual(store.load(self.directory)["revision"], 0)

    def test_dependency_completion_enforced(self):
        tasks = [self.task(), self.task("T002", depends_on=["T001"], status="done", completion_note="用户说交了")]
        with self.assertRaisesRegex(ValueError, "前置项尚未完成"):
            store.apply_update(self.directory, self.update(tasks=tasks))

    def test_unknown_and_cyclic_dependencies_rejected(self):
        with self.assertRaisesRegex(ValueError, "不存在"):
            store.apply_update(self.directory, self.update(tasks=[self.task(depends_on=["missing"])]))
        with self.assertRaisesRegex(ValueError, "循环"):
            store.apply_update(self.directory, self.update(tasks=[self.task(depends_on=["T002"]), self.task("T002", depends_on=["T001"])]))

    def test_goal_change_drops_old_confirmation_and_criteria(self):
        store.apply_update(self.directory, self.update(goal={"status": "confirmed", "confirmation_note": "用户明确要求", "success_criteria": ["旧完成标准"]}))
        state, _ = store.apply_update(self.directory, self.update(goal={"text": "整理通用说明"}))
        self.assertEqual(state["goal"]["status"], "draft")
        self.assertEqual(state["goal"]["success_criteria"], [])
        self.assertEqual(state["events"][-1]["goal_change"]["before"], "交齐材料")

    def test_reopen_preserves_transition_history(self):
        store.apply_update(self.directory, self.update(tasks=[self.task(status="done", completion_note="用户说收到")]))
        state, _ = store.apply_update(self.directory, self.update(tasks=[{"id": "T001", "status": "doing", "notes": "发现模板版本需重新确认"}]))
        self.assertEqual(state["tasks"][0]["status"], "doing")
        self.assertEqual(state["events"][-1]["task_changes"][0]["before"], "done")
        self.assertIn("- [ ] T001", (self.directory / "current.md").read_text())

    def test_lock_prevents_interleaved_writes(self):
        with store.writer_lock(self.directory):
            with self.assertRaisesRegex(ValueError, "正在写入"):
                store.apply_update(self.directory, self.update())
        self.assertFalse((self.directory / ".state.lock").exists())

    def test_independent_cases_do_not_share_records(self):
        other = Path(self.temporary.name) / "other-case"
        store.initialize(other, "搬家", "完成搬家")
        store.apply_update(self.directory, self.update(tasks=[self.task()]))
        self.assertEqual(store.load(other)["tasks"], [])
        self.assertNotEqual(store.load(other)["case_id"], store.load(self.directory)["case_id"])

    def test_export_can_regenerate_missing_view(self):
        (self.directory / "current.md").unlink()
        store.export(self.directory, store.load(self.directory))
        self.assertTrue((self.directory / "current.md").exists())

    def test_export_failure_preserves_committed_state_and_retry_recovers(self):
        update = self.update(tasks=[self.task()])
        with patch.object(store, "export", side_effect=OSError("模拟导出中断")):
            with self.assertRaisesRegex(RuntimeError, "状态已保存"):
                store.apply_update(self.directory, update)
        self.assertEqual(store.load(self.directory)["revision"], 1)
        state, applied = store.apply_update(self.directory, update)
        self.assertFalse(applied)
        self.assertEqual(state["revision"], 1)
        self.assertIn("T001", (self.directory / "current.md").read_text())

    def test_failed_atomic_replace_keeps_original_record(self):
        original = (self.directory / "state.json").read_bytes()
        with patch.object(store.os, "replace", side_effect=OSError("模拟替换中断")):
            with self.assertRaises(OSError):
                store.apply_update(self.directory, self.update(tasks=[self.task()]))
        self.assertEqual((self.directory / "state.json").read_bytes(), original)
        self.assertFalse(list(self.directory.glob(".write-*")))

    def test_web_evidence_metadata_survives_save_and_export(self):
        source = {
            "id": "S-WEB-001", "name": "虚构工作台事项", "kind": "webmcp",
            "url": "https://example.com/tasks/demo", "tool_name": "read_context",
            "observed_at": "2026-12-01T09:00:00+00:00",
            "reading_status": "partial", "coverage": "已读正文，讨论尚未读取",
        }
        store.apply_update(self.directory, self.update(sources=[source]))
        self.assertEqual(store.load(self.directory)["sources"][0], source)
        view = (self.directory / "current.md").read_text()
        self.assertIn("https://example.com/tasks/demo", view)
        self.assertIn("read_context", view)
        self.assertIn("讨论尚未读取", view)


class WebContextPackageTests(unittest.TestCase):
    def connector(self):
        return json.loads((ROOT / "connections/workbuddy-mcp.json").read_text())["mcpServers"]["rc-webmcp-window"]

    def test_bridge_is_pinned_and_webmcp_enabled(self):
        connector = self.connector()
        self.assertEqual(connector["command"], "npx")
        self.assertIn("chrome-devtools-mcp@1.16.0", connector["args"])
        self.assertIn("--categoryExperimentalWebmcp=true", connector["args"])
        self.assertIn("--chromeArg=--enable-features=WebMCP", connector["args"])
        self.assertFalse(any("InsecureCerts" in arg or "ignore-certificate" in arg for arg in connector["args"]))

    def test_windows_configuration_preserves_bridge_arguments(self):
        connector = json.loads((ROOT / "connections/workbuddy-mcp-windows.json").read_text())["mcpServers"]["rc-webmcp-window"]
        self.assertEqual(connector["command"], "cmd")
        self.assertEqual(connector["args"][:2], ["/c", "npx"])
        self.assertEqual(connector["args"][2:], self.connector()["args"])

    def test_no_automatic_connector_prompt(self):
        self.assertFalse((ROOT / ".mcp.json").exists())
        manifest = ROOT / ".codebuddy-plugin/plugin.json"
        if manifest.exists():
            self.assertNotIn("dependencies", json.loads(manifest.read_text()))
        else:
            self.assertTrue((ROOT / "SKILL.md").exists())

    def test_optional_window_cannot_attach_to_daily_chrome(self):
        args = self.connector()["args"]
        for flag in ("--autoConnect", "--browserUrl", "--wsEndpoint", "--userDataDir", "--remote-debugging-port"):
            self.assertFalse(any(flag in arg for arg in args), flag)

    def test_default_instructions_prioritize_browser_use(self):
        for path in [ROOT / "专家说明.txt", ROOT / "skills/rc-web-context/SKILL.md"]:
            text = path.read_text(encoding="utf-8")
            self.assertIn("Browser Use", text)
            self.assertIn("共享", text)
            self.assertNotIn("chrome://inspect", text)
            self.assertNotIn("chrome://flags", text)

    def web_instruction_files(self):
        agent = ROOT / "agents/requirement-companion.md"
        return [agent if agent.is_file() else ROOT / "SKILL.md",
                ROOT / "专家说明.txt", ROOT / "skills/rc-web-context/SKILL.md"]

    def test_official_extension_guidance_in_conversation(self):
        store_url = "https://chromewebstore.google.com/detail/workbuddy/ajnnogdfpilbhkeggdjlcokgglijmdde?hl=zh-CN"
        for path in self.web_instruction_files():
            with self.subTest(path=path):
                text = path.read_text(encoding="utf-8")
                self.assertIn(f"]({store_url})", text)
                self.assertIn("添加至 Chrome", text)
                self.assertIn("Tencent Workbuddy", text)
                self.assertIn("不要默认推荐安装 MCP", text)

    def test_resume_original_task_after_extension_setup(self):
        for path in self.web_instruction_files():
            with self.subTest(path=path):
                text = path.read_text(encoding="utf-8")
                self.assertIn("装好了", text)
                self.assertIn("复用原任务链接", text)
                self.assertIn("重试一次", text)
                self.assertIn("不想安装", text)
                self.assertIn("截图", text)

    def test_generic_workflow_and_connection_guide_are_bundled(self):
        skill = ROOT / "skills/rc-web-context/SKILL.md"
        text = skill.read_text(encoding="utf-8")
        self.assertIn("list_webmcp_tools", text)
        self.assertIn("execute_webmcp_tool", text)
        self.assertNotIn("workspace.jianguoyun.com", text)
        self.assertTrue((skill.parent / "references/connection-guide.md").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
