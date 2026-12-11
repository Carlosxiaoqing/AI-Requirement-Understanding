#!/usr/bin/env python3
"""Exercise the real MCP bridge against local WebMCP pages with distinct tools."""

import argparse
import asyncio
import json
import re
import shutil
import socket
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def available_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def content_text(result):
    return "\n".join(getattr(item, "text", "") for item in result.content)


async def call(session, name, arguments):
    result = await session.call_tool(name, arguments)
    if result.isError:
        raise RuntimeError(f"{name} failed: {content_text(result)}")
    return result


@asynccontextmanager
async def bridge_session(script, debugging_port):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    node = shutil.which("node")
    if node is None:
        raise RuntimeError("Node.js is required")
    parameters = StdioServerParameters(
        command=node,
        args=[
            str(script),
            f"--browserUrl=http://127.0.0.1:{debugging_port}",
            "--categoryExperimentalWebmcp=true",
            "--no-usage-statistics",
        ],
    )
    async with stdio_client(parameters) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            yield session


async def verify(args):
    from playwright.async_api import async_playwright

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
    debugging_port = available_port()
    results = []
    try:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(
                executable_path=args.chromium,
                headless=True,
                args=[f"--remote-debugging-port={debugging_port}", "--enable-features=WebMCP"],
            )
            try:
                context = await browser.new_context()
                pages = []
                for host, route, tool, expected in [
                    ("127.0.0.1", "alpha", "read_work_item_context", "synthetic-alpha"),
                    ("localhost", "beta", "lookup_project_brief", "synthetic-beta"),
                ]:
                    url = f"http://{host}:{server.server_port}/{route}"
                    page = await context.new_page()
                    await page.goto(url)
                    await page.wait_for_selector('body[data-webmcp-ready="true"]', timeout=10000)
                    pages.append((url, tool, expected))
                async with bridge_session(args.bridge_script, debugging_port) as session:
                    registry = await session.list_tools()
                    names = {tool.name for tool in registry.tools}
                    assert {"list_webmcp_tools", "execute_webmcp_tool"} <= names
                    listing = content_text(await call(session, "list_pages", {}))
                    for url, tool_name, expected in pages:
                        match = re.search(r"^\s*(\d+):[^\n]*\(" + re.escape(url) + r"\)", listing, re.M)
                        if match is None:
                            raise RuntimeError("Fixture page missing from bridge page list: " + listing)
                        page_id = int(match.group(1))
                        tools = content_text(await call(session, "list_webmcp_tools", {"pageId": page_id}))
                        assert tool_name in tools, tools
                        result = await call(session, "execute_webmcp_tool", {
                            "pageId": page_id,
                            "toolName": tool_name,
                            "input": json.dumps({"reference": "demo"}),
                        })
                        output = content_text(result)
                        assert expected in output, output
                        assert "current_state" in output and "coverage" in output, output
                        results.append({"page": url, "tool": tool_name, "expected_source": expected, "passed": True})
                    empty_url = f"http://127.0.0.1:{server.server_port}/empty"
                    empty = await context.new_page()
                    await empty.goto(empty_url)
                    listing = content_text(await call(session, "list_pages", {}))
                    match = re.search(r"^\s*(\d+):[^\n]*\(" + re.escape(empty_url) + r"\)", listing, re.M)
                    assert match, listing
                    empty_tools = content_text(await call(session, "list_webmcp_tools", {"pageId": int(match.group(1))}))
                    assert "read_work_item_context" not in empty_tools
                    assert "lookup_project_brief" not in empty_tools
                    results.append({"scenario": "no cross-page tool leakage", "passed": True})
                report = {
                    "verified_at": datetime.now(timezone.utc).isoformat(),
                    "browser_version": browser.version,
                    "bridge_version": "1.16.0",
                    "transport": "real MCP stdio and Chrome DevTools connection",
                    "checks": results,
                    "private_site_authenticated_test": "not performed",
                }
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                print(json.dumps(report, ensure_ascii=False, indent=2))
            finally:
                await browser.close()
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
