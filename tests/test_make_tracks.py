import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import matplotlib
matplotlib.use("Agg")

sys.path.insert(0, str(Path(__file__).parents[1]))
import make_tracks


def run_menu(*answers):
    """ Runs the menu with these answers and returns the names of the files it made. """
    with tempfile.TemporaryDirectory() as d, patch("builtins.input", side_effect=answers), \
            patch.object(make_tracks, "OUT", Path(d)):
        make_tracks.main()
        return sorted(p.name for p in Path(d).iterdir())


def test_menu_generates_chosen_size_count_and_format():
    # Size small, invalid counts then 2, format fsds, generate, quit
    files = run_menu("2", "1", "3", "abc", "0", "2", "4", "3", "1", "6")
    assert len(files) == 4
    assert all(f.startswith("small_") for f in files)
    assert [Path(f).suffix for f in files] == [".csv", ".png"] * 2


def test_menu_generates_every_format():
    for answers, suffix in ((["1"], ".yaml"), (["2"], ".yaml"), (["3"], ".csv"), (["4", "51.2", "-5"], ".gpx")):
        files = run_menu("3", "1", "4", *answers, "1", "6")
        assert sorted(Path(f).suffix for f in files) == sorted([".png", suffix])


def test_menu_changes_and_resets_rules():
    generator = make_tracks.track_generator
    # Width 4, radius nan (refused) then 5, shortest lap 600 (above longest, refused)
    run_menu("5", "1", "4", "6", "nan", "5", "3", "600", "8", "6")
    assert generator.TRACK_WIDTH == 4
    assert generator.CURVATURE_THRESHOLD == 1 / 5
    assert generator.MIN_LAP_LENGTH == 200
    run_menu("5", "7", "8", "6")
    assert generator.TRACK_WIDTH == 3.5
    assert generator.CURVATURE_THRESHOLD == 1 / 3.75


if __name__ == "__main__":
    test_menu_generates_chosen_size_count_and_format()
    test_menu_generates_every_format()
    test_menu_changes_and_resets_rules()
