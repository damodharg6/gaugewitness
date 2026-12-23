"""Settings of the services. Values come from environment variables that start with WITNESS_."""

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from gaugewitness.domain.judge import Settings as JudgeSettings
from gaugewitness.domain.trust import Face


class Site(BaseModel):
    """One watched gauge: which tag it belongs to, where it is in the picture and what the installation measured."""

    name: str
    tag: str
    unit: str
    low: float = 0.0
    high: float
    box: tuple[float, float, float, float] | None = None
    face: list[tuple[float, float]] | None = Field(default=None, min_length=6, max_length=6)  # see `install`
    offset: float = 0.0
    gauge_error: float = Field(gt=0)

    def marked(self) -> Face | None:
        return Face.of(self.face) if self.face else None

    def judge(self) -> JudgeSettings:
        return JudgeSettings(gauge_error=self.gauge_error, offset=self.offset)


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WITNESS_", extra="ignore")

    nats: str = "nats://127.0.0.1:4222"
    database: SecretStr = SecretStr("")
    camera: str = "http://127.0.0.1:8031/camera.jpg"
    opcua: str = "opc.tcp://127.0.0.1:4840/plant"
    folder: str = "Boiler"
    site: Path = Path("site.json")
    models: Path = Path("models")
    advice: Path = Path("advice")
    web: Path | None = None
    llm_url: str = ""
    llm_model: str = ""
    metrics_port: int = 9100
    host: str = "127.0.0.1"
    port: int = 8030
    token: SecretStr = SecretStr("")  # needed to answer an incident

    def load_site(self) -> Site:
        facts: dict[str, Any] = json.loads(self.site.read_text())
        return Site(**facts)
