"""Bounded primary read for the nearest data-science agent comparison."""

from html.parser import HTMLParser
import json
from pathlib import Path
import re
import urllib.request


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "paper/analysis/results/prior_science_agent_literature"
URL = "https://arxiv.org/html/2402.17453"


class BodyText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        if tag in ("p", "h1", "h2", "h3", "h4", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, value):
        if not self.skip:
            self.parts.append(value)


def main():
    OUT.mkdir(exist_ok=True)
    path = OUT / "ds_agent.html"
    if not path.exists():
        with urllib.request.urlopen(URL, timeout=60) as response:
            body = response.read(3 * 1024**2 + 1)
        assert len(body) <= 3 * 1024**2
        path.write_bytes(body)
    parser = BodyText()
    parser.feed(path.read_text())
    paragraphs = [" ".join(p.split()) for p in "".join(parser.parts).split("\n") if p.strip()]
    (OUT / "ds_agent.txt").write_text("\n\n".join(paragraphs) + "\n")
    title = re.search(r"<title>(.*?)</title>", path.read_text(), re.DOTALL)
    excerpts = []
    for i, paragraph in enumerate(paragraphs):
        if any(word in paragraph.lower() for word in ("case retrieval", "case-based", "case base", "ablation", "retriev")):
            excerpts.append({"paragraph_index": i, "text": paragraph[:2100]})
    result = dict(url=URL, title=title.group(1) if title else "unknown", paragraphs=len(paragraphs), excerpts=excerpts)
    (OUT / "ds_agent_read.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({**result, "excerpts": excerpts[:12]}, indent=2)[:12500])


if __name__ == "__main__":
    main()
