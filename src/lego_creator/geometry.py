"""What library parts are shaped like and how they connect: part files read from LDraw roots, placed parts, rays.

Pins and axles are modelled along their local X.
"""

from __future__ import annotations

import functools
import math
from collections.abc import Callable, Container, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

Vec = tuple[float, float, float]
Matrix = tuple[Vec, Vec, Vec]  # rows; column c is where local axis c points
Tri = tuple[Vec, ...]
Box = tuple[list[float], list[float]]
IDENTITY: Matrix = ((1, 0, 0), (0, 1, 0), (0, 0, 1))

# Primitives whose local Y axis is the axis of a hole or a pin.
HOLES = ("peghole", "axlehol", "axl2hol", "axl3hol", "connhol", "beamhole", "npeghol")
# Primitives of an axle moulded onto a part, along their local Y: its side and its end. Not holes - axlehol8 is
# titled "Technic Axle Perimeter" and every kit part that uses it or axleend* draws an axle with it.
SHAFTS = ("axlehol8", "axleend")
# Holes the library draws as plain cylinders: (position, axis letter) in the part's own frame. The 2 x 8 Technic
# plate has seven pin holes along its centre line, the wedge belt wheel six at radius 20 every 60 degrees.
PLAIN_HOLES: dict[str, tuple[tuple[Vec, str], ...]] = {
    "3738.dat": tuple(((float(x), 4.0, 0.0), "Y") for x in range(-60, 61, 20)),
    "4185a.dat": tuple(((x, y, 0.0), "Z") for x, y in ((0.0, -20.0), (17.3, -10.0), (17.3, 10.0), (0.0, 20.0),
                                                      (-17.3, 10.0), (-17.3, -10.0))),
}
# Primitives of a stud on a part's top, pointing along their local -Y.
STUDS = frozenset({"stud.dat", "stud2.dat", "stud2a.dat", "stud6.dat", "stud6a.dat", "stud10.dat", "stud15.dat",
                   "stud17.dat", "stud17a.dat", "stud26.dat"})
# Parts that are meant to sit inside other parts.
CONNECTORS = frozenset({"61332", "6558", "3673", "3749", "43093", "11214", "18651", "32054", "4274", "3713", "32123b",
                        "32062", "4519", "3705", "32073", "3706", "44294", "3707", "60485", "3708", "23948",
                        "50450", "87083", "15462", "55013"})
# Connectors that sit on an axle rather than in a hole.
BUSHES = frozenset({"3713", "32123b"})
AXLES = frozenset({"4519", "3705", "32073", "3706", "44294", "3707", "60485", "3708", "23948", "50450", "87083",
                   "15462", "55013", "32062"})
# Axles with a stop at their local +X end.
STOP_AT_PLUS_X = frozenset({"87083", "15462", "55013"})
# A rubber band drawn in the shape it has in one place (scripts/gen_hooked_band.py), and the library part it is.
HOOKED_BANDS = {"85546-hooked": "85546"}
# Parts that bend away instead of stopping a gear.
BANDS = frozenset({"85543", "85546"}) | HOOKED_BANDS.keys()
# Parts that turn on an axle and need something on both sides to stay in place.
GEARS = frozenset({"32270", "32498", "46372", "18575", "6589", "32198a", "35185", "4185a", "56903", "39367p01",
                   "49295p01", "57519", "61254"})
# Pins and axles, pushed along their own axis into what holds them. Derived: AXLES is not a subset of CONNECTORS.
PIN_LIKE = (CONNECTORS - BUSHES) | AXLES
# Parts that bend: tread links are joined flat and bands are stretched on.
FLEXIBLE = frozenset({"57518"}) | BANDS
# What each length of a pin is, along its local X: a pin (friction or free) or an axle. Axles in AXLES are axle
# along their whole length. Measured from the parts' radius along X; the stop bush of 32054 and the stud of 4274
# go into nothing.
PIN_SEGMENTS: dict[str, tuple[tuple[float, float, str], ...]] = {
    "61332": ((-20, 20, "friction"),), "6558": ((-30, 30, "friction"),), "3673": ((-20, 20, "free"),),
    "3749": ((-20, 0, "free"), (0, 20, "axle")), "43093": ((-20, 0, "friction"), (0, 20, "axle")),
    "18651": ((-30, -10, "friction"), (-10, 30, "axle")), "11214": ((-30, 10, "friction"), (10, 30, "axle")),
    "32054": ((-10, 30, "friction"),), "4274": ((-20, 0, "free"),),
}

