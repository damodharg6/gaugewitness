"""The simulated plant as a program: an OPC UA server with all tags, a network camera, and a door for attackers.

opc.tcp://…:4840/plant      60 tags, read only, as a control system offers them
http://…:8031/camera.jpg    the camera in front of the gauge
http://…:8031/attack …      only for experiments
"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from pathlib import Path

import uvicorn
from asyncua import ua
from asyncua.common.node import Node
from asyncua.server import Server
from fastapi import FastAPI, Response
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from gaugewitness_plant.dials import FixedCamera
from gaugewitness_plant.plant import TOP, Plant
from gaugewitness_plant.story import Story
from gaugewitness_plant.tamper import Fault, Lie

log = logging.getLogger("plant")
SPACE = "urn:gaugewitness:plant"
# Sensible amounts: bar for a shift, bar a minute for a drift, a factor for a scale
AMOUNTS = {Lie.FREEZE: 0.0, Lie.REPLAY: 0.0, Lie.SHIFT: -0.3, Lie.DRIFT: 0.1, Lie.SCALE: 0.8}


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PLANT_")

    story: Path = Path(__file__).parent / "story.npz"
    opcua: str = "opc.tcp://0.0.0.0:4840/plant"
    host: str = "127.0.0.1"
    port: int = 8031
    camera_seed: int = 104
    camera_tilt: float = 0.08
    camera_dirt: float = Field(default=0.0, ge=0, le=1)


class AttackOrder(BaseModel):
    kind: Lie
    amount: float | None = Field(None, ge=-2.5, le=2.5)


class FaultOrder(BaseModel):
    kind: Fault


async def _serve_tags(url: str, plant: Plant) -> tuple[Server, dict[str, Node]]:
    server = Server()
    await server.init()
    server.set_endpoint(url)
    server.set_server_name("Boiler test plant (simulated)")
    server.set_security_policy([ua.SecurityPolicyType.NoSecurity])
    space = await server.register_namespace(SPACE)
    folder = await server.nodes.objects.add_folder(space, "Boiler")
    nodes = {n: await folder.add_variable(space, n, v, ua.VariantType.Double) for n, v in plant.now.screen.items()}
    return server, nodes


def build(config: Config) -> FastAPI:
    camera = FixedCamera(config.camera_seed, top=TOP, unit="bar", tilt=config.camera_tilt, hard=config.camera_dirt)
    plant = Plant(Story.load(config.story), camera)

    async def run(nodes: dict[str, Node]) -> None:
        clock = asyncio.get_running_loop()
        due = clock.time()
        while True:
            due += 1
            await asyncio.sleep(max(0.0, due - clock.time()))
            now = plant.tick()
            for name, value in now.screen.items():
                await nodes[name].write_value(value)

    @contextlib.asynccontextmanager
    async def life(_: FastAPI) -> AsyncIterator[None]:
        server, nodes = await _serve_tags(config.opcua, plant)
        async with server:
            work = asyncio.create_task(run(nodes))
            log.info("the plant runs: %s", config.opcua)
            yield
            work.cancel()

    app = FastAPI(title="Simulated plant", lifespan=life)

    @app.get("/camera.jpg", response_class=Response)
    def picture() -> Response:
        return Response(plant.picture(), media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/state")
    def state() -> dict[str, object]:
        return {"second": plant.now.second, "true": plant.now.true, **plant.state}

    @app.post("/attack", status_code=202)
    def attack(order: AttackOrder) -> dict[str, str | None]:
        plant.attack(order.kind, AMOUNTS[order.kind] if order.amount is None else order.amount)
        return plant.state

    @app.post("/fault", status_code=202)
    def fault(order: FaultOrder) -> dict[str, str | None]:
        plant.fault(order.kind)
        return plant.state

    @app.delete("/attack", status_code=202)
    def heal() -> dict[str, str | None]:
        plant.heal()
        return plant.state

    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("asyncua").setLevel(logging.WARNING)
    config = Config()
    uvicorn.run(build(config), host=config.host, port=config.port, log_level="warning")


if __name__ == "__main__":
    main()
