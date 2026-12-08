"""Bake the factory partial-decay tables from the Concert 274 and 275 banks."""

from pathlib import Path

import numpy as np


BRIDGES = Path(__file__).resolve().parents[1] / "plugin/src/bridges"
FREQUENCY = 20 * 2 ** (np.arange(800) / 128)
LOSS = 0.023  # Default Concert 274/275 board damping.


def mobility(name):
    data = (BRIDGES / f"{name}.bin").read_bytes()
    split = int.from_bytes(data[8:12], "little")
    rows = np.dtype([("hz", "<f4"), ("ports", "<f4", 16), ("shape", "<i2", 1120)])
    modes = np.frombuffer(data, rows, offset=20)
    keys = np.arange(21, 109)
    pos = np.where(keys <= split, 3*(keys-21)/(split-21), 4+11*(keys-split-1)/(107-split))
    lo = np.floor(pos).astype(int)
    t = pos - lo
    ports = modes["ports"].astype(float)
    # Interpolate the signed drive shape first. A collocated force/velocity
    # measurement then contributes its square, giving a passive real part.
    shapes = ports[:, lo]*(1-t) + ports[:, np.minimum(lo+1, 15)]*t
    wn = 2*np.pi*modes["hz"].astype(float)[:, None]
    w = 2*np.pi*FREQUENCY
    kernel = (1j*w / (wn**2-w**2 + 1j*LOSS*wn*w)).real
    y = (shapes**2).T @ kernel
    assert y.shape == (88, 800) and np.all(np.isfinite(y) & (y > 0))
    return y


if __name__ == "__main__":
    banks = {name: mobility(name) for name in ("concert274", "concert275")}
    # A single reference for both instruments retains between-piano differences.
    mid = (FREQUENCY >= 100) & (FREQUENCY <= 1100)
    reference = np.median(np.concatenate([y[:, mid].ravel() for y in banks.values()]))
    for name, y in banks.items():
        ratio = y / reference
        # The voicing bounds the rate factor between 1/2 and 2, crossing 1
        # at the shared reference mobility. Linear quantisation, 1 = byte 85.
        factor = (ratio + .5) / (1 + .5*ratio)
        table = np.rint((factor - .5) * 170).astype("u1")
        assert FREQUENCY[-1] >= 1500
        (BRIDGES / f"{name}-decay.bin").write_bytes(table.tobytes())
        print(name, "reference m/s/N", reference, "rate quantiles", np.quantile(factor, [.1,.5,.9]))
