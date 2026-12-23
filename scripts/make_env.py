"""Creates .env with random passwords. An existing file is never changed."""

import os
import secrets
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / ".env"
TEXT = f"""# Only for this computer. Git ignores this file.
POSTGRES_PASSWORD={secrets.token_urlsafe(24)}
WITNESS_TOKEN={secrets.token_urlsafe(24)}
# A language model for the reports, for example Ollama on this computer:
# WITNESS_LLM_URL=http://host.docker.internal:11434
# WITNESS_LLM_MODEL=qwen3:4b-instruct
WITNESS_LLM_URL=
WITNESS_LLM_MODEL=
"""

if FILE.exists():
    print(".env is already there and stays as it is")
else:
    with os.fdopen(os.open(FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        file.write(TEXT)
    print("created .env with random passwords")
