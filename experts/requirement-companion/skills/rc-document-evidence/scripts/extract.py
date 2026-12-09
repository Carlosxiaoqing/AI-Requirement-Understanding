#!/usr/bin/env python3
"""Extract traceable, reviewable text without modifying source documents."""

import argparse
import csv
import hashlib
import importlib
import importlib.metadata
import io
import json
import re
import sys
import zipfile
from datetime import date, datetime, timezone
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree


MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 256 * 1024 * 1024
MAX_SHEET_CELLS = 2_000_000
DEPENDENCIES = {
    "docx": "python-docx",
    "pptx": "python-pptx",
    "openpyxl": "openpyxl",
    "pypdf": "pypdf",
}
WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def text_block(blocks, location, text, **metadata):
    blocks.append({"location": location, "text": str(text), **metadata})


def json_value(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def decode_text(data):
    if data.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        return data.decode("utf-32"), "utf-32"
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16"), "utf-16"
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    raise ValueError("无法识别文本编码，请导出为 UTF-8 后重新提供")


def require(module):
    try:
        return importlib.import_module(module)
    except ImportError as error:
        package = DEPENDENCIES[module]
        raise ValueError(f"缺少解析库 {package}，请使用本技能 requirements.txt 安装") from error


def inspect_office_archive(path):
    with zipfile.ZipFile(path) as archive:
        total = sum(item.file_size for item in archive.infolist())
        if total > MAX_UNCOMPRESSED_BYTES:
            raise ValueError("Office 解压后内容超过 256 MiB，请按章节或工作表导出后处理")


def read_lines(path, blocks, warnings, details):
    text, encoding = decode_text(path.read_bytes())
    details["encoding"] = encoding
    for index, line in enumerate(text.splitlines(), 1):
        text_block(blocks, f"line {index}", line)


def read_csv(path, blocks, warnings, details):
    text, encoding = decode_text(path.read_bytes())
    details["encoding"] = encoding
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
        warnings.append("CSV 分隔符无法自动确定，按逗号读取，请核对列的划分")
    for index, row in enumerate(csv.reader(io.StringIO(text, newline=""), dialect), 1):
        text_block(blocks, f"CSV record {index}", json.dumps(row, ensure_ascii=False), values=row)


class HTMLText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.ignored = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.ignored += 1
        if tag in {"br", "p", "div", "tr", "li"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.ignored:
            self.ignored -= 1
        if tag in {"p", "div", "tr", "li"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.ignored:
            self.parts.append(data)


def read_eml(path, blocks, warnings, details):
    message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
    headers = []
    for name in ("From", "To", "Cc", "Date", "Subject", "Message-ID", "In-Reply-To", "References"):
        for value in message.get_all(name, []):
            headers.append(f"{name}: {value}")
    text_block(blocks, "email headers", "\n".join(headers))
    body = message.get_body(preferencelist=("plain", "html"))
    if body is None:
        warnings.append("未找到可读取的正文，需要检查原始邮件")
    else:
        content = body.get_content()
        if body.get_content_type() == "text/html":
            parser = HTMLText()
            parser.feed(content)
            content = "".join(parser.parts)
            warnings.append("正文由 HTML 提取为文字，排版、链接目标及图片需要复核")
        for index, line in enumerate(content.splitlines(), 1):
            text_block(blocks, f"email body line {index}", line)
    attachments = []
    for part in message.iter_attachments():
        payload = part.get_payload(decode=True)
        if payload is None:
            payload = part.as_bytes()
            hash_basis = "serialized MIME part"
        else:
            hash_basis = "decoded attachment bytes"
        attachments.append({
            "filename": part.get_filename(),
            "content_type": part.get_content_type(),
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "hash_basis": hash_basis,
            "content_read": False,
        })
    details["attachments"] = attachments
    if attachments:
        warnings.append("附件仅登记名称、类型与哈希，附件正文仍需单独提供并读取")
    defects = [str(defect) for part in message.walk() for defect in part.defects]
    if defects:
        warnings.append("邮件 MIME 格式存在异常，请复核原件")
        details["mime_defects"] = defects


def docx_container(container, prefix, blocks):
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    for index, item in enumerate(container.iter_inner_content(), 1):
        location = f"{prefix}/block {index}"
        if isinstance(item, Paragraph):
            text_block(blocks, location, item.text, type="paragraph")
        elif isinstance(item, Table):
            seen = set()
            for row_index, row in enumerate(item.rows, 1):
                for col_index, cell in enumerate(row.cells, 1):
                    if cell._tc in seen:
                        continue
                    seen.add(cell._tc)
                    cell_location = f"{location}/table R{row_index}C{col_index}"
                    docx_container(cell, cell_location, blocks)


def read_docx(path, blocks, warnings, details):
    document = require("docx").Document(path)
    docx_container(document, "body", blocks)
    seen_parts = set()
    for section_index, section in enumerate(document.sections, 1):
        for name in ("header", "footer", "first_page_header", "first_page_footer", "even_page_header", "even_page_footer"):
            part = getattr(section, name)
            if part.is_linked_to_previous:
                continue
            key = str(part.part.partname)
            if key in seen_parts:
                continue
            seen_parts.add(key)
            docx_container(part, f"section {section_index}/{name}", blocks)
    with zipfile.ZipFile(path) as archive:
        for name, item_name in (("footnotes", "footnote"), ("endnotes", "endnote"), ("comments", "comment")):
            member = f"word/{name}.xml"
            if member not in archive.namelist():
                continue
            root = ElementTree.fromstring(archive.read(member))
            for element in root.findall(f"w:{item_name}", WORD_NS):
                identifier = element.get(f"{{{WORD_NS['w']}}}id", "unknown")
                paragraphs = [
                    "".join(t.text or "" for t in p.findall(".//w:t", WORD_NS))
                    for p in element.findall(".//w:p", WORD_NS)
                ]
                if any(paragraphs):
                    text_block(blocks, f"{name}/id {identifier}", "\n".join(paragraphs))
        xml = archive.read("word/document.xml")
        if b"<w:ins" in xml or b"<w:del" in xml:
            warnings.append("检测到修订标记，需核对接受或拒绝修订后的实际要求")
        details["embedded_media_count"] = sum(n.startswith("word/media/") for n in archive.namelist())
    warnings.append("Word 提取按段落和表格定位，分页、文本框、图像、链接目标、公式及修订语义需要原件复核")


def pptx_shapes(shapes, prefix, blocks, warnings):
    for index, shape in enumerate(shapes, 1):
        location = f"{prefix}/shape {index}"
        if hasattr(shape, "shapes"):
            pptx_shapes(shape.shapes, location, blocks, warnings)
        if shape.has_text_frame:
            text_block(blocks, location, shape.text_frame.text)
        if shape.has_table:
            for row_index, row in enumerate(shape.table.rows, 1):
                for col_index, cell in enumerate(row.cells, 1):
                    if cell.is_spanned:
                        continue
                    text_block(blocks, f"{location}/table R{row_index}C{col_index}", cell.text)
        if shape.has_chart:
            warnings.append(f"{location} 包含图表，需要视觉或数据复核")


def read_pptx(path, blocks, warnings, details):
    presentation = require("pptx").Presentation(path)
    details["slide_count"] = len(presentation.slides)
    for index, slide in enumerate(presentation.slides, 1):
        pptx_shapes(slide.shapes, f"slide {index}", blocks, warnings)
        if slide._element.get("show") == "0":
            warnings.append(f"slide {index} 为隐藏幻灯片，内容仍已提取")
        if slide.has_notes_slide:
            frame = slide.notes_slide.notes_text_frame
            if frame is not None:
                text_block(blocks, f"slide {index}/speaker notes", frame.text)
    warnings.append("PPT 图片、布局、图表、动画及箭头关系需要视觉复核，讲稿备注已在可用时提取")


def read_xlsx(path, blocks, warnings, details):
    module = require("openpyxl")
    workbook = module.load_workbook(path, data_only=False, keep_links=False)
    cached = None
    try:
        cached = module.load_workbook(path, data_only=True, keep_links=False)
        details["sheets"] = []
        missing_cache = 0
        for sheet in workbook:
            if sheet.max_row * sheet.max_column > MAX_SHEET_CELLS:
                raise ValueError(f"工作表 {sheet.title} 扫描区域超过 200 万格，请按工作表或实际数据区域导出")
            metadata = {
                "name": sheet.title,
                "state": sheet.sheet_state,
                "merged_ranges": [str(item) for item in sheet.merged_cells.ranges],
                "hidden_rows": [index for index, dim in sheet.row_dimensions.items() if dim.hidden],
                "hidden_columns": [name for name, dim in sheet.column_dimensions.items() if dim.hidden],
            }
            details["sheets"].append(metadata)
            text_block(blocks, f"sheet {sheet.title}/metadata", json.dumps(metadata, ensure_ascii=False))
            for row in sheet.iter_rows():
                for cell in row:
                    if cell.value is None and cell.comment is None:
                        continue
                    value = json_value(cell.value)
                    info = {"value": value, "number_format": cell.number_format}
                    if cell.data_type == "f":
                        if isinstance(cell.value, str):
                            info["formula"] = cell.value
                        else:
                            info["formula"] = getattr(cell.value, "text", str(cell.value))
                            info["formula_type"] = type(cell.value).__name__
                            info["value"] = info["formula"]
                            warnings.append(f"sheet {sheet.title}/{cell.coordinate} 为特殊公式类型，需要复核公式覆盖范围")
                        info["cached_value"] = json_value(cached[sheet.title][cell.coordinate].value)
                        if info["cached_value"] is None:
                            missing_cache += 1
                    if cell.comment:
                        info["comment"] = cell.comment.text
                        info["comment_author"] = cell.comment.author
                    text_block(blocks, f"sheet {sheet.title}/{cell.coordinate}", json.dumps(info, ensure_ascii=False), **info)
        if missing_cache:
            warnings.append(f"{missing_cache} 个公式单元格没有可读取的缓存值，公式未重算")
        if path.suffix.lower() == ".xlsm":
            warnings.append("宏仅保留在原件，提取过程未执行宏")
        warnings.append("Excel 保留原值、公式及数字格式，显示效果、图表、外链和计算结果的时效性需要复核")
    finally:
        workbook.close()
        if cached is not None:
            cached.close()


def read_pdf(path, blocks, warnings, details):
    reader = require("pypdf").PdfReader(path)
    if reader.is_encrypted and not reader.decrypt(""):
        raise ValueError("PDF 已加密，需要用户提供可读取的导出副本")
    details["page_count"] = len(reader.pages)
    for index, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        text_block(blocks, f"page {index}", text)
        if len(text.strip()) < 20:
            warnings.append(f"page {index} 文字很少，可能是扫描、图片或空白页，需要复核并按需 OCR")
    warnings.append("PDF 已按页提取文字，图片、阅读顺序、复杂版式及图表需要原件复核，脚本未执行 OCR")


READERS = {
    ".txt": read_lines, ".md": read_lines, ".markdown": read_lines,
    ".csv": read_csv, ".eml": read_eml, ".docx": read_docx,
    ".pptx": read_pptx, ".xlsx": read_xlsx, ".xlsm": read_xlsx,
    ".pdf": read_pdf,
}


def extract(path):
    report = {
        "path": str(path.resolve()), "filename": path.name,
        "extracted_at": datetime.now(timezone.utc).isoformat(),
        "status": "not_read", "blocks": [], "warnings": [], "details": {},
    }
    try:
        if not path.is_file():
            raise ValueError("文件不存在或当前无法读取")
        report["bytes"] = path.stat().st_size
        if report["bytes"] > MAX_FILE_BYTES:
            raise ValueError("文件超过 64 MiB，请拆分或导出相关章节后处理")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        report["sha256"] = digest
        report["source_id"] = "S-" + digest[:16]
        reader = READERS.get(path.suffix.lower())
        if reader is None:
            raise ValueError("此格式需要宿主读取工具或先转换，请参考 format-coverage.md")
        if path.suffix.lower() in {".docx", ".pptx", ".xlsx", ".xlsm"}:
            inspect_office_archive(path)
        reader(path, report["blocks"], report["warnings"], report["details"])
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("提取过程中原文件发生变化，请基于稳定副本重新读取")
        if not any(block["text"].strip() for block in report["blocks"]):
            report["warnings"].append("没有提取到有效文字，需要检查原件")
        report["status"] = "needs_review" if report["warnings"] else "ok"
    except Exception as error:
        report["status"] = "not_read"
        report["error"] = f"{type(error).__name__}: {error}"
        if report["blocks"]:
            report["warnings"].append("以下片段来自失败前的部分读取，材料覆盖尚未完成")
    report["block_count"] = len(report["blocks"])
    report["character_count"] = sum(len(block["text"]) for block in report["blocks"])
    report["analysis_coverage"] = "专家阅读覆盖尚待记录"
    return report


def markdown(report):
    lines = [f"# {report['filename']}", "", f"读取状态 {report['status']}", "", f"来源编号 {report.get('source_id', '未生成')}", ""]
    if "error" in report:
        lines.extend([report["error"], ""])
    for warning in report["warnings"]:
        lines.extend([f"- {warning}", ""])
    for block in report["blocks"]:
        longest = max((len(s) for s in re.findall(r"`+", block["text"])), default=0)
        fence = "`" * max(3, longest + 1)
        lines.extend([f"## {block['location']}", "", fence + "text", block["text"], fence, ""])
    return "\n".join(lines)


def check_dependencies():
    results = {}
    for module, package in DEPENDENCIES.items():
        try:
            importlib.import_module(module)
            results[package] = {"available": True, "version": importlib.metadata.version(package)}
        except ImportError:
            results[package] = {"available": False}
    print(json.dumps({"python": sys.version.split()[0], "dependencies": results}, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        check_dependencies()
        return 0
    if not args.files or args.out is None:
        parser.error("需要至少一个文件和 --out 输出目录")
    args.out.mkdir(parents=True, exist_ok=False)
    manifest = []
    for index, path in enumerate(args.files, 1):
        report = extract(path)
        basename = f"source-{index:03d}"
        report["report_json"] = basename + ".json"
        report["report_markdown"] = basename + ".md"
        (args.out / report["report_json"]).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        (args.out / report["report_markdown"]).write_text(markdown(report), encoding="utf-8")
        manifest.append({key: value for key, value in report.items() if key != "blocks"})
    (args.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"manifest": str((args.out / 'manifest.json').resolve()), "files": len(manifest), "failed": sum(r['status'] == 'not_read' for r in manifest)}, ensure_ascii=False))
    return 2 if any(report["status"] == "not_read" for report in manifest) else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except (OSError, ValueError) as error:
        print(f"提取失败 {error}", file=sys.stderr)
        sys.exit(2)
