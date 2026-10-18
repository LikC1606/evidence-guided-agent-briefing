"""Read primary-source text for the sensor-coordinate task, with bounded output."""

import json
from pathlib import Path
import urllib.request
import xml.etree.ElementTree as ET


REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "paper/analysis/results/prior_sensor_invariance_raw"
URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC5579846/fullTextXML"


def main():
    path = OUT / "orientation_paper.xml"
    OUT.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with urllib.request.urlopen(URL, timeout=60) as response:
            body = response.read(1024 * 1024 + 1)
        assert len(body) <= 1024 * 1024
        ET.fromstring(body)
        path.write_bytes(body)
    root = ET.fromstring(path.read_bytes())
    body = root.find("body")
    excerpts = []
    for section in body.findall(".//sec"):
        title = " ".join("".join(section.find("title").itertext()).split()) if section.find("title") is not None else ""
        for para in section.findall("p"):
            text = " ".join("".join(para.itertext()).split())
            if any(term in text.lower() for term in ("rotation-invariant", "orientation-invariant", "norm", "orientation information", "scalar product")):
                excerpts.append({"section": title, "paragraph": text[:2600]})
    result = {
        "source_url": URL, "pmcid": "PMC5579846", "doi": "10.3390/s17081838",
        "title": "".join(root.find(".//article-title").itertext()),
        "excerpts": excerpts[:9], "interpretation": "Existing method, not novelty evidence for agent priors",
    }
    (OUT / "orientation_literature_read.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2)[:16000])


if __name__ == "__main__":
    main()
