"""Clamped orthotropic plate on a fitted quadrilateral mesh (cubic Hermite).

The same physical shapes drive the string ports and microphone surface.
Only SciPy and NumPy are required. All positions and beam sections are SI.
"""

import numpy as np
from numpy.polynomial.legendre import leggauss
from scipy import sparse
from scipy.sparse.linalg import eigsh
from scipy.optimize import brentq


def hermite(x, n):
    """Values and first two derivatives, shared value/slope DOFs per node."""
    s = x * n
    cell = np.clip(np.floor(s).astype(int), 0, n - 1)
    z = s - cell
    h = np.stack(
        (
            2 * z**3 - 3 * z * z + 1,
            z**3 - 2 * z * z + z,
            -2 * z**3 + 3 * z * z,
            z**3 - z * z,
        ),
        axis=1,
    )
    d = np.stack(
        (
            6 * z * z - 6 * z,
            3 * z * z - 4 * z + 1,
            -6 * z * z + 6 * z,
            3 * z * z - 2 * z,
        ),
        axis=1,
    )
    c = np.stack((12 * z - 6, 6 * z - 4, 6 - 12 * z, 6 * z - 2), axis=1)
    return 2 * cell[:, None] + np.arange(4), h, d * n, c * n * n


class PlateMesh:
    def __init__(self, g, cells):
        self.g = g
        self.nu = max(6, round(cells * g.width / g.depth))
        self.nt = cells
        self.size = 4 * (self.nu + 1) * (self.nt + 1)
        self.free = (
            np.arange(self.size)
            .reshape(2 * self.nu + 2, 2 * self.nt + 2)[2:-2, 2:-2]
            .ravel()
        )

    def shapes(self, u, t):
        """Return the physical Cartesian Hessian, including map curvature."""
        iu, a, au, auu = hermite(u, self.nu)
        it, b, bt, btt = hermite(t, self.nt)

        def product(v, w):
            return (v[:, :, None] * w[:, None, :]).reshape(len(u), 16)

        ids = (iu[:, :, None] * (2 * self.nt + 2) + it[:, None, :]).reshape(len(u), 16)
        g = self.g
        width = (g.right(t) - g.left(t))[:, None]
        wd = (g.right(t, 1) - g.left(t, 1))[:, None]
        xd = g.left(t, 1)[:, None] + u[:, None] * wd
        xdd = (g.left(t, 2) + u * (g.right(t, 2) - g.left(t, 2)))[:, None]
        # First express the Hessian in (x, y-slope*x); then undo that shear.
        wx = product(au, b) / width
        xx = product(auu, b) / width**2
        xy = (product(au, bt) - wx * wd - width * xd * xx) / (width * g.depth)
        yy = (
            product(a, btt) - wx * xdd - xd**2 * xx - 2 * xd * g.depth * xy
        ) / g.depth**2
        return (
            ids,
            product(a, b),
            xx - 2 * g.slope * xy + g.slope**2 * yy,
            xy - g.slope * yy,
            yy,
        )

    def sample(self, xy, vectors):
        u, t = self.g.inverse(*xy.T)
        if not self.g.inside(*xy.T).all():
            raise ValueError("point outside acoustic outline")
        ids, w, *_ = self.shapes(u, t)
        return np.einsum("pi,pim->pm", w, vectors[ids])


