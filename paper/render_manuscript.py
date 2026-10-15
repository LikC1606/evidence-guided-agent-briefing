"""Render the canonical manuscript or --supplement without changing its source.

Install mistune==3.1.3 and weasyprint==66.0 in an isolated environment, then
run this script. Outputs are written under paper/build/.
"""

import argparse
import hashlib
import html
import importlib.metadata
import json
import re
from pathlib import Path

import mistune
from weasyprint import HTML


PAPER = Path(__file__).resolve().parent
SOURCE = PAPER / "prior_material_analysis.md"
BUILD = PAPER / "build"

STYLE = """
@page {
  size: A4;
  margin: 20mm 19mm 19mm;
  @top-left {
    content: "Prior material and agent decisions";
    font: 8pt "DejaVu Sans";
    color: #666;
  }
  @bottom-left {
    content: "Working manuscript";
    font: 8pt "DejaVu Sans";
    color: #666;
  }
  @bottom-right {
    content: counter(page);
    font: 8pt "DejaVu Sans";
  }
}
body { font: 10.5pt/1.38 "DejaVu Serif", serif; color: #171717; }
h1, h2, h3 { font-family: "DejaVu Sans", sans-serif; line-height: 1.25;
  break-after: avoid; }
h1 { font-size: 21pt; margin: 0 0 7pt; }
h2 { font-size: 13pt; margin: 17pt 0 8pt; }
h3 { font-size: 11pt; margin: 12pt 0 6pt; }
.subtitle { font: 13pt/1.3 "DejaVu Sans"; margin: 0 0 18pt; }
p { margin: 0 0 8pt; orphans: 3; widows: 3; }
a { color: #244a76; text-decoration: none; overflow-wrap: anywhere; }
code { font: 8.7pt "DejaVu Sans Mono", monospace;
  overflow-wrap: anywhere; }
pre { font: 8.7pt/1.35 "DejaVu Sans Mono", monospace;
  white-space: pre-wrap; overflow-wrap: anywhere; padding: 8pt;
  background: #f3f5f7; break-inside: avoid; }
table { width: 100%; border-collapse: collapse; table-layout: fixed; break-inside: avoid;
  font: 8.3pt/1.3 "DejaVu Sans", sans-serif; margin: 8pt 0 12pt; }
.table-caption { break-after: avoid; }
thead { display: table-header-group; }
th, td { padding: 5pt; vertical-align: top; text-align: left;
  border-bottom: 0.5pt solid #ccc; overflow-wrap: anywhere; }
th { background: #edf1f5; }
tr { break-inside: avoid; }
figure { margin: 12pt 0; break-inside: avoid; }
figure img { display: block; width: 100%; height: auto; }
figcaption { font: 9pt/1.3 "DejaVu Sans", sans-serif; margin-top: 6pt; }
li { margin-bottom: 4pt; }
"""


class PaperRenderer(mistune.HTMLRenderer):
    def image(self, text, url, title=None):
        return (
            f'<figure><img src="{html.escape(url, quote=True)}" '
            f'alt="{html.escape(text, quote=True)}">'
            f"<figcaption>{text}</figcaption></figure>"
        )

    def paragraph(self, text):
        if text.startswith("<figure>") and text.endswith("</figure>"):
            return text + "\n"
        if text.startswith("<strong>Table "):
            return f'<p class="table-caption">{text}</p>\n'
        return super().paragraph(text)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supplement", action="store_true")
    args = parser.parse_args()
    source = PAPER / "prior_material_supplement.md" if args.supplement else SOURCE
    source_text = source.read_text()
    title = html.escape(source_text.splitlines()[0].removeprefix("# "))
    markdown = mistune.create_markdown(
        renderer=PaperRenderer(escape=True), plugins=["table", "url"]
    )
    body = markdown(source_text)
    # The source's second heading is a subtitle, not a numbered section.
    body = re.sub(r"<h2>(.*?)</h2>", r'<p class="subtitle">\1</p>', body, count=1)
    BUILD.mkdir(exist_ok=True)
    html_path = BUILD / f"{source.stem}.html"
    pdf_path = BUILD / f"{source.stem}.pdf"
    html_path.write_text(
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f'<base href="../"><title>{title}</title>'
        f"<style>{STYLE}</style></head><body>{body}</body></html>"
    )
    document = HTML(filename=str(html_path)).render()
    overflow = []
    for number, page in enumerate(document.pages, 1):
        page_box = page._page_box
        left, top = page_box.content_box_x(), page_box.content_box_y()
        right, bottom = left + page_box.width, top + page_box.height
        # Check body text and images; running headers live in page margins.
        for box in page_box.children[0].descendants():
            if type(box).__name__ not in ("TextBox", "InlineReplacedBox", "BlockReplacedBox"):
                continue
            x, y = box.content_box_x(), box.content_box_y()
            if x < left - 1 or x + box.width > right + 1 or y < top - 1 or y + box.height > bottom + 1:
                overflow.append({"page": number, "text": getattr(box, "text", "[image]")[:100]})
    if overflow:
        raise RuntimeError(f"Content outside printable area: {overflow[:10]}")
    document.write_pdf(str(pdf_path))
    figures = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", source_text)
    manifest = {
        "source": source.name,
        "source_sha256": digest(source),
        "renderer_sha256": digest(Path(__file__).resolve()),
        "dependencies": {n: importlib.metadata.version(n) for n in (
            "mistune", "weasyprint", "pydyf", "cssselect2", "tinycss2", "tinyhtml5",
            "pyphen", "Pillow", "fonttools", "cffi", "webencodings",
        )},
        "figure_sha256": {name: digest(PAPER / name) for name in figures},
        "pages": len(document.pages),
        "content_overflow_count": len(overflow),
        "html_sha256": digest(html_path),
        "pdf_sha256": digest(pdf_path),
    }
    manifest_name = "supplement_render_manifest.json" if args.supplement else "render_manifest.json"
    (BUILD / manifest_name).write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"pdf": str(pdf_path), "pages": len(document.pages), "content_overflow_count": len(overflow)}))


if __name__ == "__main__":
    main()
