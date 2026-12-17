#!/usr/bin/env python3
"""Validate resources and build the expert ZIP and single-skill compatibility ZIP."""

import argparse
import ast
import hashlib
import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
IGNORED = {"__pycache__", ".pytest_cache", ".DS_Store"}


def files_in(directory):
    return sorted(
        path for path in directory.rglob("*")
        if path.is_file() and not path.is_symlink()
        and not IGNORED.intersection(path.relative_to(directory).parts)
        and path.relative_to(directory).parts[0] != "build"
        and path.suffix.lower() not in {".pyc", ".zip"}
    )


def validate():
    manifest = json.loads((ROOT / ".codebuddy-plugin/plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == manifest["plugin"] == manifest["agentName"] == "requirement-companion"
    assert manifest["expertType"] == "agent"
    assert manifest["defaultInitPrompt"] == manifest["quickPrompts"][0]
    assert len(manifest["tags"]) == len(manifest["quickPrompts"]) == 3
    assert json.loads((ROOT / "settings.json").read_text())["agent"] == manifest["agentName"]
    # WorkBuddy also auto-detects a root .mcp.json without a dependency.
    assert "dependencies" not in manifest and not (ROOT / ".mcp.json").exists()

    def connector_args(filename):
        config = json.loads((ROOT / "connections" / filename).read_text(encoding="utf-8"))
        return config["mcpServers"]["rc-webmcp-window"]["args"]

    args = connector_args("workbuddy-mcp.json")
    assert connector_args("workbuddy-mcp-windows.json") == ["/c", "npx", *args]
    assert "--chromeArg=--enable-features=WebMCP" in args and "--autoConnect" not in args
    assert 40 <= len(manifest["displayDescription"]["zh"]) <= 50
    for relative in manifest["agents"] + manifest["skills"] + [manifest["avatar"]]:
        target = (ROOT / relative).resolve()
        assert target.is_relative_to(ROOT), relative
        assert target.exists(), relative
    names = []
    for relative in manifest["skills"]:
        path = ROOT / relative / "SKILL.md"
        text = path.read_text(encoding="utf-8")
        assert text.startswith("---\n"), str(path)
        name = re.search(r"^name: (.+)$", text, re.M).group(1).strip('"\'')
        assert name == path.parent.name, str(path)
        assert "description:" in text.split("---", 2)[1]
        assert f'version: "{manifest["version"]}"' in text.split("---", 2)[1]
        names.append(name)
    agent = (ROOT / manifest["agents"][0]).read_text(encoding="utf-8")
    mounted = re.search(r"^skills: \[(.+)\]$", agent, re.M).group(1)
    assert set(mounted.split(", ")) == set(names)
    for path in files_in(ROOT):
        if path.suffix == ".json":
            json.loads(path.read_text(encoding="utf-8"))
        if path.suffix == ".py":
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    assert (ROOT / "avatars/expert.png").stat().st_size < 500_000
    return manifest


def archive_directory(directory, destination):
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in files_in(directory):
            archive.write(path, (Path(directory.name) / path.relative_to(directory)).as_posix())
    with zipfile.ZipFile(destination) as archive:
        assert archive.testzip() is None
        assert all(not name.startswith("/") and ".." not in Path(name).parts for name in archive.namelist())


def compatibility_skill(destination, manifest):
    destination.mkdir()
    for source in files_in(ROOT):
        relative = source.relative_to(ROOT)
        if relative.parts[0] in {".codebuddy-plugin", "agents", "avatars"} or relative.name in {"settings.json", ".mcp.json"}:
            continue
        if source.name in {"build_bundle.py", "先读我.md"}:
            continue
        parts = list(relative.parts)
        if parts[0] == "skills":
            parts[0] = "modules"
            if parts[-1] == "SKILL.md":
                parts[-1] = "workflow.md"
        target = destination.joinpath(*parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.suffix in {".md", ".txt", ".py"}:
            text = source.read_text(encoding="utf-8")
            text = text.replace("skills/rc-", "modules/rc-")
            text = text.replace("/SKILL.md", "/workflow.md")
            target.write_text(text, encoding="utf-8")
        else:
            shutil.copyfile(source, target)
    body = (ROOT / "专家说明.txt").read_text(encoding="utf-8")
    body = body.replace("skills/rc-", "modules/rc-").replace("/SKILL.md", "/workflow.md")
    header = (
        "---\nname: rc-all-in-one\n"
        "description: Guide vague work and daily-life requirements. Read shared browser pages or use optional WebMCP tools, elicit missing information, review documents, explain goals, plan steps, track progress and produce reviews. Chinese-first.\n"
        f'version: "{manifest["version"]}"\nauthor: Carlosxiaoqing\n'
        "display_name: 需求理解与推进\ndisplay_name_en: Requirements Companion\ncategory: productivity\n---\n\n"
        "本技能整合背景引导、材料解读、需求拆分、进度保存、复盘和网页上下文。下面是统一工作指令。"
        "各模块的说明和脚本位于当前技能目录的 `modules/` 下，按需读取对应的 `workflow.md`。\n\n"
    )
    (destination / "SKILL.md").write_text(header + body, encoding="utf-8")
    (destination / "专家说明.txt").write_text(body, encoding="utf-8")
    (destination / "使用说明.md").write_text(
        "# 需求理解与推进兼容技能包\n\n"
        "适用于有本地技能上传与自定义专家入口的 WorkBuddy 客户端。实际导入效果需在客户端验收。\n\n"
        "上传此 ZIP，入口要求文件夹时先解压，选择包含 SKILL.md 的 rc-all-in-one。"
        "创建专家后，将 专家说明.txt 的内容放入角色说明，并挂载 rc-all-in-one 技能。\n\n"
        "可以先发送“有件事我说不太清楚，请带我理清楚”，检查是否开始渐进提问。"
        "完整人工测试步骤见 docs/测试与反馈.md。\n\n"
        "文件解析和跨会话保存取决于宿主的读取、终端和写入能力。"
        "modules/rc-document-evidence/requirements.txt 列出 Office 与 PDF 的可选解析依赖。"
        "日常读网页优先使用 WorkBuddy 浏览器操作。connections/ 中的配置仅供可选 WebMCP 独立窗口使用，"
        "详见 modules/rc-web-context/references/connection-guide.md。\n",
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    output = args.out.resolve()
    if output.is_relative_to(ROOT) and not output.is_relative_to(ROOT / "build"):
        parser.error("Use build/ or a directory outside the expert source tree")
    manifest = validate()
    agent = (ROOT / manifest["agents"][0]).read_text(encoding="utf-8")
    (ROOT / "专家说明.txt").write_text(agent.split("---", 2)[2].lstrip(), encoding="utf-8")
    args.out.mkdir(parents=True, exist_ok=True)
    version = manifest["version"]
    expert_zip = args.out / f"workbuddy-requirement-companion-v{version}.zip"
    skill_zip = args.out / f"workbuddy-requirement-companion-skill-v{version}.zip"
    archive_directory(ROOT, expert_zip)
    with tempfile.TemporaryDirectory() as temporary:
        destination = Path(temporary) / "rc-all-in-one"
        compatibility_skill(destination, manifest)
        archive_directory(destination, skill_zip)
    checksums = []
    for path in (expert_zip, skill_zip):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        checksums.append(f"{digest}  {path.name}")
        print(json.dumps({"path": str(path), "bytes": path.stat().st_size, "sha256": digest}, ensure_ascii=False))
    (args.out / "SHA256SUMS.txt").write_text("\n".join(checksums) + "\n", encoding="utf-8")
    shutil.copyfile(ROOT / "先读我.md", args.out / "安装与测试说明.md")


if __name__ == "__main__":
    main()
