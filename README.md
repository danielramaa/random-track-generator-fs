# Random Track Generator

![PyPI](https://img.shields.io/pypi/v/random-track-generator)
![Python](https://img.shields.io/badge/python-%3E%3D3.11-blue)
![License](https://img.shields.io/badge/license-MIT-green)

<p align="center">
  <img src="img/extend.png" width="45%" />
  <img src="img/expand.png" width="45%" />
</p>

Generate random, rules-compliant tracks for Formula Student Driverless competitions. Creates realistic tracks with proper track width, cone spacing, and corner radii using Voronoi diagram-based generation.

Developed by [Formula Student Team Delft](https://fsteamdelft.nl) for use with [FSSIM](https://github.com/AMZ-Driverless/fssim) and [FSDS](https://github.com/FS-Driverless/Formula-Student-Driverless-Simulator).

## How It Works

Tracks are generated using bounded Voronoi diagrams from uniformly sampled points. Regions are selected using one of three modes (**Expand**, **Extend**, or **Random**), then interpolated with cubic splines to create smooth, realistic racing lines.

<p align="center">
  <img src="img/voronoi.png" width="50%" />
</p>

## Installation

```bash
pip install random-track-generator
```

## Usage

### Generate a random track

```python
from random_track_generator import generate_track

# Use preset parameters
track = generate_track("small")
track = generate_track("medium")
track = generate_track("large", seed=42)

# Or set parameters manually
track = generate_track(
    n_points=60,       # Voronoi points
    n_regions=20,      # Regions to select
    min_bound=0.,      # Minimum x/y bound [m]
    max_bound=150.,    # Maximum x/y bound [m]
    mode="extend",     # Generation mode
    seed=42            # Optional: for reproducibility
)

cones_left, cones_right = track.as_tuple()
```

#### Generation Modes

- **`"expand"`** - Selects nearest neighbors for roundish tracks
- **`"extend"`** - Selects regions along a random line for elongated tracks
- **`"random"`** - Randomly selects regions for large, irregular tracks


#### Rules compliance

Generated tracks follow the trackdrive layout in Formula Student Rules 2027, D 8.1: at least 3 m wide, room for a 9 m turning diameter, straights of at most 80 m and laps of 200 to 500 m.

> **Note:** Not all parameter combinations can produce such a track. `generate_track` raises a `RuntimeError` if it finds none.

### Load a preset track

```python
from random_track_generator import load_track

track = load_track("FSG")                       # FSG and FSI available
cones_left, cones_right = track.as_tuple()
```

### Save to file

```python
track.save("output/", sim_type="fssim")         # YAML for FSSIM
track.save("output/", sim_type="fsds")          # CSV for FSDS
track.save("output/", sim_type="gpx", 
           lat_offset=51.19, lon_offset=5.32)   # GPX with coordinates
track.save("output/", sim_type="invictasim",
           name="random_01")                    # YAML for invictasim
```

Files are called `random_track` unless you pass `name`. The output folder must already exist.

Generate several invictasim tracks at once:

```python
for i in range(10):
    generate_track("medium").save("output/", sim_type="invictasim", name=f"random_{i:02d}")
```

### Generate and view tracks

[`make_tracks.py`](make_tracks.py) opens a menu to choose the track size, number of tracks, output format and rules. Tracks are saved to `output/`, each with a PNG image, and shown as plots. Run it from the repository root:

```bash
python3 -m venv .venv
.venv/bin/pip install -e . matplotlib
.venv/bin/python make_tracks.py
```

Every run makes new tracks. File names hold the size and seed: `generate_track("medium", seed=323669)` gives `medium_323669` again, if the rules are the same.

## Credits

Based on Ian Hudson's [Race-Track-Generator](https://github.com/I-Hudson/Race-Track-Generator).
