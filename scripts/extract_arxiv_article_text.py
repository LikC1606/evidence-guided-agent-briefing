#!/usr/bin/env python3
"""Extract reproducible plain text from an arXiv HTML article node."""

from __future__ import annotations

import argparse
import re
from html.parser import HTMLParser
from pathlib import Path


BLOCK_TAGS = {
    "abstract",
    "article",
    "blockquote",
    "br",
    "caption",
    "dd",
    "div",
    "dt",
    "figcaption",
    "figure",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "li",
    "p",
    "section",
    "table",
    "td",
    "th",
    "tr",
}
SKIP_TAGS = {"script", "style", "svg"}


class ArticleTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.article_depth = 0
        self.skip_depth = 0
        self.math_depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "article":
            self.article_depth += 1
        if not self.article_depth:
            return
        if tag in SKIP_TAGS:
            self.skip_depth += 1
            return
        if tag == "math":
            self.math_depth += 1
            alttext = attributes.get("alttext")
            if alttext:
                self.parts.extend([" ", alttext, " "])
            return
        if not self.skip_depth and not self.math_depth and tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if not self.article_depth:
            return
        if tag in SKIP_TAGS and self.skip_depth:
            self.skip_depth -= 1
        elif tag == "math" and self.math_depth:
            self.math_depth -= 1
        elif not self.skip_depth and not self.math_depth and tag in BLOCK_TAGS:
            self.parts.append("\n")
        if tag == "article":
            self.article_depth -= 1

    def handle_data(self, data: str) -> None:
        if self.article_depth and not self.skip_depth and not self.math_depth:
            self.parts.append(data)


def normalized_text(parts: list[str]) -> str:
    text = "".join(parts).replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    output: list[str] = []
    blank = False
    for line in lines:
        if line:
            output.append(line)
            blank = False
        elif output and not blank:
            output.append("")
            blank = True
    while output and not output[-1]:
        output.pop()
    return "\n".join(output) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_html", type=Path)
    parser.add_argument("output_text", type=Path)
    args = parser.parse_args()

    extractor = ArticleTextExtractor()
    extractor.feed(args.input_html.read_text(encoding="utf-8"))
    text = normalized_text(extractor.parts)
    if not text.startswith("PMLBmini: A Tabular Classification Benchmark Suite"):
        raise SystemExit("article title was not found at the start of extracted text")
    if len(text) < 50_000:
        raise SystemExit(f"extracted article is unexpectedly short: {len(text)} bytes")
    args.output_text.parent.mkdir(parents=True, exist_ok=True)
    args.output_text.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
