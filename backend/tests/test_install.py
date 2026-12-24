import pytest
from gaugewitness.ports import Seen
from gaugewitness.services.config import Site
from gaugewitness.services.install import InstallationError, Pair, measure
from test_trust import rows

NEW = Site(name="Boiler room", tag="P", unit="bar", high=2.5, gauge_error=1)


def pair(share: float, screen: float, doubt: float = 0.004) -> Pair:
    return Pair(Seen(rows(share), [doubt] * 7, share), screen)


def test_the_installation_measures_the_constant_difference() -> None:
    site = measure(NEW, [pair(0.40 + 0.001 * i, 2.5 * (0.40 + 0.001 * i) - 0.03) for i in range(20)])
    assert site.offset == pytest.approx(0.03, abs=1e-4)
    assert site.gauge_error == pytest.approx(0.02)  # never better than a real gauge
    assert site.face is not None
    assert site.marked() is not None


def test_a_large_difference_is_not_called_normal() -> None:
    with pytest.raises(InstallationError, match="find out why first"):
        measure(NEW, [pair(0.4, 0.7)] * 10)


def test_a_camera_that_cannot_see_is_refused() -> None:
    with pytest.raises(InstallationError, match="0 of 10 pictures"):
        measure(NEW, [pair(0.4, 1.0, doubt=0.2)] * 10)


def test_a_covered_lens_is_not_installed() -> None:
    dark = Pair(Seen(rows(0.4), [0.004] * 7, 0.4, clear=False), 1.0)
    with pytest.raises(InstallationError, match="covered"):
        measure(NEW, [dark] * 10)
