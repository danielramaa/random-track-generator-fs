import random
from pathlib import Path

import matplotlib.pyplot as plt

from random_track_generator import generate_track, track_generator

OUT = Path("output")
SIZES = ["small", "medium", "large"]
FORMATS = ["invictasim", "fssim", "fsds", "gpx"]

# Label, constant in track_generator, lowest and highest value accepted
RULES = [
    ("Track width [m]", "TRACK_WIDTH", 1, 10),
    ("Cone spacing [m]", "CONE_SPACING", 0.5, 20),
    ("Shortest lap [m]", "MIN_LAP_LENGTH", 50, 2000),
    ("Longest lap [m]", "MAX_LAP_LENGTH", 50, 2000),
    ("Longest straight [m]", "MAX_STRAIGHT_LENGTH", 10, 1000),
    ("Tightest corner, centerline radius [m]", "CURVATURE_THRESHOLD", 1, 50),
]


def get_rule(constant):
    value = getattr(track_generator, constant)
    return 1 / value if constant == "CURVATURE_THRESHOLD" else value


def set_rule(constant, value):
    setattr(track_generator, constant, 1 / value if constant == "CURVATURE_THRESHOLD" else value)


DEFAULT_RULES = {constant: get_rule(constant) for _, constant, _, _ in RULES}


def ask_number(prompt, current, low, high, kind=float):
    """ Asks until the answer is a number from low to high. Enter keeps the current value. """
    while True:
        answer = input(f"{prompt} ({low} to {high}, Enter keeps {current:g}): ").strip()
        if not answer:
            return current
        try:
            value = kind(answer)
        except ValueError:
            value = None
        if value is not None and low <= value <= high:
            return value
        print(f"  Please type a {'whole ' if kind is int else ''}number from {low} to {high}.")


def choose(title, options):
    """ Shows a numbered list and returns the index of the chosen option. """
    print(f"\n{title}")
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    while True:
        answer = input("> ").strip()
        if answer in map(str, range(1, len(options) + 1)):
            return int(answer) - 1
        print(f"  Please type a number from 1 to {len(options)}.")


def change_rules():
    while True:
        options = [f"{label}: {get_rule(constant):g}" for label, constant, _, _ in RULES]
        choice = choose("Rules", options + ["Reset to the Formula Student rules", "Back"])
        if choice == len(RULES) + 1:
            return
        if choice == len(RULES):
            for constant, value in DEFAULT_RULES.items():
                set_rule(constant, value)
            continue

        label, constant, low, high = RULES[choice]
        old = get_rule(constant)
        set_rule(constant, ask_number(label, old, low, high))
        if get_rule("MIN_LAP_LENGTH") > get_rule("MAX_LAP_LENGTH"):
            print("  The shortest lap can't be longer than the longest lap. Not changed.")
            set_rule(constant, old)


def generate(size, count, sim_type, offsets):
    OUT.mkdir(exist_ok=True)
    print()
    for _ in range(count):
        seed = random.randrange(1_000_000)
        name = f"{size}_{seed}"  # The same size, seed and rules give the same track again
        try:
            track = generate_track(size, seed=seed)
        except RuntimeError as e:
            print(f"{e}\nTry other rules or another track size.")
            break
        track.save(OUT, sim_type, name=name, **offsets)

        left, right = track.as_tuple()
        plt.figure()
        plt.scatter(*left.T, c="blue", s=10)
        plt.scatter(*right.T, c="gold", s=10)
        plt.plot(0, 0, "ro", markersize=4, label="start")
        # Tracks always start at the origin, driving along +x
        plt.annotate("", xy=(12, 0), xytext=(0, 0), arrowprops=dict(arrowstyle="-|>", color="red", lw=1.5))
        plt.axis("equal")
        plt.title(name)
        plt.legend()
        plt.savefig(OUT / f"{name}.png")
        print(f"Saved {name} in {OUT.resolve()}")

    if plt.get_fignums():
        print("Close the plot windows to return to the menu.")
        plt.show()
        plt.close("all")


def main():
    size, count, sim_type, offsets = "medium", 5, "invictasim", {}
    while True:
        choice = choose("Random track generator", [
            "Generate tracks",
            f"Track size: {size}",
            f"Number of tracks: {count}",
            f"Output format: {sim_type}",
            "Change rules",
            "Quit",
        ])
        if choice == 0:
            generate(size, count, sim_type, offsets)
        elif choice == 1:
            size = SIZES[choose("Track size", SIZES)]
        elif choice == 2:
            count = ask_number("Number of tracks", count, 1, 20, int)
        elif choice == 3:
            sim_type, offsets = FORMATS[choose("Output format", FORMATS)], {}
            if sim_type == "gpx":
                offsets = {"lat_offset": ask_number("Latitude of the start", 0, -89, 89),
                           "lon_offset": ask_number("Longitude of the start", 0, -180, 180)}
        elif choice == 4:
            change_rules()
        else:
            return


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print()
