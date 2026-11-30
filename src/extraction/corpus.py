"""Snapshot public source paragraphs for Lab 13; offsets refer to this snapshot."""

import argparse
import hashlib
import json
import random
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import requests


EIA = "https://www.eia.gov/energyexplained/"
DOE = "https://www.energy.gov/"
SOURCES = {
    "eia_electricity": EIA + "electricity/",
    "eia_generation": EIA + "electricity/how-electricity-is-generated.php",
    "eia_delivery": EIA + "electricity/delivery-to-consumers.php",
    "eia_storage": EIA + "electricity/energy-storage-for-electricity-generation.php",
    "eia_hydro": EIA + "hydropower/",
    "eia_wind": EIA + "wind/",
    "eia_wind_types": EIA + "wind/types-of-wind-turbines.php",
    "eia_wind_geography": EIA + "wind/where-wind-power-is-harnessed.php",
    "eia_solar": EIA + "solar/",
    "eia_pv": EIA + "solar/photovoltaics-and-electricity.php",
    "eia_solar_thermal": EIA + "solar/solar-thermal-power-plants.php",
    "eia_geothermal": EIA + "geothermal/",
    "eia_geothermal_use": EIA + "geothermal/use-of-geothermal-energy.php",
    "eia_biomass": EIA + "biomass/",
    "eia_biogas": EIA + "biomass/landfill-gas-and-biogas.php",
    "eia_nuclear": EIA + "nuclear/",
    "eia_reactors": EIA + "nuclear/nuclear-power-plants.php",
    "doe_hydro": DOE + "cmei/water/how-hydropower-works",
    "doe_pumped": DOE + "cmei/water/pumped-storage-hydropower",
    "doe_wind": DOE + "cmei/systems/how-do-wind-turbines-work",
    "doe_solar": DOE + "cmei/systems/solar-photovoltaic-technology-basics",
    "doe_fuel_cells": DOE + "cmei/fuels/fuel-cells",
}
SEED = 13
DOMAIN_WORDS = re.compile(
    r"electric|energy|power|turbine|reactor|hydro|solar|wind|grid|fuel|"
    r"generator|reservoir|battery|geothermal|biomass|voltage",
    re.I,
)


class Article(HTMLParser):
    def __init__(self, eia):
        super().__init__(convert_charrefs=True)
        self.eia = eia
        self.active = False
        self.done = False
        self.depth = 0
        self.paragraph = None
        self.paragraphs = []
        self.in_title = False
        self.title_closed = False
        self.title = ""

    def handle_starttag(self, tag, attrs):
        if tag == "title" and not self.title_closed:
            self.in_title = True
        if self.done:
            return
        if not self.active:
            classes = dict(attrs).get("class", "").split()
            if (self.eia and tag == "div" and "article-content" in classes) or (
                not self.eia and tag == "article"
            ):
                self.active = True
                self.depth = 1
            return
        if tag == ("div" if self.eia else "article"):
            self.depth += 1
        if tag == "p":
            self.paragraph = []

    def handle_endtag(self, tag):
        if tag == "title" and self.in_title:
            self.in_title = False
            self.title_closed = True
        if not self.active:
            return
        if tag == "p" and self.paragraph is not None:
            self.paragraphs.append(" ".join("".join(self.paragraph).split()))
            self.paragraph = None
        if tag == ("div" if self.eia else "article"):
            self.depth -= 1
            if self.depth == 0:
                self.active = False
                self.done = True

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.paragraph is not None:
            self.paragraph.append(data)


def snapshot(item):
    doc_id, url = item
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    parser = Article(doc_id.startswith("eia_"))
    parser.feed(response.text)
    version = next((p for p in parser.paragraphs if "last updated" in p.lower()), "")
    paragraphs = list(dict.fromkeys(
        p for p in parser.paragraphs
        if 100 <= len(p) <= 1100 and p != version and DOMAIN_WORDS.search(p)
    ))[:6]
    if len(paragraphs) < 2:
        raise ValueError(f"{doc_id}: insufficient article paragraphs at {response.url}")
    text = "\n\n".join(paragraphs)
    return {
        "doc_id": doc_id,
        "title": " ".join(parser.title.split()),
        "source": response.url,
        "publisher": "U.S. Energy Information Administration" if parser.eia
        else "U.S. Department of Energy",
        "publication_version": version,
        "retrieved": date.today().isoformat(),
        "sha256": hashlib.sha256(text.encode()).hexdigest(),
        "language": "en",
        "text": text,
    }


def write_jsonl(path, rows):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
    temporary.replace(path)


def read_jsonl(path):
    with Path(path).open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="data/lab13/corpus.jsonl")
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=8) as pool:
        documents = list(pool.map(snapshot, SOURCES.items()))
    shuffled = [doc["doc_id"] for doc in documents]
    random.Random(SEED).shuffle(shuffled)
    test = set(shuffled[:8])
    for doc in documents:
        doc["split"] = "test" if doc["doc_id"] in test else "dev"
    write_jsonl(args.output, documents)
    print(f"Saved {len(documents)} documents ({len(test)} test)")


if __name__ == "__main__":
    main()