# Where a pin is wider than a hole, along its local X, by the part files: its ridge, the bush at its end, or the stop of an axle. It lies in
# the recess of a hole's edge and goes through no hole.
RIDGES: dict[str, tuple[int, int]] = {
    "61332": (-2, 2), "6558": (-12, -8), "3673": (-2, 2), "3749": (-2, 0), "43093": (-2, 0), "18651": (-12, -10),
    "11214": (8, 10), "32054": (-30, -8), "4274": (-2, 0),
    "87083": (38, 40), "15462": (48, 50), "55013": (78, 80),
}


@dataclass(frozen=True)
class Toothed:
    """A gear's teeth: count, how it meshes, its local axis (column) and the band its teeth span along it (None:
    the part's box)."""

    teeth: int
    kind: str  # "double-bevel" meshes parallel and crossed, "turntable" (rim teeth) only parallel
    axis: int = 2
    band: tuple[float, float] | None = None


# Gears of the kits that mesh, module 1 (2.5 LDU a tooth on the pitch diameter).
TOOTHED: dict[str, Toothed] = {
    "32270": Toothed(12, "double-bevel"), "18575": Toothed(20, "double-bevel"), "35185": Toothed(20, "double-bevel"),
    "46372": Toothed(28, "double-bevel"), "32498": Toothed(36, "double-bevel"),
    "18938": Toothed(60, "turntable", axis=1, band=(-5, 10)),
}



def apply(m: Matrix, t: Vec, v: Vec) -> Vec:
    return tuple(m[i][0] * v[0] + m[i][1] * v[1] + m[i][2] * v[2] + t[i] for i in range(3))  # type: ignore[return-value]


def compose(m: Matrix, n: Matrix) -> Matrix:
    return tuple(tuple(sum(m[i][k] * n[k][j] for k in range(3)) for j in range(3)) for i in range(3))  # type: ignore[return-value]


def refs(text: str) -> Iterator[tuple[Vec, Matrix, str]]:
    """(position, matrix, file name) of every type 1 line."""
    for line in text.splitlines():
        t = line.split(None, 14)
        if len(t) == 15 and t[0] == "1":
            v = [float(x) for x in t[2:14]]
            yield tuple(v[:3]), (tuple(v[3:6]), tuple(v[6:9]), tuple(v[9:12])), t[14].strip()  # type: ignore[misc]


def _moved(m: Matrix, t: Vec, pts: np.ndarray) -> np.ndarray:
    """`apply` on every row of pts, shape (..., 3). Each coordinate is summed in the order `apply` sums it, so it
    is the same float."""
    x, y, z = pts[..., 0], pts[..., 1], pts[..., 2]
    out = np.stack([m[i][0] * x + m[i][1] * y + m[i][2] * z + t[i] for i in range(3)], axis=-1)
    out.setflags(write=False)  # cached and shared
    return out


def _base(name: str) -> str:
    """File name of a reference without its folder, lower case."""
    return name.replace("\\", "/").lower().rsplit("/", 1)[-1]


def _hole_or_shaft(base: str) -> bool:
    return base.startswith(HOLES + SHAFTS)


def box(pts: Sequence[Vec]) -> Box:
    return [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]