def assemble(mesh):
    g = mesh.g
    K = sparse.csr_matrix((mesh.size, mesh.size))
    M = K.copy()

    def add(ids, stiffness, mass):
        nonlocal K, M
        shape = stiffness.shape
        row = np.broadcast_to(ids[:, :, None], shape).ravel()
        col = np.broadcast_to(ids[:, None, :], shape).ravel()
        K += sparse.coo_matrix((stiffness.ravel(), (row, col)), shape=K.shape).tocsr()
        M += sparse.coo_matrix((mass.ravel(), (row, col)), shape=M.shape).tocsr()

    nodes, wg = leggauss(5)
    q = (nodes + 1) / 2
    grain = g.grain_angle
    c, s = np.cos(grain), np.sin(grain)
    # Material constants used for the RT-0425 spruce plate, Table 2.1.
    ex, ey, nu, shear, rho = 11.6e9, 0.9e9, 0.37, 0.75e9, 390.0
    d0 = 1 - nu**2 * ey / ex
    for j in range(mesh.nt):
        u, t = np.meshgrid(
            ((np.arange(mesh.nu)[:, None] + q) / mesh.nu).ravel(),
            (j + q) / mesh.nt,
            indexing="ij",
        )
        u, t = u.ravel(), t.ravel()
        w = (np.tile(wg, mesh.nu)[:, None] * wg).ravel() / (4 * mesh.nu * mesh.nt)
        w *= (g.right(t) - g.left(t)) * g.depth
        h = g.thickness[0] + (g.thickness[1] - g.thickness[0]) * 16 * u * (
            1 - u
        ) * t * (1 - t)
        ids, p, xx, xy, yy = mesh.shapes(u, t)
        aa = c * c * xx + 2 * c * s * xy + s * s * yy
        bb = s * s * xx - 2 * c * s * xy + c * c * yy
        ab = c * s * (yy - xx) + (c * c - s * s) * xy

        def gram(a, b):
            return a[:, :, None] * b[:, None, :]

        k = (
            ex * gram(aa, aa)
            + ey * gram(bb, bb)
            + nu * ey * (gram(aa, bb) + gram(bb, aa))
        ) / d0
        k += 4 * shear * gram(ab, ab)
        add(
            ids,
            k * (w * h**3 / 12)[:, None, None],
            gram(p, p) * (w * rho * h)[:, None, None],
        )

    def beam(path, width, height, young, density, height_nodes=None):
        path = np.asarray(path)
        # Composite quadrature also resolves crossings of element boundaries.
        for i, (start, stop) in enumerate(zip(path[:-1], path[1:])):
            delta = stop - start
            length = np.linalg.norm(delta)
            if length < 1e-8:
                continue
            steps = max(1, int(np.ceil(length * mesh.nt * 3 / g.depth)))
            r = ((np.arange(steps)[:, None] + q) / steps).ravel()
            if height_nodes is not None:
                height = height_nodes[i] + r * (height_nodes[i + 1] - height_nodes[i])
            x, y = (start + r[:, None] * delta).T
            u, t = g.inverse(x, y)
            if not (
                np.isfinite(u).all() and (u >= -1e-8).all() and (u <= 1 + 1e-8).all()
            ):
                raise ValueError("beam outside outline")
            ids, p, xx, xy, yy = mesh.shapes(np.clip(u, 0, 1), np.clip(t, 0, 1))
            dx, dy = delta / length
            curvature = dx * dx * xx + 2 * dx * dy * xy + dy * dy * yy
            ds = np.tile(wg, steps) * length / (2 * steps)
            add(
                ids,
                gram(curvature, curvature)
                * (ds * young * width * height**3 / 12)[:, None, None],
                gram(p, p) * (ds * density * width * height)[:, None, None],
            )

    # Intersect parallel ribs, normal to grain, with the actual perimeter.
    grid = np.linspace(0, 1, 513)
    gx, gy = np.array([c, s])
    l = np.array(g.map(0, grid)).T
    r = np.array(g.map(1, grid)).T
    bounds = np.vstack((l, r)) @ np.array([gx, gy])
    count = g.rib_count or int(np.floor(np.ptp(bounds) / g.rib_spacing))
    offsets = (bounds.min() + bounds.max()) / 2 + (
        np.arange(count) - (count - 1) / 2
    ) * g.rib_spacing
    for i, offset in enumerate(offsets):

        def section(t):
            x = (offset - gy * g.depth * t) / (gx + gy * g.slope)
            return x

        def clearance(t):
            x = section(t)
            return np.minimum(x - g.left(t), g.right(t) - x)

        inside = clearance(grid) >= 0
        jumps = np.where(inside[1:] != inside[:-1])[0]
        roots = [brentq(clearance, grid[k], grid[k + 1]) for k in jumps]
        if inside[0]:
            roots.insert(0, 0.0)
        if inside[-1]:
            roots.append(1.0)
        if len(roots) != 2:
            raise ValueError(f"rib {i + 1} missing or disconnected")
        t = np.array(roots)
        x = section(t)
        beam(
            np.column_stack((x, g.depth * t + g.slope * x)),
            0.022,
            g.rib_heights[i] if g.rib_heights else 0.023,
            ex,
            rho,
        )
    for cutoff in (g.cutoff, g.extra_cutoff):
        if cutoff:
            beam(cutoff, 0.034, 0.035, ex, rho)
    paths = g.bridge_paths()
    # Both branches are ordered from bass to treble. Exclude the gap between
    # bridges from the active length and preserve the integral of height.
    arcs = [
        np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))] for p in paths
    ]
    total = sum(arc[-1] for arc in arcs)
    offset = 0.0
    if not np.isfinite(g.bridge_height_span) or abs(g.bridge_height_span) >= 0.080:
        raise ValueError("bridge taper must keep both endpoint heights positive")
    for path, arc in zip(paths, arcs, strict=True):
        heights = None
        if g.bridge_height_span:
            heights = 0.040 + g.bridge_height_span * (0.5 - (offset + arc) / total)
        beam(path, 0.030, 0.040, g.bridge_young, g.bridge_density, heights)
        offset += arc[-1]
    return K[mesh.free][:, mesh.free], M[mesh.free][:, mesh.free]


def modes(g, cells, through=1500):
    mesh = PlateMesh(g, cells)
    stiffness, mass = assemble(mesh)
    count = 128
    while True:
        values, vectors = eigsh(
            stiffness,
            k=count,
            M=mass,
            sigma=0.0,
            which="LM",
            tol=2e-9,
            v0=np.ones(len(mesh.free)),
        )
        order = np.argsort(values)
        if values.min() <= 0:
            raise ValueError("nonpositive plate eigenvalue")
        hz = np.sqrt(values[order]) / (2 * np.pi)
        if hz[-1] > through:
            break
        count += 32
        if count >= len(mesh.free):
            raise ValueError("mesh too coarse")
    keep = hz < through
    selected = vectors[:, order[keep]]
    if np.max(np.abs(selected.T @ (mass @ selected) - np.eye(keep.sum()))) > 1e-5:
        raise ValueError("nonorthogonal modes")
    full = np.zeros((mesh.size, keep.sum()))
    full[mesh.free] = selected
    return mesh, hz[keep], full
