"""Planar acoustic outlines in metres, seen from the keyboard (bass on the left).

Width stations span the soundboard, not the full case. See docs/geometry-banks.md
for source figures, registrations, and which dimensions are inferred.
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator


@dataclass
class Geometry:
    width: float
    depth: float
    stations: tuple
    rib_spacing: float
    grain_angle: float  # radians, from +x
    thickness: tuple  # edge, centre
    split: int = 40  # last bass MIDI key
    slope: float = 0.0  # front edge y = slope * x
    rib_count: int = 0
    cutoff: tuple = ()
    extra_cutoff: tuple = ()
    supports: tuple = ()
    rib_heights: tuple = ()
    support_keys: tuple = ()
    bridge_young: float = 10e9  # effective longitudinal modulus, Pa
    bridge_density: float = 660.0  # kg/m³
    bridge_height_span: float = 0.0  # bass minus treble height, metres

    def __post_init__(self):
        table = np.asarray(self.stations)
        if (
            not np.all(np.diff(table[:, 0]) > 0)
            or not np.all(table[:, 2] > table[:, 1])
            or tuple(table[[0, -1], 0]) != (0.0, 1.0)
        ):
            raise ValueError("invalid width stations")
        self.left, self.right = [
            PchipInterpolator(table[:, 0], self.width * table[:, i], extrapolate=False)
            for i in (1, 2)
        ]

    def map(self, u, t):
        x = self.left(t) + u * (self.right(t) - self.left(t))
        return x, self.depth * t + self.slope * x

    def inverse(self, x, y):
        t = (y - self.slope * x) / self.depth
        u = (x - self.left(t)) / (self.right(t) - self.left(t))
        return u, t

    def inside(self, x, y):
        u, t = self.inverse(x, y)
        return (u >= 0) & (u <= 1) & (t >= 0) & (t <= 1)

    def bridge_paths(self):
        if self.supports:
            return tuple(np.asarray(path) for path in self.supports)
        raise ValueError("missing string supports")


def profiles():
    # RT-0425, appendix A. A0..B0 and C8 extend the nearest measured-table
    # interval. No interpolation crosses the change of bridge after E2.
    data = np.loadtxt(
        Path(__file__).with_name("steinway-d-supports.csv"), delimiter=",", skiprows=1
    )
    if not np.array_equal(data[:, 0], np.arange(24, 108)):
        raise ValueError("incomplete D scale")
    xy = data[:, 1:]
    low = np.vstack(([xy[0] - i * (xy[1] - xy[0]) for i in (3, 2, 1)], xy[:17]))
    high = np.vstack((xy[17:], xy[-1] + xy[-1] - xy[-2]))
    d = Geometry(
        1.45,
        2.02,
        (
            (0, 0, 0.995),
            (0.07, 0, 1),
            (0.13, 0, 0.986),
            (0.19, 0, 0.91),
            (0.26, 0, 0.77),
            (0.36, 0, 0.68),
            (0.50, 0, 0.637),
            (0.69, 0, 0.605),
            (0.85, 0, 0.583),
            (0.91, 0, 0.565),
            (0.95, 0.006, 0.528),
            (0.98, 0.033, 0.46),
            (1, 0.123, 0.363),
        ),
        0.127,
        np.deg2rad(130),
        (0.006, 0.009),
        slope=-0.084,
        rib_count=17,
        cutoff=((0, 0.44), (0.31, -0.018)),
        supports=(low, high),
        rib_heights=(
            0.017,
            0.019,
            0.016,
            0.022,
            0.023,
            0.026,
            0.026,
            0.026,
            0.026,
            0.026,
            0.026,
            0.026,
            0.026,
            0.026,
            0.026,
            0.027,
            0.027,
        ),
    )
    # Model coordinates are rounded to centimetres. Project them onto a
    # smooth centreline before forming beam tangents; joining every rounded
    # coordinate would machine artificial kinks into both bridge branches.
    # Keep the actual semitone parameter for subsequent port interpolation.
    from scipy.interpolate import make_splprep

    curves = []
    curve_keys = []
    for points, first in ((low, 21), (high, 41)):
        keys = np.arange(first, first + len(points))
        curve, _ = make_splprep(points.T, u=keys, s=len(points) * 0.004**2)
        samples = np.linspace(keys[0], keys[-1], 129)
        curves.append(curve(samples).T)
        curve_keys.append(samples)
    d.supports = tuple(curves)
    d.support_keys = tuple(curve_keys)
    # CFX Fig. 8b, scale of the board width estimated inside the 160 cm case.
    # Both branches use equal arc spacing in MIDI key number within a bridge.
    cfx = Geometry(
        1.46,
        2.05,
        (
            (0, 0, 1),
            (0.073, 0, 1),
            (0.139, 0, 0.89),
            (0.21, 0, 0.777),
            (0.30, 0, 0.687),
            (0.41, 0, 0.652),
            (0.62, 0, 0.62),
            (0.82, 0, 0.591),
            (0.9, 0, 0.57),
            (0.96, 0.008, 0.516),
            (1, 0.083, 0.36),
        ),
        0.124,
        np.deg2rad(128),
        (0.008, 0.008),
        slope=-0.037,
        rib_count=16,
        supports=(
            ((0.40, 1.72), (0.47, 1.64), (0.53, 1.50), (0.58, 1.31), (0.61, 1.11)),
            (
                (0.25, 1.64),
                (0.25, 1.57),
                (0.31, 1.39),
                (0.41, 1.15),
                (0.55, 0.86),
                (0.70, 0.60),
                (0.84, 0.40),
                (1.02, 0.23),
                (1.20, 0.106),
                (1.39, 0.015),
            ),
        ),
    )

    # A floor plan determines the change of width along a case. The rim and
    # keybed allowances below are engineering estimates of its active area.
    def plan(
        width,
        depth,
        right,
        *,
        area=None,
        pitch=0.125,
        ribs=0,
        edge=0.008,
        split=40,
        upright=False,
        historical=False,
        corners=0,
    ):
        stations = tuple((t, left, r) for t, left, r in right)
        g = Geometry(
            width,
            depth,
            stations,
            pitch,
            np.deg2rad(130),
            (edge, 0.008),
            split=split,
            rib_count=ribs,
        )
        if area is not None:
            g.depth = area / (g.right.integrate(0, 1) - g.left.integrate(0, 1))

        # Paths expressed in material coordinates so a board outline change
        # moves the stiffener and the force distribution together.
        def path(points):
            u, t = np.array(points).T
            return np.column_stack(g.map(u, t))

        if historical:
            g.supports = (
                path(
                    (
                        (0.13, 0.84),
                        (0.21, 0.72),
                        (0.31, 0.54),
                        (0.47, 0.32),
                        (0.68, 0.17),
                        (0.91, 0.08),
                    )
                ),
            )
        elif upright:
            g.supports = (
                path(((0.12, 0.26), (0.23, 0.29), (0.38, 0.39))),
                path(
                    (
                        (0.10, 0.45),
                        (0.27, 0.54),
                        (0.49, 0.63),
                        (0.74, 0.64),
                        (0.93, 0.58),
                    )
                ),
            )
        else:
            g.supports = (
                path(((0.51, 0.83), (0.62, 0.74), (0.68, 0.65), (0.71, 0.52))),
                path(
                    (
                        (0.27, 0.80),
                        (0.32, 0.70),
                        (0.42, 0.50),
                        (0.54, 0.32),
                        (0.66, 0.20),
                        (0.80, 0.12),
                        (0.95, 0.07),
                    )
                ),
            )
        if corners:
            g.cutoff = tuple(path(((0, 0.21), (0.18, 0))))
        return g

    # Effective outline from the B floor template, the F308 and 280VC
    # manufacturer's plan views, and class proxies where only area is known.
    bplan = (
        (0, 0, 1),
        (0.16, 0, 1),
        (0.23, 0, 0.96),
        (0.30, 0, 0.79),
        (0.41, 0, 0.69),
        (0.60, 0, 0.64),
        (0.80, 0, 0.59),
        (0.91, 0.002, 0.54),
        (0.97, 0.02, 0.45),
        (1, 0.11, 0.29),
    )
    fplan = (
        (0, 0, 1),
        (0.09, 0, 0.99),
        (0.16, 0, 0.86),
        (0.23, 0, 0.77),
        (0.34, 0, 0.72),
        (0.58, 0, 0.685),
        (0.81, 0, 0.655),
        (0.91, 0, 0.608),
        (0.97, 0.02, 0.51),
        (1, 0.12, 0.35),
    )
    vcplan = (
        (0, 0, 1),
        (0.09, 0, 0.99),
        (0.15, 0, 0.89),
        (0.25, 0, 0.80),
        (0.39, 0, 0.735),
        (0.60, 0, 0.69),
        (0.79, 0, 0.68),
        (0.90, 0.01, 0.64),
        (0.97, 0.047, 0.55),
        (1, 0.15, 0.44),
    )
    rect = ((0, 0, 1), (1, 0, 1))
    short = (
        (0, 0, 1),
        (0.20, 0, 0.99),
        (0.35, 0, 0.88),
        (0.55, 0, 0.79),
        (0.75, 0, 0.72),
        (0.90, 0.02, 0.65),
        (0.97, 0.10, 0.55),
        (1, 0.20, 0.43),
    )
    vienna = (
        (0, 0, 1),
        (0.15, 0, 0.98),
        (0.28, 0, 0.84),
        (0.52, 0, 0.63),
        (0.75, 0, 0.49),
        (0.92, 0, 0.35),
        (1, 0.035, 0.24),
    )
    salon = plan(1.38, 1.52, bplan, pitch=0.122, edge=0.006)
    salon.thickness = (0.006, 0.009)
    studio = plan(1.39, 0.96, rect, area=1.34, upright=True, corners=1)
    tall = plan(1.42, 1.07, rect, area=1.52, upright=True, corners=1)
    # K-600 family has two cutoff bars. Endpoints are class estimates.
    tall.extra_cutoff = tuple(zip(*tall.map(np.array([0.8, 1]), np.array([1, 0.74]))))
    return {
        "concert274": d,
        "concert275": cfx,
        "salon211": salon,
        "concert308": plan(1.48, 2.35, fplan),
        "concert280": plan(1.46, 2.08, vcplan),
        "concert227": plan(1.44, 1.67, bplan, area=1.70),
        "parlour185": plan(1.40, 1.24, short, area=1.33),
        "baby150": plan(1.35, 0.95, short, area=1348 * 0.0254**2, ribs=10, split=45),
        "upright52": tall,
        "uprightstudio": studio,
        "fortepiano": plan(1.06, 1.60, vienna, pitch=0.15, historical=True),
    }
