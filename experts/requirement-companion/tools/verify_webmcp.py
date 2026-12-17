#!/usr/bin/env python3
"""Exercise the real MCP bridge against local WebMCP pages with distinct tools."""

import argparse
import asyncio
import json
import re
import runpy
import shutil
import subprocess
import tempfile
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def content_text(result):
    return "\n".join(getattr(item, "text", "") for item in result.content)


async def call(session, name, arguments):
    result = await session.call_tool(name, arguments)
    if result.isError:
        raise RuntimeError(f"{name} failed: {content_text(result)}")
    return result


@asynccontextmanager
async def bridge_session(args, profile):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    node = shutil.which("node")
    if node is None:
        raise RuntimeError("Node.js is required")
    # Exercise the same launch arguments as the optional user configuration.
    config = json.loads((ROOT / "connections/workbuddy-mcp.json").read_text(encoding="utf-8"))
    command = config["mcpServers"]["rc-webmcp-window"]["args"]
    assert command[:2] == ["-y", "chrome-devtools-mcp@1.16.0"]
    parameters = StdioServerParameters(
        command=node,
        args=[str(args.bridge_script), *command[2:], "--headless",
              f"--executablePath={args.chromium}", f"--userDataDir={profile}"],
    )
    async with stdio_client(parameters) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            yield session


async def verify(args):
    decide = runpy.run_path(str(ROOT / "skills/rc-web-context/scripts/detect_channels.py"))["decide"]
    html = (ROOT / "examples/webmcp-demo/index.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)

        def log_message(self, *arguments):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    results = []
    try:
        with tempfile.TemporaryDirectory() as profile:
            async with bridge_session(args, profile) as session:
                registry = await session.list_tools()
                names = {tool.name for tool in registry.tools}
                assert {"new_page", "list_webmcp_tools", "execute_webmcp_tool"} <= names
                for host, route, tool_name, expected in [
                    ("127.0.0.1", "alpha", "read_work_item_context", "synthetic-alpha"),
                    ("localhost", "beta", "lookup_project_brief", "synthetic-beta"),
                    ("127.0.0.1", "empty", None, None),
                    ("127.0.0.1", "retry", "read_work_item_context", "synthetic-alpha"),
                ]:
                    url = f"http://{host}:{server.server_port}/{route}"
                    # The verifier itself created this fresh profile, solely for these fixtures.
                    web = {"connector_enabled": True, "authorized": True, "profile_isolated": True}
                    observation = {"has_target_url": True, "webmcp_requested": True, "webmcp": web}
                    assert decide(observation)["channel"] == "webmcp_open"
                    listing = content_text(await call(session, "new_page", {"url": url}))
                    match = re.search(r"^\s*(\d+):[^\n]*\(" + re.escape(url) + r"\)", listing, re.M)
                    assert match, listing
                    page_id = int(match.group(1))
                    web["target_matches"] = True
                    assert decide(observation)["channel"] == "discover"

                    async def discover():
                        tools = content_text(await call(session, "list_webmcp_tools", {"pageId": page_id}))
                        seen = [name for name in ("read_work_item_context", "lookup_project_brief") if name in tools]
                        web.update(tools_listed=len(seen), read_tool_available=tool_name in seen)
                        return decide(observation)["channel"]

                    action = await discover()
                    if route in ("empty", "retry"):
                        assert action == "retry_discovery", action
                        await asyncio.sleep(0.25)
                        web.update(site_retry=1, page_ready=True, safe_to_reload=route == "retry",
                                   unsaved_changes=False)
                        action = await discover()
                        if route == "empty":
                            assert action == "fallback" and web["tools_listed"] == 0
                            results.append({"scenario": "empty page, no tool leakage or reload", "passed": True})
                            continue
                        assert action == "retry_reload", action
                        loaded = await call(session, "navigate_page", {"pageId": page_id, "type": "reload"})
                        assert url in content_text(loaded)
                        web.update(site_retry=2)
                        action = await discover()
                    assert action == "webmcp_window" and web["tools_listed"] == 1, action
                    result = await call(session, "execute_webmcp_tool", {
                        "pageId": page_id,
                        "toolName": tool_name,
                        "input": json.dumps({"reference": "demo"}),
                    })
                    output = content_text(result)
                    assert expected in output, output
                    assert "current_state" in output and "coverage" in output, output
                    results.append({"page": url, "tool": tool_name, "expected_source": expected, "passed": True})
                assert not (Path(profile) / "DevToolsActivePort").exists()
        report = {
            "verified_at": datetime.now(timezone.utc).isoformat(),
            "browser_version": subprocess.check_output([args.chromium, "--version"], text=True).strip(),
            "bridge_version": "1.16.0",
            "transport": "MCP stdio, separate headless profile launched by bridge, no DevToolsActivePort",
            "checks": results,
            "workbuddy_browser_use": "not tested",
            "private_site_authenticated_test": "not performed",
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bridge-script", required=True, type=Path)
    parser.add_argument("--chromium", default=shutil.which("chromium") or shutil.which("google-chrome"))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if not args.chromium:
        parser.error("Use --chromium to select an installed Chrome 150+ executable")
    if not args.bridge_script.is_file():
        parser.error("--bridge-script must point to chrome-devtools-mcp.js from version 1.16.0")
    asyncio.run(verify(args))


if __name__ == "__main__":
    main()
