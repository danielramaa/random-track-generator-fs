import yaml
import numpy as np
from pathlib import Path
from scipy import spatial, interpolate
from shapely.geometry.polygon import Point, LineString, Polygon

from .geometry import closest_node, clockwise_sort, curvature, arc_length, transformation_matrix
from .track import Track, Mode, Preset

PRESET_PARAMS: dict[Preset, dict] = {
    Preset.SMALL:  dict(n_points=15, n_regions=5, min_bound=0., max_bound=80.,   mode=Mode.EXTEND),
    Preset.MEDIUM: dict(n_points=30, n_regions=10, min_bound=0., max_bound=100., mode=Mode.RANDOM),
    Preset.LARGE:  dict(n_points=60, n_regions=20, min_bound=0., max_bound=150., mode=Mode.RANDOM),
}

# Limits from Formula Student Rules 2027, D 8.1
MIN_LAP_LENGTH = 200.              # [m]
MAX_LAP_LENGTH = 500.              # [m]
MAX_STRAIGHT_LENGTH = 80.          # [m]

TRACK_WIDTH = 3.5                  # [m], above the 3 m minimum because straight lines between cones cut corners
CONE_SPACING = 3.                  # [m]
LENGTH_START_AREA = 6.             # [m]
CURVATURE_THRESHOLD = 1. / 3.75    # [m^-1]
STRAIGHT_THRESHOLD = 1. / 100.     # [m^-1]
MAX_ATTEMPTS = 500
MAX_SELECTIONS = 20                # Region selections to try per Voronoi diagram

