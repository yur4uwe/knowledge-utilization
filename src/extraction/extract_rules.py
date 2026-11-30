"""Rule-based English energy-domain extraction using spaCy."""

import argparse
import re

import spacy
from spacy.matcher import Matcher

from src.extraction.corpus import write_jsonl
from src.extraction.schema import corpus_documents, distinct, ground


MODEL = "en_core_web_sm"
VERSION = "rules-1.2"
VOCAB = {
    "asset": r"\b(?:turbines?|generators?|rotors?|grids?|transformers?|substations?|"
             r"power plants?|reservoirs?|solar collectors?|(?:pv|solar|photovoltaic|fuel) cells?|"
             r"reactors?|dams?|batteries?|(?:transmission|power) lines?|blades?|"
             r"panels?|compressors?|heat engines?|wells?|pipes?|inverters?|sensors?)\b",
    "resource": r"\b(?:water|air|wind energy|wind|sunlight|artificial light|light|solar radiation|natural gas|coal|"
                r"biomass|biogas|uranium|hydrogen|oil|fuel(?:s)?|methane|petroleum|"
                r"sun(?:'s rays)?|wood|organic materials?)\b",
    "output": r"\b(?:electricity|(?:electric|mechanical) power|heat|steam|"
              r"(?:electrical|mechanical|thermal|chemical|kinetic) energy|energy)\b",
    "quantity": r"\b(?:temperature|voltage|current|frequency|power output|efficiency|"
                r"pressure|capacity|wind speed|flow rate|speed)\b",
    "process": r"\b(?:combustion|fission|evaporation|photosynthesis|electricity generation|"
               r"uneven heating|heating|cooling|energy storage|power generation|pumping|"
               r"drilling|transmission|gasification|fermentation)\b",
    "actor": r"\b(?:utilities|consumers?|people|operators?|homes?|"
             r"households?|industries|customers?|businesses)\b",
    "event": r"\b(?:emissions?|outages?|failures?|faults?|blackouts?|waste|"
             r"carbon dioxide|CO2|pollution)\b",
}
ASSET_CODE = re.compile(r"\b(?:BESS|GEN|INV|PANEL|TX|WT)-\d{1,5}[A-Z]?\b")
MATCHERS = {
    "uses": ["use", "require", "employ", "consume", "utilize", "need"],
    "produces": ["produce", "generate", "create", "yield", "make"],
    "regulates": ["regulate", "control", "adjust", "maintain", "change", "increase", "reduce"],
    "causes": ["cause", "drive", "force", "trigger", "enable"],
    "supplies": ["supply", "deliver", "power", "provide", "send", "transport", "transmit"],
    "monitors": ["monitor", "sense", "measure", "detect", "track"],
}
RECIPIENTS = {"actor", "asset"}
VERB_SUBJECTS = {"actor", "asset", "process", "resource", "event", "output"}


def for_argument(sentence, phrases, token, *, coordination=False):
    roots = [token, *token.conjuncts] if coordination else [token]
    resolved = []
    for root in roots:
        root_start = root.idx - sentence.start_char
        root_end = root_start + len(root)
        phrase = next((item for item in phrases if item[0] <= root_start and root_end <= item[1]), None)
        if phrase:
            resolved.append(phrase)
    return resolved


def make_matcher(nlp):
    matcher = Matcher(nlp.vocab)
    for relation, lemmas in MATCHERS.items():
        matcher.add(relation, [[{"POS": "VERB", "LEMMA": {"IN": lemmas}}]])
    matcher.add("contains", [[{"POS": "VERB", "LEMMA": {"IN": ["contain", "include"]}}]])
    matcher.add("contains", [[{"LEMMA": "consist"}, {"LOWER": "of"}]])
    matcher.add("part_of", [[{"LOWER": "part"}, {"LOWER": "of"}]])
    matcher.add("converts", [[{"POS": "VERB", "LEMMA": {"IN": ["convert", "transform"]}}]])
    return matcher


def sentence_mentions(sentence):
    phrases = []
    for entity_type, pattern in VOCAB.items():
        for match in re.finditer(pattern, sentence.text, flags=re.I):
            phrases.append((match.start(), match.end(), entity_type))
    for entity in sentence.ents:
        if entity.label_ in {"ORG", "PERSON", "QUANTITY", "PERCENT"}:
            kind = "actor" if entity.label_ in {"ORG", "PERSON"} else "quantity"
            phrases.append((entity.start_char - sentence.start_char,
                            entity.end_char - sentence.start_char, kind))
    phrases.extend((m.start(), m.end(), "asset") for m in ASSET_CODE.finditer(sentence.text))
    selected = []
    for start, end, kind in sorted(phrases, key=lambda span: (span[0], -(span[1] - span[0]))):
        if not selected or start >= selected[-1][1]:
            selected.append((start, end, kind))
    return selected


