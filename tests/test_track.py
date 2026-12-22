import tempfile
from pathlib import Path

import numpy as np
import yaml
from shapely.geometry import Point, Polygon

from random_track_generator import generate_track


def test_save_invictasim():
    track = generate_track("medium", seed=0)
    with tempfile.TemporaryDirectory() as d:
        for name in ("a", "b"):
            track.save(d, "invictasim", name=name)
        assert sorted(p.name for p in Path(d).iterdir()) == ["a.yaml", "b.yaml"]
        data = yaml.safe_load((Path(d) / "a.yaml").read_text())["track"]

    assert data["start_position"] == [0, 0]
    assert data["timing_line"] == [[0, -5], [0, 5]]
    by_color = {}
    for x, y, color in data["cones"]:
        by_color.setdefault(color, []).append([x, y])
    assert by_color["blue_cone"] == track.cones_left.tolist()
    assert by_color["yellow_cone"] == track.cones_right.tolist()
    assert by_color["large_orange_cone"] == [[7.68, 4], [7.68, -4]]
    # Driving along +x from the origin: blue on the left (+y), yellow on the right (-y)
    assert min(by_color["blue_cone"], key=lambda c: c[0]**2 + c[1]**2)[1] > 0
    assert min(by_color["yellow_cone"], key=lambda c: c[0]**2 + c[1]**2)[1] < 0


def test_follows_rules():
    for preset in ("small", "medium", "large"):
        for seed in range(15):
            left, right = generate_track(preset, seed=seed).as_tuple()
            outer, inner = Polygon(left), Polygon(right)
            width = min([Point(c).distance(inner.exterior) for c in left]
                        + [Point(c).distance(outer.exterior) for c in right])
            assert width >= 3, (preset, seed, width)
            # The centerline is halfway between both edges. Cones cut corners, so allow 2%
            length = (outer.length + inner.length) / 2
            assert 200 * 0.98 <= length <= 500, (preset, seed, length)


def test_seed_is_reproducible():
    a, b = generate_track("small", seed=3), generate_track("small", seed=3)
    assert np.array_equal(a.cones_left, b.cones_left)
    assert np.array_equal(a.cones_right, b.cones_right)


def test_impossible_parameters_raise():
    try:
        generate_track(n_points=15, n_regions=3, min_bound=0., max_bound=20., seed=0)
    except RuntimeError:
        return
    raise AssertionError("expected RuntimeError")


if __name__ == "__main__":
    test_save_invictasim()
    test_follows_rules()
    test_seed_is_reproducible()
    test_impossible_parameters_raise()