def _bounded_voronoi(input_points: np.ndarray, bounding_box: np.ndarray) -> spatial.Voronoi:
    """
    Creates a Voronoi diagram bounded by the bounding box.
    Mirror input points at edges of the bounding box.
    Then create Voronoi diagram using all five sets of points.
    This prevents having a Voronoi diagram with edges going off to infinity.
    
    Args:
        input_points: Coordinates of input points for Voronoi diagram.
        bounding_box: Specifies the boundaries of the Voronoi diagram, [x_min, x_max, y_min, y_max].
    
    Returns:
        Voronoi diagram object.
    """
    
    def _mirror(boundary: float, axis: int) -> np.ndarray:
        mirrored = np.copy(points_center)
        mirrored[:, axis] = 2 * boundary - mirrored[:, axis]
        return mirrored
    
    x_min, x_max, y_min, y_max = bounding_box
    
    # Mirror points around each boundary
    points_center = input_points
    points_left = _mirror(x_min, axis=0) 
    points_right = _mirror(x_max, axis=0) 
    points_down = _mirror(y_min, axis=1)
    points_up = _mirror(y_max, axis=1)
    points = np.concatenate([points_center, points_left, points_right, points_down, points_up])
    
    # Compute Voronoi
    vor = spatial.Voronoi(points)
    
    # We only need the section of the Voronoi diagram that is inside the bounding box
    vor.filtered_points = points_center
    vor.filtered_regions = np.array(vor.regions, dtype=object)[vor.point_region[:vor.npoints//5]]
    return vor

def _create_track(n_points: int, 
                  n_regions: int, 
                  min_bound: float, 
                  max_bound: float, 
                  mode: Mode,
                  rng: np.random.Generator) -> Track:
    """
    Creates a track from the vertices of a Voronoi diagram.
    1.  Create bounded Voronoi diagram.
    2.  Select regions of Voronoi diagram based on selection mode.
    3.  Get the vertices belonging to the regions and sort them clockwise.
    4.  Interpolate between vertices.
    5.  Calculate curvature of track to check wether the curvature threshold is exceeded.
    6.  If curvature threshold is exceeded, remove vertice where the curvature is the highest from its set.
        Repeat steps 4-6 until curvature is within limimts.
    7.  Check if track does not cross itself. If so, go to step 2 and reiterate.
    8.  Check lap and straight lengths, and find long enough straight section to place start line and start position.
    9.  Translate and rotate track to origin.

    Args:
        rng: Random number generator.
    
    Returns:
        Generated track object.

    Raises:
        ValueError: If the track does not comply with the rules or has no place to start.
    """
    # Create bounded Voronoi diagram
    input_points = rng.uniform(min_bound, max_bound, (n_points, 2))
    bounding_box = np.array([min_bound, max_bound] * 2)
    vor = _bounded_voronoi(input_points, bounding_box)

    for _ in range(MAX_SELECTIONS):
        
        if mode == Mode.EXPAND:
            # Pick a random point and find its n closest neighbours
            random_index = rng.integers(0, n_points)
            random_point_indices = [random_index]
            random_point = input_points[random_index]
            
            for i in range(n_regions - 1):
                closest_point_index = closest_node(random_point, input_points, k=i+1)
                random_point_indices.append(closest_point_index)
                
        elif mode == Mode.EXTEND:
            # Pick a random point, create a line extending from this point and find other points close to this line
            random_index = rng.integers(0, n_points)
            random_heading = rng.uniform(0, np.pi/2)
            random_point = input_points[random_index]
            
            start = (random_point[0] - 1./2. * max_bound * np.cos(random_heading), random_point[1] - 1./2. * max_bound * np.sin(random_heading))
            end = (random_point[0] + 1./2. * max_bound * np.cos(random_heading), random_point[1] + 1./2. * max_bound * np.sin(random_heading))
            line = LineString([start, end])
            distances = [Point(p).distance(line) for p in input_points]
            random_point_indices = np.argpartition(distances, n_regions)[:n_regions]
            
        elif mode == Mode.RANDOM:
            # Select regions randomly
            random_point_indices = rng.integers(0, n_points, n_regions)
        
        # From the Voronoi regions, get the regions belonging to the randomly selected points
        regions = np.array([np.array(region) for region in vor.regions], dtype=object)
        random_region_indices = vor.point_region[random_point_indices]
        random_regions = np.concatenate(regions[random_region_indices])
        
        # Get the vertices belonging to the random regions
        random_vertices = np.unique(vor.vertices[random_regions], axis=0)
        
        # Sort vertices
        sorted_vertices = clockwise_sort(random_vertices)
        sorted_vertices = np.vstack([sorted_vertices, sorted_vertices[0]])
        
        while True:
    
            # Interpolate
            tck, _ = interpolate.splprep([sorted_vertices[:,0], sorted_vertices[:,1]], s=0, per=True)
            t = np.linspace(0, 1, 1000)
            x, y = interpolate.splev(t, tck, der=0)
            dx_dt, dy_dt = interpolate.splev(t, tck, der=1)
            d2x_dt2, d2y_dt2 = interpolate.splev(t, tck, der=2)
            
            # Calculate curvature
            k = curvature(dx_dt, d2x_dt2, dy_dt, d2y_dt2)
            abs_curvature = np.abs(k)
            
            # Check if curvature exceeds threshold
            max_peak = abs_curvature.argmax()
            
            if abs_curvature[max_peak] > CURVATURE_THRESHOLD:
                # Find vertice where curvature is exceeded and delete vertice from sorted vertices. Reiterate
                peak_coordinate = (x[max_peak], y[max_peak])
                vertice = closest_node(peak_coordinate, sorted_vertices, k=0)
                sorted_vertices = np.delete(sorted_vertices, vertice, axis=0)
                
                # Make sure that first and last coordinate are the same for periodic interpolation
                if not np.array_equal(sorted_vertices[0], sorted_vertices[-1]):
                    sorted_vertices = np.vstack([sorted_vertices, sorted_vertices[0]])
            else:
                break
        
        # Create track boundaries
        track = Polygon(zip(x, y))
        track_left = track.buffer(TRACK_WIDTH / 2)
        track_right = track.buffer(-TRACK_WIDTH / 2)
        
        # Check if track does not cross itself
        if track.is_valid and track_left.is_valid and track_right.is_valid:
            if track.geom_type == track_left.geom_type == track_right.geom_type == 'Polygon':
                break
    else:
        raise ValueError("Unable to find a track that does not cross itself.")

    if not MIN_LAP_LENGTH <= track.length <= MAX_LAP_LENGTH:
        raise ValueError(f"Lap length of {track.length:.0f} m is outside {MIN_LAP_LENGTH:.0f}-{MAX_LAP_LENGTH:.0f} m.")

    # Calculate cone spacing        
    cone_spacing_left = np.linspace(0, track_left.length, np.ceil(track_left.length / CONE_SPACING).astype(int) + 1)[:-1]
    cone_spacing_right= np.linspace(0, track_right.length, np.ceil(track_right.length / CONE_SPACING).astype(int) + 1)[:-1]
        
    # Determine coordinates of cones
    cones_left = np.asarray([np.asarray(track_left.exterior.interpolate(sp).xy).flatten() for sp in cone_spacing_left])
    cones_right = np.asarray([np.asarray(track_right.exterior.interpolate(sp).xy).flatten() for sp in cone_spacing_right])

    # Find straight section in track that is at least the length of the start area
    straight_threshold = STRAIGHT_THRESHOLD if abs_curvature.min() < STRAIGHT_THRESHOLD else abs_curvature.min() + 0.1
    straight_sections = abs_curvature[:-1] <= straight_threshold
    distances = arc_length(x, y, 1 / abs_curvature)
    # Go around twice to include straights that cross the start/end point of the spline
    length_straights = np.tile(distances * straight_sections, 2)

    # Find cumulative length of straight sections
    for i in range(1, len(length_straights)):
        if length_straights[i]:
            length_straights[i] += length_straights[i-1]
            
    if length_straights.max() > MAX_STRAIGHT_LENGTH:
        raise ValueError(f"Straight is longer than {MAX_STRAIGHT_LENGTH:.0f} m.")

    # Find start line and start pose
    start_line_indices = np.where(length_straights[:len(distances)] > LENGTH_START_AREA)[0]
    if len(start_line_indices) == 0:
        raise ValueError("Unable to find suitable starting position.")
    start_line_index = start_line_indices[0]
    start_line = np.array([x[start_line_index], y[start_line_index]])
    start_position = np.asarray(track.exterior.interpolate(np.sum(distances[:start_line_index]) - LENGTH_START_AREA)).flatten()
    start_position = np.array([start_position[0].x, start_position[0].y]) 
    start_heading = float(np.arctan2(*(start_line - start_position)))

    # Translate and rotate track to origin
    M = transformation_matrix(-start_position, start_heading - np.pi/2)
    cones_left = M.dot(np.c_[cones_left, np.ones(len(cones_left))].T)[:-1].T
    cones_right = M.dot(np.c_[cones_right, np.ones(len(cones_right))].T)[:-1].T
    track = Track(cones_left, cones_right)

    return track

def generate_track(preset: Preset | str | None = None,
                   *,
                   n_points: int | None = None, 
                   n_regions: int | None = None, 
                   min_bound: float | None = None, 
                   max_bound: float | None = None, 
                   mode: Mode | str | None = None,
                   seed: int | None = None) -> Track:
    """
    Generates a track from the vertices of a Voronoi diagram.
    A preset can be provided for quick generation, with optional keyword
    arguments to override individual preset values. Alternatively, all
    parameters can be set explicitly without a preset.    

    Args: 
        preset: Size preset ("small", "medium", or "large"). When given,
            any unspecified keyword arguments are filled from the preset.    
        n_points: Number of points to generate for the Voronoi diagram.
        n_regions: Number of regions in the Voronoi diagram.
        min_bound: Minimum boundary value for the track.
        max_bound: Maximum boundary value for the track.
        mode: Mode of generation. Defaults to the mode of the preset, or "random" without a preset.
        seed: Random seed for reproducibility.

    Returns:
        Generated track object.

    Raises:
        ValueError: If required parameters are missing (no preset given and
            not all of n_points, n_regions, min_bound, max_bound are set).
        RuntimeError: If no rules-compliant track is found with these parameters.

    Examples:
        >>> generate_track("medium")
        >>> generate_track("large", seed=42)
        >>> generate_track("small", n_regions=5)
        >>> generate_track(n_points=20, n_regions=6, min_bound=0., max_bound=100.)        
    """
    params = {}

    if preset is not None:
        preset = Preset[preset.upper()] if isinstance(preset, str) else Preset(preset)
        params.update(PRESET_PARAMS[preset])

    # Explicit keyword args override preset values
    if n_points is not None:  params["n_points"]  = n_points
    if n_regions is not None: params["n_regions"] = n_regions
    if min_bound is not None: params["min_bound"] = min_bound
    if max_bound is not None: params["max_bound"] = max_bound
    if mode is not None:      params["mode"]      = Mode[mode.upper()] if isinstance(mode, str) else Mode(mode)
    params.setdefault("mode", Mode.RANDOM)

    required = ("n_points", "n_regions", "min_bound", "max_bound")
    missing = [r for r in required if r not in params]
    if missing:
        raise ValueError(
            f"Missing required parameters: {missing}. "
            "Provide a preset or set them explicitly."
        )

    # Share one generator between attempts, so that a retry with a fixed seed gives a different track
    rng = np.random.default_rng(seed)
    for _ in range(MAX_ATTEMPTS):
        try:
            return _create_track(**params, rng=rng)
        except Exception as e:
            error = e
    raise RuntimeError(f"No rules-compliant track found in {MAX_ATTEMPTS} attempts. Try different parameters.") from error

def load_track(name: str) -> Track:
    """
    Loads a track from the tracks folder.

    Args:
        name: Name of track to load. Must be either "FSG" or "FSI".
    
    Returns:
        Loaded track object.

    Raises:
        FileNotFoundError: If track with given name is not found in tracks folder.
    """
    try:
        data = yaml.safe_load(open(Path(__file__).parent / "tracks" / f"{name}.yaml"))
    except FileNotFoundError:
        raise FileNotFoundError(f"Track {name} not found.")
    return Track(np.array(data["cones_left"]), np.array(data["cones_right"]))