class Shapes:
    """Library parts in their own frames, read from `roots` (parts/, p/, then the root; earlier roots win).

    Every file is read once per instance.
    """

    def __init__(self, roots: Sequence[Path]) -> None:
        self.roots = tuple(roots)
        self._text = functools.lru_cache(maxsize=None)(self._read)
        self._refs = functools.lru_cache(maxsize=None)(self._read_refs)
        self._holds = functools.lru_cache(maxsize=None)(self._holds_any)
        self.points = functools.lru_cache(maxsize=None)(self._points)
        self.points_array = functools.lru_cache(maxsize=None)(self._points_array)
        self.triangles = functools.lru_cache(maxsize=None)(self._triangles)
        self.triangles_array = functools.lru_cache(maxsize=None)(self._triangles_array)
        self.holes = functools.lru_cache(maxsize=None)(self._holes)
        self.hole_marks = functools.lru_cache(maxsize=None)(self._hole_marks)
        self.studs = functools.lru_cache(maxsize=None)(self._studs)
        self.box = functools.lru_cache(maxsize=None)(self._box)
        self.material = functools.lru_cache(maxsize=None)(self._material)
        self._faces = functools.lru_cache(maxsize=None)(self._faces_along)

    def find(self, name: str) -> Path | None:
        name = name.strip().replace("\\", "/").lower()
        for root in self.roots:
            for folder in ("parts", "p", ""):
                path = root / folder / name
                if path.is_file():
                    return path
        return None

    def _read(self, name: str) -> str | None:
        path = self.find(name)
        return None if path is None else path.read_text(encoding="utf-8", errors="replace")

    def _read_refs(self, name: str) -> tuple[tuple[Vec, Matrix, str], ...] | None:
        """`refs` of the file; None when there is no such file."""
        text = self._text(name)
        return None if text is None else tuple(refs(text))

    def _points(self, name: str) -> tuple[Vec, ...]:
        return tuple(map(tuple, self.points_array(name).tolist()))

    def _points_array(self, name: str) -> np.ndarray:
        """Shape (n, 3): the vertices of the part's faces, its subfiles' first."""
        text = self._text(name)
        if text is None:
            return np.empty((0, 3))
        found = [_moved(m, pos, self.points_array(child)) for pos, m, child in self._refs(name)]
        own = []
        for line in text.splitlines():
            t = line.split()
            if t and t[0] in ("3", "4"):
                v = [float(x) for x in t[2:]]
                own += [v[i:i + 3] for i in range(0, len(v) - 2, 3)]
        out = np.concatenate([*found, np.array(own, dtype=float).reshape(-1, 3)])
        out.setflags(write=False)
        return out

    def _triangles(self, name: str) -> tuple[Tri, ...]:
        return tuple(tuple(map(tuple, tri)) for tri in self.triangles_array(name).tolist())

    def _triangles_array(self, name: str) -> np.ndarray:
        """Shape (n, 3, 3): the part's faces as triangles, its subfiles' first; a quad is two."""
        text = self._text(name)
        if text is None:
            return np.empty((0, 3, 3))
        found = [_moved(m, pos, self.triangles_array(child)) for pos, m, child in self._refs(name)]
        own = []
        for line in text.splitlines():
            t = line.split()
            if t and t[0] == "3" and len(t) >= 11:
                v = [float(x) for x in t[2:11]]
                own.append((v[0:3], v[3:6], v[6:9]))
            elif t and t[0] == "4" and len(t) >= 14:
                v = [float(x) for x in t[2:14]]
                a, b, c, d = v[0:3], v[3:6], v[6:9], v[9:12]
                own += [(a, b, c), (a, c, d)]
        out = np.concatenate([*found, np.array(own, dtype=float).reshape(-1, 3, 3)])
        out.setflags(write=False)
        return out

    def _box(self, name: str) -> Box:
        """In the part's own frame; raises ValueError for a part without geometry."""
        pts = self.points_array(name)
        if not len(pts):
            raise ValueError(f"{name} has no geometry")
        return pts.min(axis=0).tolist(), pts.max(axis=0).tolist()

    def _material(self, name: str, c: int, lj: float, lk: float, radius: float) -> tuple[tuple[float, float], ...]:
        """Spans along local axis c covered by faces that come within `radius` of the local line through (lj, lk),
        the other two local coordinates in ascending axis order."""
        lo, hi, j0, j1, k0, k1, js, ks = self._faces(name, c)
        near = (j0 - radius <= lj) & (lj <= j1 + radius) & (k0 - radius <= lk) & (lk <= k1 + radius)
        near[near] = ((js[near] - lj) ** 2 + (ks[near] - lk) ** 2 <= radius * radius).any(axis=1)
        return tuple(_merge(sorted(zip(lo[near].tolist(), hi[near].tolist()))))

    def _faces_along(self, name: str, c: int) -> tuple[np.ndarray, ...]:
        """Per triangle: its span along local axis c, its bounds on the other two axes, and its corners there."""
        tris = self.triangles_array(name)
        j, k = [x for x in range(3) if x != c]
        along, js, ks = tris[:, :, c], tris[:, :, j], tris[:, :, k]
        return along.min(axis=1), along.max(axis=1), js.min(axis=1), js.max(axis=1), ks.min(axis=1), ks.max(axis=1), js, ks

    def _holds_any(self, name: str, match: Callable[[str], bool]) -> bool:
        """Whether the file, or a file it references at any depth, references a primitive `match` accepts."""
        return any(match(_base(child)) or self._holds(child, match) for _, _, child in self._refs(name) or ())

    def _primitives(self, name: str, match: Callable[[str], bool]) -> Iterator[tuple[str, Matrix, Vec]]:
        """(file name, matrix, position) of every primitive `match` accepts, in the part's own frame; the walk
        does not go into a primitive it accepts. `match` is a key of a cache: pass the same function each time."""

        def walk(name: str, m: Matrix, t: Vec) -> Iterator[tuple[str, Matrix, Vec]]:
            for pos, n, child in self._refs(name) or ():
                base = _base(child)
                if match(base):
                    yield base, compose(m, n), apply(m, t, pos)
                elif self._holds(child, match):
                    yield from walk(child, compose(m, n), apply(m, t, pos))

        yield from walk(name, IDENTITY, (0, 0, 0))

    def _holes(self, name: str) -> tuple[tuple[tuple[Vec, str], tuple[str, ...]], ...]:
        """((position, axis letter), primitive names) of every hole in a part, in its own frame. A line that only
        `npeghol*` draws is the surface between two holes, and is left out."""
        found: dict[tuple, set[str]] = {}
        for base, world, at in self.hole_marks(name):
            axis = [abs(world[i][1]) for i in range(3)]
            found.setdefault((tuple(round(c, 1) for c in at), "XYZ"[axis.index(max(axis))]), set()).add(base)
        for at, letter in PLAIN_HOLES.get(name.replace("\\", "/").lower().rsplit("/", 1)[-1], ()):
            found.setdefault((at, letter), set()).add("cylinder")
        return tuple((k, tuple(sorted(v))) for k, v in sorted(found.items(), key=lambda kv: (kv[0][1], kv[0][0]))
                     if not all(base.startswith("npeghol") for base in v))

    def _hole_marks(self, name: str) -> tuple[tuple[str, Matrix, Vec], ...]:
        """(file name, matrix, position) of every hole primitive in a part, in its own frame, in file order. The
        primitive's local Y is the hole's axis. An axle moulded onto the part (SHAFTS) is left out, with the hole
        primitives that draw its edges."""
        marks = tuple(self._primitives(name, _hole_or_shaft))
        shafts = []
        for base, world, at in marks:
            if base.startswith(SHAFTS):
                ys = [p[1] for p in self.points(base)] or [0.0]
                shafts.append(tuple(apply(world, at, (0.0, y, 0.0)) for y in (min(ys), max(ys))))
        return tuple(m for m in marks if not m[0].startswith(SHAFTS) and not any(_near(m[2], a, b) for a, b in shafts))

    def _studs(self, name: str) -> tuple[tuple[Vec, Vec], ...]:
        """(base centre, unit direction it points) of every stud on a part's top, in its own frame."""
        out = []
        for _, world, at in self._primitives(name, STUDS.__contains__):
            up = tuple(-world[i][1] for i in range(3))
            n = math.sqrt(sum(c * c for c in up))
            out.append((tuple(round(c, 1) + 0.0 for c in at), tuple(round(c / n, 6) + 0.0 for c in up)))
        return tuple(sorted(set(out)))


