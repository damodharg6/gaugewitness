"""Turns three official documents into short passages that can be searched and quoted.

AA26-097A     joint advisory of FBI, CISA and others about attacks that change operator displays (TLP:CLEAR)
ATT&CK ICS    MITRE's catalogue of attack techniques and mitigations for industrial systems
SP 800-82r3   NIST's guide to the security of operational technology (public domain)
"""

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from gaugewitness_ml import paths

SOURCES = paths.DATA / "advice"
TARGET = paths.CODE / "ai" / "advice"
ADVISORY = "https://www.ic3.gov/CSA/2026/260722.pdf"
NIST = "https://doi.org/10.6028/NIST.SP.800-82r3"
HEADING = re.compile(r"^(\d\.\d+(?:\.\d+)*)\.? +([A-Z](?:[^.]|\.[A-Z]){3,90})$")
LONGEST = 130  # words; longer paragraphs are cut between two sentences


def _tidy(text: str) -> str:
    text = re.sub(r"\(Citation: [^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\(https?://[^)]*\)", r"\1", text)  # keep the words of a link, drop its address
    text = re.sub(r"<[^>]+>|`", "", text)
    text = re.sub(r"\((?:New|Updated), July 22 ?, 2026 ?\)", "", text)
    text = re.sub(r"(\w)- (\w)", r"\1-\2", text)
    return re.sub(r"\s+", " ", text).strip()


def _short(text: str) -> Iterator[str]:
    part: list[str] = []
    for sentence in re.split(r"(?<=[.!?]) (?=[A-Z])", text):
        if part and sum(len(s.split()) for s in part) + len(sentence.split()) > LONGEST:
            yield " ".join(part)
            part = []
        part.append(sentence)
    if part:
        yield " ".join(part)


def _pdf_blocks(path: Path, first: int, last: int, drop: str) -> Iterator[tuple[int, str]]:
    """Paragraphs and list items with their page number. Short items stay with the sentence that opens the list."""
    held: tuple[int, str] | None = None
    for number, block in _blocks(path, first, last, drop):
        if held and len(block.split()) < 25 and not HEADING.match(block) and len(held[1].split()) < LONGEST:
            joint = " " if held[1].endswith(":") else "; "
            held = (held[0], f"{held[1]}{joint}{block.rstrip('.;,')}")
            continue
        if held:
            yield held
        held = (number, block) if block.endswith(":") else None
        if held is None:
            yield number, block
    if held:
        yield held


def _blocks(path: Path, first: int, last: int, drop: str) -> Iterator[tuple[int, str]]:
    """Page 1 is the first page of the file."""
    reader = PdfReader(path)
    begins = re.compile(r"^\s*(?:[•▪\uf0b7\uf0a7o]\s|\d+\.\s|\((?:New|Updated),)")
    for number in range(first, last + 1):
        block: list[str] = []
        for line in [*(reader.pages[number - 1].extract_text() or "").splitlines(), ""]:
            clean = line.strip()
            if re.search(drop, clean):
                continue
            ended = bool(block) and block[-1].endswith((".", ":", "?")) and len(block[-1]) < 88
            alone = HEADING.match(clean) or (len(block) == 1 and HEADING.match(block[0]))
            if (not clean or begins.match(line) or ended or alone) and block:
                yield number, " ".join(block)
                block = []
            if clean:
                block.append(re.sub(r"^\s*[•▪\uf0b7\uf0a7o]\s+", "", line).strip())


def advisory() -> Iterator[dict[str, Any]]:
    drop = r"Page \d+ of \d+|^TLP:CLEAR$|Product ID|^FBI \| CISA"
    for page, block in _pdf_blocks(SOURCES / "fbi-cisa-AA26-097A.pdf", 4, 14, drop):
        for text in _short(_tidy(block)):
            if text.startswith(("Disclaimer", "July 22, 2026", "For a downloadable")):
                continue
            if len(text.split()) >= 14 and text.count("....") == 0 and "[.]" not in text:
                yield {
                    "source": "FBI and CISA advisory AA26-097A",
                    "title": f"page {page}",
                    "url": f"{ADVISORY}#page={page}",
                    "text": text,
                }


def mitre() -> Iterator[dict[str, Any]]:
    objects = json.loads((SOURCES / "ics-attack.json").read_text())["objects"]
    live = {o["id"]: o for o in objects if not o.get("revoked") and not o.get("x_mitre_deprecated")}

    def link(o: dict[str, Any]) -> tuple[str, str]:
        ref = next(r for r in o["external_references"] if r.get("source_name", "").startswith("mitre"))
        return ref["external_id"], ref["url"]

    for o in live.values():
        if o["type"] not in ("attack-pattern", "course-of-action") or "Not Effective" in o["name"]:
            continue
        code, url = link(o)
        what = "Technique" if o["type"] == "attack-pattern" else "Mitigation"
        for text in _short(_tidy(o.get("description", ""))):
            if len(text.split()) >= 12:
                yield {
                    "source": "MITRE ATT&CK for ICS",
                    "title": f"{what} {code}, {o['name']}",
                    "url": url,
                    "text": text,
                }
    for o in live.values():
        if o["type"] != "relationship" or o["relationship_type"] != "mitigates" or not o.get("description"):
            continue
        how, against = live.get(o["source_ref"]), live.get(o["target_ref"])
        if how and against and against["type"] == "attack-pattern" and "Not Effective" not in how["name"]:
            text = _tidy(o["description"])
            if len(text.split()) >= 12:
                title = f"{how['name']} against {link(against)[0]}, {against['name']}"
                yield {
                    "source": "MITRE ATT&CK for ICS",
                    "title": title,
                    "url": link(against)[1],
                    "text": next(_short(text)),
                }


def nist() -> Iterator[dict[str, Any]]:
    drop = r"^NIST SP 800-82r3|Guide to Operational Technology|^September 2023|^\d{1,3}$|doi\.org"
    section = ""
    for page, block in _pdf_blocks(SOURCES / "nist-800-82r3.pdf", 45, 155, drop):
        found = HEADING.match(block.strip())
        if found:
            section = f"section {found[1]}, {re.sub(r'\b([A-Z]) (?=[a-z])', r'\1', found[2]).strip()}"
            continue
        for text in _short(_tidy(block)):
            if len(text.split()) >= 18 and text.count(". .") == 0 and not text.startswith(("Fig.", "Table")):
                yield {
                    "source": "NIST SP 800-82 Rev. 3",
                    "title": section or f"page {page}",
                    "url": f"{NIST}",
                    "text": text,
                }


def main() -> None:
    seen: set[str] = set()
    passages: list[dict[str, Any]] = []
    for passage in (*advisory(), *mitre(), *nist()):
        if passage["text"] not in seen:
            seen.add(passage["text"])
            passages.append({"id": len(passages) + 1, **passage})
    TARGET.mkdir(exist_ok=True)
    (TARGET / "passages.json").write_text(json.dumps(passages, ensure_ascii=False, indent=0) + "\n")
    count: dict[str, int] = {}
    for p in passages:
        count[p["source"]] = count.get(p["source"], 0) + 1
    print(count, sum(len(p["text"].split()) for p in passages) // len(passages), "words on average")


if __name__ == "__main__":
    main()