def endpoints(sentence, token_span, relation, phrases):
    text = sentence.text
    start = token_span.start_char - sentence.start_char
    end = token_span.end_char - sentence.start_char
    left = [item for item in phrases if item[1] <= start and start - item[1] <= 100]
    right = [item for item in phrases if item[0] >= end and item[0] - end <= 100]
    if relation == "converts":
        target = re.search(r"\b(?:into|to)\b", text[end:])
        if not target:
            return []
        pivot = end + target.start()
        inputs = [item for item in right if item[1] <= pivot]
        if not inputs and token_span.root.dep_ in {"ROOT", "relcl"}:
            inputs = left[-1:]
        output = next((item for item in right if item[0] > pivot), None)
        return [(inputs[0], output)] if inputs and output else []
    verb = token_span.root
    passive = next((child for child in verb.children if child.dep_ == "nsubjpass"), None)
    if passive is not None:
        prep = next((child for child in verb.children if child.dep_ == "agent" or (
            relation == "produces" and child.lower_ in {"at", "in"}
        )), None)
        agents = list(prep.children) if prep is not None else []
        if not agents:
            return []
        return [
            (agent, patient)
            for agent in for_argument(sentence, phrases, agents[0])
            for patient in for_argument(sentence, phrases, passive)
        ]
    noun_subject = next((child for child in verb.children if child.dep_ == "nsubj"), None)
    direct_object = next((child for child in verb.children if child.dep_ in {"dobj", "obj"}), None)
    if noun_subject is not None and direct_object is not None and relation != "supplies":
        subjects = for_argument(sentence, phrases, noun_subject)
        objects = for_argument(sentence, phrases, direct_object, coordination=True)
        if any(child.dep_ == "neg" for child in verb.children):
            return []
        pairs = [(subject, obj) for subject in subjects for obj in objects]
        if relation == "contains":
            return [(obj, subject) for subject, obj in pairs]
        return pairs
    if relation == "supplies" and token_span[0].lemma_ != "power":
        target = re.search(r"\b(?:to|for|with)\b", text[end:])
        if target:
            right = [item for item in right if item[0] >= end + target.end()]
        right = [item for item in right if item[2] in RECIPIENTS]
    if relation in {"contains", "part_of"}:
        left = [item for item in left if item[2] in {"asset", "process"}]
        right = [item for item in right if item[2] in {"asset", "process"}]
    else:
        left = [item for item in left if item[2] in VERB_SUBJECTS]
    if not left or not right:
        return []
    subject, obj = left[-1], right[0]
    gap = text[subject[1]:obj[0]]
    if ";" in gap or re.search(r"\b(?:not|never|without)\b", gap, re.I):
        return []
    if relation == "contains":
        return [(obj, subject)]
    return [(subject, obj)]


def extract(doc, annotated, matcher):
    rows = []
    for sent in annotated.sents:
        mentions = sentence_mentions(sent)
        for match_id, start, end in matcher(sent.as_doc()):
            relation = annotated.vocab.strings[match_id]
            span = annotated[sent.start + start:sent.start + end]
            for subject, obj in endpoints(sent, span, relation, mentions):
                row = {
                    "subject": {"text": sent.text[subject[0]:subject[1]], "type": subject[2]},
                    "object": {"text": sent.text[obj[0]:obj[1]], "type": obj[2]},
                    "relation": "part_of" if relation == "contains" else relation,
                    "evidence": sent.text.strip(),
                    "confidence": 0.65,
                }
                try:
                    rows.append(ground(doc, row, method="rules", model=MODEL, prompt_version=VERSION))
                except ValueError:
                    continue
    return distinct(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", default="data/lab13/corpus.jsonl")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    documents = corpus_documents(args.corpus, args.split)
    nlp = spacy.load(MODEL)
    matcher = make_matcher(nlp)
    rows = []
    for doc, annotated in zip(documents.values(), nlp.pipe(doc["text"] for doc in documents.values()),
                              strict=True):
        rows.extend(extract(doc, annotated, matcher))
    write_jsonl(args.output, rows)
    print(f"Saved {len(rows)} claims for {len(documents)} documents")


if __name__ == "__main__":
    main()
