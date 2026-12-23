"""Downloads everything that is not in the repository. Each address names one exact version, and each file is checked.

Files that are already there and correct are kept, so an interrupted download can simply be started again.
"""

import hashlib
import shutil
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from huggingface_hub import snapshot_download

from gaugewitness_ml import paths

HAI = "https://media.githubusercontent.com/media/icsdataset/hai/2a814cebc9a66b06c9e5cd545e2d72e65d383737/hai-23.05"
ATTACK = "https://raw.githubusercontent.com/mitre-attack/attack-stix-data/f59b03ecf828579d5f9e93683ce25b7e2e5fd9d7"
HUB = "https://huggingface.co"
PHOTOS = ("denys-cherniavskyi/open-gauge-keypoints", "5f196b48f46ad0fee805e856f836d54015be32c9")


@dataclass(frozen=True, slots=True)
class File:
    place: str  # inside the data folder
    url: str
    sha256: str


SEARCH_NETWORKS = (  # the program uses the first one; the others are only for the comparison
    (
        "bge",
        "Xenova/bge-small-en-v1.5",
        "ea104dacec62c0de699686887e3f920caeb4f3e3",
        "6c9c6101a956d62dfb5e7190c538226c0c5bb9cb27b651234b6df063ee7dbfe4",
        "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
    ),
    (
        "arctic",
        "Snowflake/snowflake-arctic-embed-s",
        "e596f507467533e48a2e17c007f0e1dacc837b33",
        "f93ff225320628d2e88baf2a395cae791b0e3b27edf5c70bf7b312a4d3260c14",
        "91f1def9b9391fdabe028cd3f3fcc4efd34e5d1f08c3bf2de513ebb5911a1854",
    ),
    (
        "minilm",
        "Xenova/all-MiniLM-L6-v2",
        "751bff37182d3f1213fa05d7196b954e230abad9",
        "afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1",
        "da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0",
    ),
)

FILES = (
    *(
        File(f"hai/{name}.csv", f"{HAI}/{name}.csv", mark)
        for name, mark in (
            ("hai-train1", "53007b0ba604fbf338e7ac2e08cd81d874b5d1388f3aecb213ddcba5bf2bec4a"),
            ("hai-train2", "0e520e82bf78a661ab19ce4967f3c766bd809820f457a9c90c365102d4534c56"),
            ("hai-train3", "bfcec2dc05adea103e7491546b0e28268faaa26d3cc717d10f4595c94b81e85d"),
            ("hai-train4", "56658c83657d42a65db982b864362e0d0ffeb96d1f7b357d5e76e3a5c522d940"),
            ("hai-test1", "78c7f1d4de1f2ab9ccc2f8c719f80f831033543adb0c81d0d78f84f40838d4be"),
            ("hai-test2", "b2b8dd295aefd87e39260fe43cb4c73ee86d6264b0ac4b0761e7efb0c2b545c3"),
            ("label-test1", "eaf69edb9c5834bc393afd7bf658b5e408d34fd7bfc3261f80516765fb818fbc"),
            ("label-test2", "8090c44981176e39b0f01a7126a80248ac0b93355c00f9db4d4e2f2106452b92"),
        )
    ),
    File(
        "advice/fbi-cisa-AA26-097A.pdf",
        "https://www.ic3.gov/CSA/2026/260722.pdf",
        "edffdfc352331c3b793b0815108982b7da89f1bceccab694341e14c7afc8636f",
    ),
    File(
        "advice/nist-800-82r3.pdf",
        "https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-82r3.pdf",
        "608f554514d381853e24e0b33123b7080fbd757826f460032690aade63394616",
    ),
    File(
        "advice/ics-attack.json",
        f"{ATTACK}/ics-attack/ics-attack.json",
        "3f6448369f9135ade84ff6437479441530d0b262f910dca991879a7146b524ff",
    ),
    *(
        File(f"models/{folder}/{file.rsplit('/', 1)[-1]}", f"{HUB}/{repo}/resolve/{version}/{file}", mark)
        for folder, repo, version, network, words in SEARCH_NETWORKS
        for file, mark in (("onnx/model_quantized.onnx", network), ("tokenizer.json", words))
    ),
)


def fingerprint(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def fetch(file: File, folder: Path) -> None:
    """Writes to a second name first, so that a broken download is never taken for a finished one."""
    target = folder / file.place
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(f"{target.suffix}.part")
    ask = urllib.request.Request(file.url, headers={"User-Agent": "Mozilla/5.0"})  # noqa: S310 - only https above
    with urllib.request.urlopen(ask, timeout=60) as answer, part.open("wb") as out:  # noqa: S310
        shutil.copyfileobj(answer, out, 1 << 20)
    if fingerprint(part) != file.sha256:
        part.unlink()
        raise ValueError(f"{file.url} is not the file that was used in the experiments")
    part.replace(target)


def missing(folder: Path) -> Iterator[File]:
    for file in FILES:
        target = folder / file.place
        if not target.exists() or fingerprint(target) != file.sha256:
            yield file


def main() -> None:
    for file in missing(paths.DATA):
        print("downloading", file.place, flush=True)
        fetch(file, paths.DATA)
    repo, version = PHOTOS
    snapshot_download(
        repo,
        repo_type="dataset",
        revision=version,
        local_dir=paths.PHOTOS,
        allow_patterns=["README.md", "attribution.csv", "labels.jsonl", "images/*"],
    )
    print("all data is in", paths.DATA)


if __name__ == "__main__":
    main()
