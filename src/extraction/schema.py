"""Shared vocabulary, evidence validation and offset handling for Lab 13."""

import hashlib
import json
import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, RootModel

from src.extraction.corpus import read_jsonl


ENTITY_TYPES = {
    "asset": "physical equipment or infrastructure, including named facilities and grids",
    "process": "technical action or mechanism; not an object, product, or event",
    "resource": "energy input, fuel, working material or natural source",
    "output": "electricity, heat, steam or another explicitly produced/carried energy product",
    "quantity": "named measured variable, physical property or explicit value with its unit",
    "actor": "person, organization, consumer or defined group acting in the system",
    "event": "discrete occurrence, condition or outcome such as a fault or emissions",
}
RELATIONS = {
    "uses": "an asset/actor/process employs an input, equipment or named process",
    "produces": "an asset/actor/process generates a product or measurable output",
    "regulates": "the subject controls or changes the object deliberately",
    "causes": "an explicit cause or enabling factor leads to a stated effect",
    "part_of": "a physical component or named stage belongs to a wider whole, part first",
    "supplies": "the subject delivers power/material to an explicitly named recipient",
    "monitors": "the subject observes, senses or measures an explicitly named object",
    "converts": "input resource/form is transformed into an explicitly named output form",
}
EntityType = Literal["asset", "process", "resource", "output", "quantity", "actor", "event"]
Relation = Literal["uses", "produces", "regulates", "causes", "part_of", "supplies", "monitors", "converts"]
SCHEMA_VERSION = "1.1"


class Mention(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=120)
    type: EntityType


class Candidate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    subject: Mention
    relation: Relation
    object: Mention
    evidence: str = Field(min_length=1, max_length=1100)
    confidence: float = Field(ge=0, le=1, strict=True)


class Candidates(RootModel[list[Candidate]]):
    pass


ALIASES = {
    "electric power": "electricity",
    "electrical energy": "electricity",
    "solar cells": "photovoltaic cell",
    "solar cell": "photovoltaic cell",
    "photovoltaic cells": "photovoltaic cell",
    "pv cells": "photovoltaic cell",
    "pv cell": "photovoltaic cell",
    "windmills": "windmill",
    "wind turbines": "wind turbine",
    "hydroelectric power plants": "hydroelectric plant",
    "hydroelectric power plant": "hydroelectric plant",
    "hydropower plants": "hydroelectric plant",
    "hydropower plant": "hydroelectric plant",
    "nuclear power plants": "nuclear power plant",
    "generators": "generator",
    "turbines": "turbine",
    "reservoirs": "reservoir",
    "batteries": "battery",
    "transformers": "transformer",
    "power transmission lines": "transmission line",
    "transmission lines": "transmission line",
    "solar radiation": "sunlight",
    "natural-gas": "natural gas",
    "carbon dioxide (co2)": "carbon dioxide",
    "co2": "carbon dioxide",
}


def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    text = " ".join(text.replace("’", "'").replace("–", "-").split())
    text = re.sub(r"^(the|an|a)\s+", "", text)
    return ALIASES.get(text, text)


def corpus_documents(path, split=None):
    docs = read_jsonl(path)
    by_id = {doc["doc_id"]: doc for doc in docs}
    if len(by_id) != len(docs):
        raise ValueError(f"Duplicate document ID in {path}")
    for doc in docs:
        if hashlib.sha256(doc["text"].encode()).hexdigest() != doc["sha256"]:
            raise ValueError(f"Snapshot checksum changed: {doc['doc_id']}")
    return {key: doc for key, doc in by_id.items() if split is None or doc["split"] == split}


def locate(text, quote, unique=False):
    # Unicode word boundaries prevent, e.g., grounding "gas" in "biogas".
    pattern = r"(?<!\w)" + re.escape(quote) + r"(?!\w)"
    occurrences = list(re.finditer(pattern, text))
    if not occurrences or (unique and len(occurrences) != 1):
        raise ValueError(f"{'ambiguous' if occurrences else 'missing'} verbatim quote: {quote!r}")
    return occurrences[0].span()


def evidence_span(text, raw):
    """Check raw citation independently of schema success for the audit metric."""
    quote = raw.get("evidence") if isinstance(raw, dict) else None
    if not isinstance(quote, str) or not quote.strip():
        raise ValueError("missing evidence")
    return locate(text, quote.strip(), unique=True)


def ground(doc, raw, *, method, model, prompt_version):
    item = Candidate.model_validate(raw)
    start, end = evidence_span(doc["text"], raw)
    mentions = {}
    for role, mention in (("subject", item.subject), ("object", item.object)):
        left, right = locate(item.evidence, mention.text)
        mentions[role] = {
            **mention.model_dump(),
            "start": start + left,
            "end": start + right,
            "canonical": normalize(mention.text),
        }
    if mentions["subject"]["start"] < mentions["object"]["end"] and (
        mentions["object"]["start"] < mentions["subject"]["end"]
    ):
        raise ValueError("subject and object spans overlap")
    return {
        "doc_id": doc["doc_id"],
        "split": doc["split"],
        "source": doc["source"],
        "source_sha256": doc["sha256"],
        **item.model_dump(),
        **mentions,
        "evidence_start": start,
        "evidence_end": end,
        "method": method,
        "model": model,
        "prompt_version": prompt_version,
    }


def claim_key(row, *, strict=True):
    def mention_key(role):
        entity = row[role]
        if strict:
            return entity["type"], entity["start"], entity["end"]
        return entity["canonical"],

    return row["doc_id"], mention_key("subject"), row["relation"], mention_key("object")


def distinct(rows):
    return list({claim_key(row): row for row in rows}.values())


def vocabulary():
    entities = "\n".join(f"- {key}: {value}" for key, value in ENTITY_TYPES.items())
    relations = "\n".join(f"- {key}: {value}" for key, value in RELATIONS.items())
    return f"Entity types:\n{entities}\nRelations:\n{relations}"


def output_schema():
    return json.dumps(Candidates.model_json_schema(), separators=(",", ":"))