@dataclass(eq=False)
class Solid:
    """One library part placed in some frame."""

    label: str
    part: str  # part id
    name: str  # file name as referenced
    rot: Matrix
    pos: Vec
    shapes: Shapes = field(repr=False)

    @functools.cached_property
    def points(self) -> list[Vec]:
        return list(map(tuple, self.points_array.tolist()))

    @functools.cached_property
    def points_array(self) -> np.ndarray:
        """Shape (n, 3): the rows are `points`."""
        return _moved(self.rot, self.pos, self.shapes.points_array(self.name))

    @property
    def shaped(self) -> bool:
        return len(self.shapes.points_array(self.name)) > 0

    @functools.cached_property
    def box(self) -> Box:
        if not self.shaped:
            return ([0.0] * 3, [0.0] * 3)
        if all(sorted(abs(x) for x in row) == [0.0, 0.0, 1.0] for row in self.rot):
            # Turned only by quarter turns: the corners of the part's own box give the same box as every point.
            lo, hi = self.shapes.box(self.name)
            return box([apply(self.rot, self.pos, (x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1])
                        for z in (lo[2], hi[2])])
        return self.points_array.min(axis=0).tolist(), self.points_array.max(axis=0).tolist()

    @functools.cached_property
    def triangles(self) -> list[Tri]:
        return [tuple(map(tuple, tri)) for tri in self.triangles_array.tolist()]

    @functools.cached_property
    def triangles_array(self) -> np.ndarray:
        """Shape (n, 3, 3): the rows are `triangles`."""
        return _moved(self.rot, self.pos, self.shapes.triangles_array(self.name))

    @functools.cached_property
    def triangle_bounds(self) -> tuple[np.ndarray, np.ndarray]:
        """Lowest and highest corner of each triangle, shape (n, 3) each."""
        return self.triangles_array.min(axis=1), self.triangles_array.max(axis=1)

    def axis(self, column: int) -> int | None:
        """Frame axis that the part's local axis `column` points along, if it is axis-aligned."""
        v = [abs(self.rot[i][column]) for i in range(3)]
        i = v.index(max(v))
        return i if v[i] > 0.999 else None

    def ends(self, i: int) -> tuple[float, float]:
        """Extent along frame axis i of a pin or axle."""
        lo, hi = self.shapes.box(self.name)
        return tuple(sorted(self.pos[i] + self.rot[i][0] * x for x in (lo[0], hi[0])))  # type: ignore[return-value]

    def material(self, i: int, pj: float, pk: float, radius: float) -> list[tuple[float, float]]:
        """Spans along axis i covered by faces that come within `radius` of the line through (pj, pk), ascending."""
        j, k = [x for x in range(3) if x != i]
        c = next((c for c in range(3) if abs(self.rot[i][c]) == 1.0), None)
        if c is None:
            return _spans(self.triangles_array, i, j, k, pj, pk, radius)
        # A local axis lies along i: the part's own spans on the same local line serve every copy of the part.
        line = [0.0, 0.0, 0.0]
        line[j], line[k] = pj, pk
        d = [line[r] - self.pos[r] for r in range(3)]
        local = [sum(self.rot[r][cc] * d[r] for r in range(3)) for cc in range(3)]
        lj, lk = [local[x] for x in range(3) if x != c]
        sign = self.rot[i][c]
        mapped = ((self.pos[i] + sign * lo, self.pos[i] + sign * hi) for lo, hi in self.shapes.material(
            self.name, c, lj, lk, radius))
        return sorted((min(a, b), max(a, b)) for a, b in mapped)

    def walls(self, i: int, pj: float, pk: float, radius: float) -> list[float]:
        """Where along axis i faces close an eighth or more of the circle of `radius` around the line through
        (pj, pk), ascending; faces within 1 LDU of each other are one place, their middle. What stands between the
        arms of a cross-shaped opening is narrower, however it is turned, and is no wall."""
        j, k = [x for x in range(3) if x != i]
        lo, hi = self.triangle_bounds
        near = ((lo[:, j] <= pj + radius) & (pj - radius <= hi[:, j]) & (lo[:, k] <= pk + radius)
                & (pk - radius <= hi[:, k]))
        tris = self.triangles_array[near]
        rings = []
        for n in range(8):
            angle = 0.2 + n * math.pi / 4  # off the axes, where faces meet
            rings.append(_crossings(tris, i, j, k, pj + radius * math.cos(angle), pk + radius * math.sin(angle)))
        closed = sorted(at for n in range(8) for at in rings[n].tolist()
                        if any((np.abs(rings[(n + side) % 8] - at) < 1).any() for side in (-1, 1)))
        return [(a + b) / 2 for a, b in _merge((at, at) for at in closed)]


