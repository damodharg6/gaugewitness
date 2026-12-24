import asyncio
import io
import socket
import threading
import time
from collections.abc import Iterator

import httpx
import numpy as np
import pytest
import uvicorn
from asyncua import ua
from asyncua.client import Client
from gaugewitness.adapters.plant_io import HttpCamera, OpcUaTags
from gaugewitness_plant.dials import FixedCamera
from gaugewitness_plant.plant import COPY, WATCHED, Plant
from gaugewitness_plant.simulator import Config, build
from gaugewitness_plant.story import Story
from gaugewitness_plant.tamper import Fault, Lie
from PIL import Image

SENSORS = (WATCHED, COPY, "P1_TIT01")


@pytest.fixture(scope="module")
def story() -> Story:
    calm = np.stack([1.1 + 0.01 * np.sin(np.arange(300) / 9), np.full(300, 9900.0), np.full(300, 40.0)], 1)
    push = np.stack([np.linspace(1.1, 1.6, 200), np.linspace(9900, 10100, 200), np.full(200, 41.0)], 1)
    return Story(SENSORS, np.concatenate([calm, push]).astype(np.float32), 300, 300, 500, "made for tests")


@pytest.fixture
def plant(story: Story) -> Plant:
    plant = Plant(story, FixedCamera(104, top=2.5, unit="bar"))
    for _ in range(200):
        plant.tick()
    return plant


def test_without_an_attack_the_screen_tells_the_truth(plant: Plant) -> None:
    for _ in range(150):  # over the end of the calm part, which starts again
        now = plant.tick()
        assert now.screen[WATCHED] == pytest.approx(now.true)
        assert now.true < 1.12


def test_a_hidden_attack_moves_the_needle_but_not_the_screen_or_its_copy(plant: Plant) -> None:
    plant.attack(Lie.FREEZE, 0)
    for _ in range(190):
        now = plant.tick()
    assert now.true > 1.5
    assert now.screen[WATCHED] < 1.13
    assert now.screen[COPY] == pytest.approx(9900, abs=1)


def test_an_old_film_hides_a_climb_that_the_screen_shows(plant: Plant) -> None:
    plant.fault(Fault.OLD_FILM)
    for _ in range(190):
        now = plant.tick()
    assert now.true > 1.5
    assert now.screen[WATCHED] == pytest.approx(now.true)
    assert plant.state == {"screen": None, "camera": "old_film"}


def test_the_plant_is_calm_again_after_a_trick(plant: Plant) -> None:
    plant.attack(Lie.FREEZE, 0)
    for _ in range(150):
        plant.tick()
    plant.heal()
    for _ in range(100):
        now = plant.tick()
        assert now.true < 1.12
        assert now.screen[WATCHED] == pytest.approx(now.true)


def test_the_attack_ends_with_the_story(plant: Plant) -> None:
    plant.attack(Lie.REPLAY, 0)
    for _ in range(220):
        now = plant.tick()
    assert plant.state == {"screen": None, "camera": None}
    assert now.screen[WATCHED] == pytest.approx(now.true)


def test_pictures(plant: Plant) -> None:
    first = plant.picture()
    plant.tick()
    assert plant.picture() != first  # a live camera
    plant.fault(Fault.STILL)
    still = plant.picture()
    plant.tick()
    assert plant.picture() == still
    plant.fault(Fault.COVERED)
    plant.tick()
    dark = np.asarray(Image.open(io.BytesIO(plant.picture())))
    assert dark.mean() < 70


def test_a_story_can_be_saved(story: Story, tmp_path) -> None:  # type: ignore[no-untyped-def]  # noqa: ANN001
    story.save(tmp_path / "s.npz")
    again = Story.load(tmp_path / "s.npz")
    assert np.array_equal(again.values, story.values)
    assert (again.sensors, again.push_start) == (story.sensors, 300)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def running(story: Story, tmp_path_factory: pytest.TempPathFactory) -> Iterator[Config]:
    path = tmp_path_factory.mktemp("plant") / "story.npz"
    story.save(path)
    config = Config(story=path, opcua=f"opc.tcp://127.0.0.1:{_free_port()}/plant", port=_free_port())
    server = uvicorn.Server(uvicorn.Config(build(config), host="127.0.0.1", port=config.port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(200):
        if server.started:
            break
        time.sleep(0.05)
    yield config
    server.should_exit = True
    thread.join(10)


def test_the_witness_can_read_the_real_protocol(running: Config) -> None:
    async def run() -> tuple[dict[str, float], bytes]:
        tags = OpcUaTags(running.opcua, "Boiler")
        await tags.open()
        camera = HttpCamera(f"http://127.0.0.1:{running.port}/camera.jpg", timeout=5)
        try:
            return await tags.read(), await camera.picture()
        finally:
            await tags.close()
            await camera.close()

    values, picture = asyncio.run(run())
    assert set(values) == set(SENSORS)
    assert 1.0 < values[WATCHED] < 1.2
    assert Image.open(io.BytesIO(picture)).size == (224, 224)


def test_nobody_can_write_to_the_plant_over_opc_ua(running: Config) -> None:
    async def run() -> None:
        async with Client(running.opcua) as client:
            for folder in await client.nodes.objects.get_children():
                if (await folder.read_browse_name()).Name == "Boiler":
                    node = (await folder.get_variables())[0]
                    await node.write_value(9.9, ua.VariantType.Double)

    with pytest.raises(ua.UaStatusCodeError):
        asyncio.run(run())


def test_attack_and_heal_over_http(running: Config) -> None:
    base = f"http://127.0.0.1:{running.port}"
    assert httpx.post(f"{base}/attack", json={"kind": "shift", "amount": -0.3}).json()["screen"] == "shift"
    assert httpx.post(f"{base}/attack", json={"kind": "explode"}).status_code == 422
    assert httpx.request("DELETE", f"{base}/attack").json()["screen"] is None
