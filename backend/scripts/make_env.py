"""Creates .env from .env.example, with random passwords. An existing file is never changed."""

import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILE = ROOT / ".env"
SECRETS = ("POSTGRES_PASSWORD", "WITNESS_TOKEN")


def filled(example: str) -> str:
    for name in SECRETS:
        if f"\n{name}=\n" not in example:
            raise ValueError(f"{name} must stand in .env.example, without a value")
        example = example.replace(f"\n{name}=\n", f"\n{name}={secrets.token_urlsafe(24)}\n")
    return example


if FILE.exists():
    print(".env is already there and stays as it is")
else:
    with os.fdopen(os.open(FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        file.write(filled((ROOT / ".env.example").read_text()))
    print("created .env with random passwords")
