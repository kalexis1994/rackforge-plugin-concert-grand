"""Regression checks for the factory plate mesh and its exported coefficients."""

from pathlib import Path
import struct
import unittest

import numpy as np
from soundboard_fem import PlateMesh
from soundboard_geometry import Geometry, profiles


class FactoryGeometryTests(unittest.TestCase):
    def test_physical_hessian_on_skew_panel(self):
        g = Geometry(
            1.4,
            2.1,
            ((0, 0.0, 1.0), (1, 0.1, 0.8)),
            0.12,
            0.0,
            (0.008, 0.008),
            slope=-0.084,
        )
        mesh = PlateMesh(g, 16)
        # Interpolate the physical polynomial w=x²+3xy+2y² exactly.
        # Hermite derivative DOFs are taken in local cell coordinates.
        u, t = np.meshgrid(
            np.linspace(0, 1, mesh.nu + 1),
            np.linspace(0, 1, mesh.nt + 1),
            indexing="ij",
        )
        x, y = g.map(u, t)
        xu = g.right(t) - g.left(t)
        xut = g.right(t, 1) - g.left(t, 1)
        xt = g.left(t, 1) + u * xut
        yu, yt = g.slope * xu, g.depth + g.slope * xt
        wx, wy = 2 * x + 3 * y, 3 * x + 4 * y
        grid = np.zeros((2 * mesh.nu + 2, 2 * mesh.nt + 2))
        grid[::2, ::2] = x * x + 3 * x * y + 2 * y * y
        grid[1::2, ::2] = (wx * xu + wy * yu) / mesh.nu
        grid[::2, 1::2] = (wx * xt + wy * yt) / mesh.nt
        grid[1::2, 1::2] = (
            xu * (2 * xt + 3 * yt) + yu * (3 * xt + 4 * yt) + (wx + g.slope * wy) * xut
        ) / (mesh.nu * mesh.nt)
        rng = np.random.default_rng(123)
        u, t = rng.random((2, 80))
        ids, _, xx, xy, yy = mesh.shapes(u, t)
        for weights, expected in ((xx, 2), (xy, 3), (yy, 4)):
            np.testing.assert_allclose(
                (weights * grid.ravel()[ids]).sum(axis=1), expected, rtol=1e-10
            )

    def test_factory_banks(self):
        folder = Path(__file__).resolve().parents[1] / "plugin/src/bridges"
        row = np.dtype(
            [("hz", "<f4"), ("ports", "<f4", 16), ("surface", "<i2", (40, 28))]
        )
        catalogue = profiles()
        self.assertEqual({f.stem for f in folder.glob("*.bin")}, set(catalogue))
        for name, g in catalogue.items():
            with self.subTest(name=name):
                data = (folder / (name + ".bin")).read_bytes()
                rows = np.frombuffer(data, row, offset=20)
                dx, dy, split, ox, oy = struct.unpack_from("<ffIff", data)
                self.assertGreater(dx, 0)
                self.assertGreater(dy, 0)
                self.assertTrue(-dx < ox < 0 and -dy < oy < 0)
                self.assertEqual(split, g.split if len(g.bridge_paths()) == 2 else 0)
                self.assertTrue(1 <= len(rows) <= 128)
                hz = rows["hz"]
                self.assertTrue(0 < hz[0] < hz[-1] < 1500 and np.all(np.diff(hz) > 0))
                self.assertTrue(
                    np.all(np.max(abs(rows["surface"]), axis=(1, 2)) == 32767)
                )
                p = rows["ports"].astype(float)
                self.assertTrue(np.isfinite(p).all() and np.all(abs(p).max(axis=0) > 0))
                for path in g.bridge_paths():
                    self.assertTrue(g.inside(*path.T).all())
                # The mechanical bank must be reciprocal and dissipate positive
                # mean power for arbitrary combinations of input forces.
                for w in 2 * np.pi * np.array([85, 220, 440, 1100]):
                    wn = 2 * np.pi * hz.astype(float)
                    mobility = (p.T * (1j * w / (wn**2 - w * w + 0.023j * wn * w))) @ p
                    np.testing.assert_allclose(mobility, mobility.T, atol=1e-12)
                    self.assertGreaterEqual(
                        np.linalg.eigvalsh(mobility.real).min(), -1e-12
                    )


if __name__ == "__main__":
    unittest.main()