def _near(p: Vec, a: Vec, b: Vec, within: float = 0.5) -> bool:
    """Whether p is within `within` of the segment from a to b."""
    ab, ap = [b[i] - a[i] for i in range(3)], [p[i] - a[i] for i in range(3)]
    length2 = sum(c * c for c in ab)
    t = 0.0 if length2 == 0 else min(1.0, max(0.0, sum(x * y for x, y in zip(ap, ab)) / length2))
    return sum((ap[i] - t * ab[i]) ** 2 for i in range(3)) <= within * within


def _spans(tris: np.ndarray, i: int, j: int, k: int, pj: float, pk: float, radius: float) -> list[tuple[float, float]]:
    """Spans along axis i of the triangles with a vertex within `radius` of the line through (pj, pk), merged
    across gaps of up to 1 LDU."""
    near = ((tris[:, :, j] - pj) ** 2 + (tris[:, :, k] - pk) ** 2 <= radius * radius).any(axis=1)
    along = tris[near][:, :, i]
    return _merge(sorted(zip(along.min(axis=1).tolist(), along.max(axis=1).tolist())))


def _merge(spans: Iterable[tuple[float, float]]) -> list[tuple[float, float]]:
    """Sorted spans joined across gaps of up to 1 LDU."""
    out: list[list[float]] = []
    for lo, hi in spans:
        if out and lo <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], hi)
        else:
            out.append([lo, hi])
    return [(lo, hi) for lo, hi in out]


