"""Bake the geometry profiles into the fixed-cost factory modal banks."""

import argparse
from pathlib import Path
import struct
import tempfile

import numpy as np

from soundboard_fem import modes
from soundboard_geometry import profiles

OUTPUT = Path(__file__).resolve().parents[1] / "plugin/src/bridges"
NX, NY = 40, 28


def ports_for(g):
    paths = g.bridge_paths()
    points = []
    intervals = (
        [(21, 108, 16)]
        if len(paths) == 1
        else [(21, g.split, 4), (g.split + 1, 108, 12)]
    )
    for branch, (path, (lo, hi, n)) in enumerate(zip(paths, intervals, strict=True)):
        if g.support_keys:
            # RT-0425 is sampled in semitones, not in equal arc lengths.
            knots = g.support_keys[branch]
            if len(knots) != len(path):
                raise ValueError("D scale and string supports disagree")
        else:
            lengths = np.r_[
                0.0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))
            ]
            knots = lo + (hi - lo) * lengths / lengths[-1]
        keys = np.linspace(lo, hi, n)
        points.extend(np.column_stack([np.interp(keys, knots, c) for c in path.T]))
    return np.asarray(points)


def receiver_grid(g):
    t = np.linspace(0, 1, 2049)
    outline = np.vstack([np.column_stack(g.map(u, t)) for u in (0.0, 1.0)])
    origin = outline.min(axis=0)
    extent = np.ptp(outline, axis=0)
    path = g.bridge_paths()[-1]
    arc = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    centre = np.array([np.interp(arc[-1] / 2, arc, col) for col in path.T])
    return origin, extent, origin - centre


def bank_header(g):
    _, extent, offset = receiver_grid(g)
    return struct.pack(
        "<ffIff", *extent, g.split if len(g.supports) == 2 else 0, *offset
    )


def bake(name, g, cells):
    mesh, hz, vectors = modes(g, cells)
    return encode_modes(name, g, mesh, hz, vectors)


def encode_modes(name, g, mesh, hz, vectors, *, station_modes=None):
    if len(hz) > 128:
        raise ValueError(f"{name}: {len(hz)} modes overflow the live structural bank")
    ports = (
        mesh.sample(ports_for(g), vectors)
        if station_modes is None
        else np.array(station_modes, copy=True)
    )
    if ports.shape != (16, len(hz)):
        raise ValueError("invalid station projection dimensions")
    # Use the physical bounding rectangle (the top/front need not be level).
    # Off-panel grid cells contribute no radiation to either microphone.
    origin, extent, _ = receiver_grid(g)
    x, y = np.meshgrid(
        *[
            lo + (np.arange(n) + 0.5) * span / n
            for lo, span, n in zip(origin, extent, (NX, NY))
        ],
        indexing="ij",
    )
    xy = np.column_stack((x.ravel(), y.ravel()))
    inside = g.inside(*xy.T)
    shapes = np.zeros((len(xy), len(hz)))
    shapes[inside] = mesh.sample(xy[inside], vectors)
    scales = abs(shapes).max(axis=0)
    if not (
        np.isfinite(ports).all() and np.isfinite(scales).all() and (scales > 0).all()
    ):
        raise ValueError(f"{name}: invalid modal projections")
    # Make a simultaneous eigenvector sign flip byte-stable.
    signs = np.sign(shapes[np.argmax(abs(shapes), axis=0), np.arange(len(hz))])
    ports *= signs
    quantized = np.rint(32767 * shapes * signs / scales).astype("<i2")
    data = bytearray(bank_header(g))
    for i, f in enumerate(hz):
        data.extend(struct.pack("<17f", f, *ports[:, i]))
        data.extend(quantized[:, i].tobytes())
    print(f"{name}: {len(hz)} modes, {hz[0]:.2f}..{hz[-1]:.2f} Hz", flush=True)
    return data


def main():
    catalogue = profiles()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instrument", choices=catalogue, action="append")
    parser.add_argument(
        "--cells", type=int, help="override the factory depth resolution"
    )
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    if args.cells is not None and args.cells < 16:
        parser.error("at least 16 elements are needed along the depth")
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output) as directory:
        dest = Path(directory)
        for name in args.instrument or catalogue:
            (dest / (name + ".bin")).write_bytes(
                bake(
                    name,
                    catalogue[name],
                    args.cells or (96 if name == "concert274" else 64),
                )
            )
        for asset in dest.iterdir():
            asset.replace(args.output / asset.name)


if __name__ == "__main__":
    main()