def _crossings(tris: np.ndarray, i: int, j: int, k: int, pj: float, pk: float) -> np.ndarray:
    """Where along axis i the line through (pj, pk) crosses the triangles, in their order; a triangle parallel to
    the line is not crossed."""
    a, b, c = (tris[:, n] for n in range(3))
    det = (b[:, j] - a[:, j]) * (c[:, k] - a[:, k]) - (c[:, j] - a[:, j]) * (b[:, k] - a[:, k])
    flat = np.abs(det) < 1e-9
    a, b, c, det = a[~flat], b[~flat], c[~flat], det[~flat]
    l1 = ((pj - a[:, j]) * (c[:, k] - a[:, k]) - (c[:, j] - a[:, j]) * (pk - a[:, k])) / det
    l2 = ((b[:, j] - a[:, j]) * (pk - a[:, k]) - (pj - a[:, j]) * (b[:, k] - a[:, k])) / det
    outside = (l1 < -1e-6) | (l2 < -1e-6) | (l1 + l2 > 1 + 1e-6)
    return (a[:, i] + l1 * (b[:, i] - a[:, i]) + l2 * (c[:, i] - a[:, i]))[~outside]


def _ray_hit(q: Solid, i: int, j: int, k: int, pj: float, pk: float, start: float, d: int, reach: float) -> bool:
    """Does the line along axis i through (pj, pk) cross a triangle of q more than 0.5 and at most `reach` from
    `start` in direction d?"""
    lo, hi = q.triangle_bounds
    over = np.flatnonzero((lo[:, j] <= pj) & (pj <= hi[:, j]) & (lo[:, k] <= pk) & (pk <= hi[:, k]))
    if not len(over):
        return False
    at = (_crossings(q.triangles_array[over], i, j, k, pj, pk) - start) * d
    return bool(((0.5 < at) & (at <= reach)).any())


def first_blocker(solids: Iterable[Solid], i: int, pj: float, pk: float, start: float, d: int, *,
                  reach: float = math.inf, skip: Container[str] = ()) -> Solid | None:
    """First solid, in the given order, whose faces the ray along axis i through (pj, pk) crosses, from `start`
    in direction d; solids labelled in `skip` are ignored."""
    j, k = [x for x in range(3) if x != i]
    for q in solids:
        if q.label in skip:
            continue
        lo, hi = q.box
        if not (lo[j] <= pj <= hi[j] and lo[k] <= pk <= hi[k]) or (hi[i] if d > 0 else -lo[i]) <= start * d:
            continue
        if (lo[i] if d > 0 else -hi[i]) > start * d + reach:
            continue
        if _ray_hit(q, i, j, k, pj, pk, start, d, reach):
            return q
    return None
