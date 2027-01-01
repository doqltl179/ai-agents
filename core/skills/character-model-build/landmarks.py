"""Where the parts of a body and a face are: crotch, waist, armpits, neck, arms, legs, eyes. The other scripts measure with this.

The character looks towards -Y, stands upright, and holds the arms away from the body (an A or T pose).
"""
from __future__ import annotations

import fnmatch

import numpy as np

WRIST = 0.84        # of the arm with the palm
FAR = 1e3


class ModelError(Exception):
    """The model, or a name on the command line, does not fit; the text says where."""


def unit(v) -> np.ndarray:
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


# ---- Meshes of the scene

def gather(patterns):
    """Points and faces of the chosen objects as they render, in the scene."""
    import bpy
    points, faces, count = [], [], 0
    names = [o.name for o in bpy.context.scene.objects if o.type == "MESH"]
    lost = [p for p in patterns if not any(fnmatch.fnmatchcase(n, p) for n in names)]
    if lost:
        raise ModelError(f"no mesh fits {', '.join(lost)}; there are {', '.join(sorted(names))}")
    # An outline is a second skin that faces inwards: measured with it, the body would be inside out.
    outlines = [m for o in bpy.context.scene.objects for m in o.modifiers if m.type == "SOLIDIFY" and m.use_flip_normals and m.show_viewport]
    for modifier in outlines:
        modifier.show_viewport = False
    graph = bpy.context.evaluated_depsgraph_get()
    for name in names:
        if not any(fnmatch.fnmatchcase(name, p) for p in patterns):
            continue
        obj = bpy.data.objects[name].evaluated_get(graph)
        mesh = obj.to_mesh()
        flat = np.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get("co", flat)
        m = np.array(obj.matrix_world)
        points.append(flat.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3])
        faces += [tuple(i + count for i in p.vertices) for p in mesh.polygons]
        count += len(points[-1])
        obj.to_mesh_clear()
    for modifier in outlines:
        modifier.show_viewport = True
    return np.vstack(points), faces


def world(obj):
    points = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", points)
    m = np.array(obj.matrix_world)
    return points.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]


def irises_apart():
    """The distance between the irises, when an object «Iris» holds both, or None."""
    import bpy
    obj = bpy.data.objects.get("Iris")
    if obj is None or obj.type != "MESH":
        return None
    x = world(obj)[:, 0]
    return float((x[x > 0].min() + x[x > 0].max() - x[x < 0].min() - x[x < 0].max()) / 2)


def tree_of(objects):
    from mathutils.bvhtree import BVHTree
    points, faces, count = [], [], 0
    for obj in objects:
        points.append(world(obj))
        faces += [tuple(i + count for i in p.vertices) for p in obj.data.polygons]
        count += len(points[-1])
    points = np.vstack(points)
    return points, faces, BVHTree.FromPolygons([tuple(p) for p in points], faces)


# ---- Body

class Surface:
    """The skin, and how to find a place on it."""

    def __init__(self, points, faces):
        self.points, self.faces = np.asarray(points, float), [tuple(f) for f in faces]
        self._tree()

    def _tree(self):
        from mathutils.bvhtree import BVHTree
        self.tree = BVHTree.FromPolygons(self.points.tolist(), self.faces)

    def hit(self, start, ray, far=FAR):
        """The distance to the first skin in this direction, or nan."""
        found = self.tree.ray_cast(tuple(start), tuple(ray), far)
        return np.nan if found[0] is None else found[3]


def without_linings(points, faces, tall):
    """The faces without the inner side of a folded edge or a lining, which looks at the skin below."""
    from mathutils.bvhtree import BVHTree
    root = np.arange(len(points))

    def find(i):
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i
    for f in faces:
        for i in f[1:]:
            root[find(i)] = find(f[0])
    piece = np.array([find(f[0]) for f in faces])
    if len(set(piece.tolist())) == 1:
        return faces
    tree, inner, out = BVHTree.FromPolygons(points.tolist(), faces), np.zeros(len(faces), bool), []
    for i, f in enumerate(faces):
        p = points[list(f)]
        n = np.cross(p[2] - p[0], p[-1] - p[1])
        n /= max(np.linalg.norm(n), 1e-12)
        c = p.mean(0)
        _, _, j, _ = tree.ray_cast(tuple(c + n * tall * 1e-4), tuple(n), tall * 0.04)
        lining = j is not None and piece[j] != piece[i]
        if lining:             # its outer side lies right behind it
            _, m, j, _ = tree.ray_cast(tuple(c - n * tall * 1e-4), tuple(-n), tall * 0.008)
            lining = j is not None and piece[j] == piece[i] and n @ np.array(m) < -0.3
        inner[i] = lining
        out.append(n)
    # The rim between the outer and the inner side belongs to neither
    edge = {i for f, lined in zip(faces, inner) if lined for i in f}
    sides = {}
    for f, n, lined in zip(faces, out, inner):
        if not lined and not edge.intersection(f):
            for i in f:
                sides.setdefault(i, []).append(n)
    for k, f in enumerate(faces):
        if not inner[k] and edge.intersection(f):
            beside = [n for i in f for n in sides.get(i, [])]
            inner[k] = not beside or unit(np.mean(beside, 0)) @ out[k] < 0.6
    return [f for f, lined in zip(faces, inner) if not lined]


class Body(Surface):
    """Everything is in units of about one centimeter on an adult: 50 units from the crotch to the base of the neck."""

    def __init__(self, points, faces):
        points = np.asarray(points, float)
        super().__init__(points, without_linings(points, [tuple(f) for f in faces], np.ptp(points[:, 2])))
        self.size = 1.0
        self._landmarks()

    def _landmarks(self):
        low, high = self.points.min(0), self.points.max(0)
        tall, middle = high[2] - low[2], (low[1] + high[1]) / 2
        step = tall / 420
        ups = [self.hit((0, middle + k * tall / 60, low[2] - tall), (0, 0, 1)) for k in range(-3, 4)]
        if np.isnan(ups).all():
            raise ModelError("there is no body above the middle of the floor; does --body name the whole body?")
        crotch = low[2] - tall + np.nanmin(ups)
        zs = np.arange(crotch + 2 * step, high[2] - step, step)
        xs = np.arange(0, high[0] + step, step)
        mask = np.array([[not np.isnan(self.hit((x, low[1] - tall, z), (0, 1, 0))) for x in xs] for z in zs])
        gaps = []          # for each height: the edge of the trunk, and the middle of the gap to the arm
        for row in mask:
            off = np.flatnonzero(~row)
            edge = off[0] if len(off) else len(row)
            beyond = np.flatnonzero(row[edge:])
            gaps.append((xs[min(edge, len(xs) - 1)], xs[edge + beyond[0]] if len(beyond) else np.nan))
        gaps = np.array(gaps)
        open_rows = np.flatnonzero(~np.isnan(gaps[:, 1]))
        open_rows = open_rows[zs[open_rows] < crotch + 0.45 * tall]
        # the topmost gap of the run that begins lowest: hair or ears further up do not count
        if not len(open_rows):
            raise ModelError("no gap between arm and body: bring the arms into an A or T pose first")
        runs = np.split(open_rows, np.flatnonzero(np.diff(open_rows) > 3) + 1)
        run = max(runs, key=len)
        pit = run[-1]
        self.gap = (zs[run], gaps[run].mean(1))
        half = gaps[:, 0]
        best, at = np.inf, None
        for i in range(pit + 1, len(zs)):
            if half[i] < best:
                best, at = half[i], i
            elif half[i] > 1.18 * best and best < 0.62 * half[pit + 2:pit + 12].max():
                break
        base = at
        while base > pit and half[base] < 1.28 * best:
            base -= 1
        self.size = (zs[base] - crotch) / 50
        trunk = slice(int(np.searchsorted(zs, crotch + 0.40 * (zs[pit] - crotch))), int(np.searchsorted(zs, crotch + 0.72 * (zs[pit] - crotch))))
        slim = np.convolve(np.pad(half[trunk], 3, "edge"), np.ones(7) / 7, "valid")
        waist = trunk.start + int(np.argmin(slim)) if slim.min() < 0.97 * min(slim[0], slim[-1]) else (trunk.start + trunk.stop) // 2
        s = self.size
        self.points /= s
        self._tree()
        self.gap = (self.gap[0] / s, self.gap[1] / s)
        self.floor, self.top = low[2] / s, high[2] / s
        self.crotch, self.waist, self.armpit = crotch / s, zs[waist] / s, zs[pit] / s
        self.armpit_x = gaps[pit].mean() / s
        self.neck, self.neck_half, self.neck_base = zs[at] / s, best / s, zs[base] / s
        self._arms()
        self._legs()

    def trunk_axis(self, z):
        """The middle of the trunk from front to back at this height."""
        front, back = self.hit((0, -FAR / 2, z), (0, 1, 0)), self.hit((0, FAR / 2, z), (0, -1, 0))
        if np.isnan(front + back):
            return 0.0
        return ((front - FAR / 2) + (FAR / 2 - back)) / 2

    def _centers(self, curve, rays=16, rounds=2):
        """Moves a rough line through a limb into its middle, and measures how thick the limb is around it."""
        turn = np.linspace(0, 2 * np.pi, rays, endpoint=False)
        for _ in range(rounds):
            along = unit(np.gradient(curve, axis=0))
            side, front = self.frames(along)
            thick = np.full((len(curve), rays), np.nan)
            for i, c in enumerate(curve):
                for j, a in enumerate(turn):
                    thick[i, j] = self.hit(c, np.cos(a) * side[i] + np.sin(a) * front[i], 30)
            known = ~np.isnan(thick)
            sure = known.sum(1) > rays * 0.6
            shift = np.stack([np.nansum(np.cos(turn) * thick, 1), np.nansum(np.sin(turn) * thick, 1)], 1) / np.maximum(known.sum(1), 1)[:, None] * 1.0
            shift[~sure] = 0
            for _ in range(3):
                shift[1:-1] = (shift[:-2] + 2 * shift[1:-1] + shift[2:]) / 4
            curve = curve + shift[:, :1] * side + shift[:, 1:] * front
        return curve, np.nanmean(thick, 1)

    @staticmethod
    def frames(along):
        """For each direction along a limb: across it and up or outwards, and across it and to the front."""
        front = np.broadcast_to((0.0, -1.0, 0.0), along.shape)
        front = unit(front - (front * along).sum(1, keepdims=True) * along)
        return np.cross(front, along), front

    def _arms(self):
        p = self.points
        border = np.interp(p[:, 2], *self.gap, left=np.nan, right=self.armpit_x)
        arm = p[(p[:, 0] > np.nan_to_num(border, nan=np.inf)) & (p[:, 0] > self.armpit_x) & (p[:, 2] < self.neck_base)]
        if len(arm) < 50:
            raise ModelError("no arm found beside the body")
        middle = arm.mean(0)
        _, _, axes = np.linalg.svd(arm - middle, full_matrices=False)
        d = axes[0] * np.sign(axes[0][0])
        along = (arm - middle) @ d
        low, high = along.min(), along.max()
        line = middle + np.linspace(low + 3, high - 1, 40)[:, None] * d
        # the middle of the points of each slice first, since a bent arm leaves the straight line
        for i, t in enumerate(np.linspace(low + 3, high - 1, 40)):
            near = arm[np.abs(along - t) < (high - low) / 30]
            if len(near) > 3:
                line[i] = (near.min(0) + near.max(0)) / 2
        for _ in range(4):
            line[1:-1] = (line[:-2] + line[1:-1] * 2 + line[2:]) / 4
        line, thick = self._centers(line)
        length = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
        part = length / length[-1]
        inside = (part > 0.5) & (part < 0.86)
        wrist = np.flatnonzero(inside)[np.nanargmin(thick[inside])]
        least = thick[wrist]
        # A thin arm stays thin for a while: the wrist is where the hand begins.
        while part[wrist + 1] < 0.9 and thick[wrist + 1] <= (1.25 if part[wrist + 1] < WRIST else 1.10) * least:
            wrist += 1
        # Only where the arm hangs free is its middle sure; from there the line runs on straight into the shoulder.
        free = max(2, int(np.argmax((line[:, 2] < self.armpit - 1) | (line[:, 0] > self.armpit_x + 6))))
        keep = line[free:wrist + 1]
        back = unit((keep[0] - keep[min(5, len(keep) - 1)])[None])[0]
        count = max(2, int((keep[0, 0] - self.armpit_x) / max(-back[0], 0.15)))
        keep = np.vstack([keep[0] + back * np.arange(count, 0, -1)[:, None], keep])
        steps = np.r_[0, np.cumsum(np.linalg.norm(np.diff(keep, axis=0), axis=1))]
        self.shoulder, self.arm_end = keep[0], steps[-1]

    def _legs(self):
        zs = np.linspace(self.floor + 2, self.crotch - 1, 60)
        reach = np.arange(0.25, 60, 0.5)
        middle = []
        for z in zs:
            seen = np.array([not np.isnan(self.hit((x, -FAR / 2, z), (0, 1, 0))) for x in reach])
            first = np.flatnonzero(seen)
            if not len(first):
                middle.append((np.nan,) * 3)
                continue
            end = first[0] + np.argmin(np.r_[seen[first[0]:], False])
            x = (reach[first[0]] + reach[end - 1]) / 2
            front, back = self.hit((x, -FAR / 2, z), (0, 1, 0)), self.hit((x, FAR / 2, z), (0, -1, 0))
            middle.append((x, (front - back) / 2, z))
        middle = np.array(middle)
        ok = ~np.isnan(middle[:, 0])
        line = np.stack([np.interp(zs, zs[ok], middle[ok, 0]), np.interp(zs, zs[ok], middle[ok, 1]), zs], 1)
        for _ in range(6):
            line[1:-1] = (line[:-2] + line[1:-1] * 2 + line[2:]) / 4
        wide = []
        for c in line:
            across = [self.hit(c, (np.cos(a), np.sin(a), 0), 30) for a in np.linspace(0, 2 * np.pi, 12, endpoint=False)]
            wide.append(np.nanmean(across) if not np.isnan(across).all() else np.nan)
        wide = np.array(wide)
        calf = (zs > self.floor + 0.05 * (self.crotch - self.floor)) & (zs < self.floor + 0.35 * (self.crotch - self.floor))
        self.ankle = zs[calf][np.nanargmin(wide[calf])]

    def describe(self) -> list[str]:
        return [
            f"one unit is {self.size:.4f} of the scene, about a centimeter on an adult",
            f"heights above the floor: crotch {self.crotch - self.floor:.1f}, waist {self.waist - self.floor:.1f}, armpit {self.armpit - self.floor:.1f}, "
            f"base of the neck {self.neck_base - self.floor:.1f}, ankle {self.ankle - self.floor:.1f}",
            f"armpit {self.armpit_x:.1f} from the middle; neck {2 * self.neck_half:.1f} wide; arm {self.arm_end:.1f} long to the wrist",
        ]


# ---- Face

class Face:
    """The left eye: where its opening is, how high it lies, and the distance between the pupils, the unit for everything in the face."""

    def __init__(self, points, faces, cast, apart=None):
        """cast(x, z): the first skin seen from the front as (y, its normal), or None. apart: the distance between the irises, when known."""
        self.points, self.faces, self.cast = points, faces, cast
        ring = points[self.find_hole()]
        self.middle = np.array([(ring[:, 0].min() + ring[:, 0].max()) / 2, (ring[:, 2].min() + ring[:, 2].max()) / 2])
        size = max(np.ptp(ring[:, 0]), np.ptp(ring[:, 2]))
        self.unit = 2 * size   # until the rim is known
        seen = [i for i in np.flatnonzero((np.abs(points[:, 0] - self.middle[0]) < 2.2 * size) & (points[:, 0] > 0)
                                          & (np.abs(points[:, 2] - self.middle[1]) < 1.8 * size)) if self.sees(i)]
        self.seen = np.array(seen, int)
        if len(self.seen) < 40:
            raise ModelError("too little skin was found around the eyes; --skin has to name the object with the face")
        flat = points[self.seen][:, [0, 2]]
        axes = np.array([np.ptp(ring[:, 0]), np.ptp(ring[:, 2])]) / 2 + 0.33 * size
        self.rim = self.find_rim(self.through(self.seen[(((flat - self.middle) / axes) ** 2).sum(1) > 1]), size)
        beyond = ~inside(flat, self.rim) & (away(flat, self.rim) > 0.05 * size)
        self.rim = self.find_rim(self.through(self.seen[beyond]), size)
        left, right = self.rim[self.rim[:, 0].argmin()], self.rim[self.rim[:, 0].argmax()]
        self.height = (left[1] + right[1]) / 2
        self.unit = apart or self.measure_unit()

    def measure_unit(self):
        """The distance between the two irises: on every accepted face the middle of the rim lies at 0.575 of it."""
        return (self.rim[:, 0].min() + self.rim[:, 0].max()) / 2 / 0.575

    def sees(self, i):
        hit = self.cast(self.points[i, 0], self.points[i, 2])
        return bool(hit) and -hit[1][1] > 0.08 and abs(hit[0] - self.points[i, 1]) < 0.01 * self.unit

    def find_hole(self):
        """The edge of the hole."""
        points, count = self.points, {}
        for face in self.faces:
            for a, b in zip(face, (*face[1:], face[0])):
                key = (min(a, b), max(a, b))
                count[key] = count.get(key, 0) + 1
        near: dict = {}
        for (a, b), n in count.items():
            if n == 1:
                near.setdefault(a, []).append(b)
                near.setdefault(b, []).append(a)
        front = (points[:, 1].min() + points[:, 1].max()) / 2
        found, done = [], set()
        for start in near:
            if start not in done:
                loop = spread(start, near)
                done |= loop
                p = points[list(loop)]
                low, high = p[:, 0].min(), p[:, 0].max()   # close to the middle, and wide for that
                if len(p) >= 8 and low > 0 and p[:, 1].mean() < front and 1.4 * low < high - low < 20 * low:
                    found.append(list(loop))
        if not found:
            raise ModelError("the skin has no opening for the eyes; cut one with a wall behind its edge, per «Order» in head-and-face.md, "
                            "or name the object that has it with --skin")
        return max(found, key=lambda loop: np.ptp(points[loop][:, 0]))

    def through(self, chosen):
        """The surface through these points, in the present unit."""
        if len(chosen) > 900:
            chosen = chosen[np.linspace(0, len(chosen) - 1, 900).astype(int)]
        p = self.points[chosen] / self.unit
        return span(p[:, [0, 2]], p[:, 1])

    def find_rim(self, surface, size):
        """The rim of the opening: from its middle outwards, the first skin that points where the face points there. The
        wall behind the rim can be seen from the front as well, but it points across the opening."""
        def out(at, e=0.02):
            x, z = at / self.unit
            return unit(np.array([(float(surface(x + e, z)) - float(surface(x - e, z))) / (2 * e), -1.0,
                                  (float(surface(x, z + e)) - float(surface(x, z - e))) / (2 * e)]))
        rim = []
        for angle in np.linspace(0, 2 * np.pi, 120, endpoint=False):
            way = np.array([np.cos(angle), np.sin(angle)])
            for r in np.arange(0.1, 1.0, 0.006) * size:
                at = self.middle + way * r
                hit = self.cast(*at)
                if hit and float(out(at) @ hit[1]) > 0.86:
                    break
            rim.append(at)
        rim = np.array(rim)
        around = [np.roll(rim, k, 0) for k in (-2, -1, 0, 1, 2)]
        return np.median(around, 0) * 0.5 + np.mean(around[1:4], 0) * 0.5


def spread(start, near):
    """Every point that can be reached from the start."""
    seen, todo = {start}, [start]
    while todo:
        for b in near[todo.pop()]:
            if b not in seen:
                seen.add(b)
                todo.append(b)
    return seen


def span(q, y):
    """A surface through the points that crosses a hole like a taut cloth, without a dent."""
    n = len(q)
    a = np.zeros((n + 3, n + 3))
    a[:n, :n] = -np.linalg.norm(q[:, None] - q[None], axis=2) + np.eye(n) * 1e-3
    a[:n, n] = a[n, :n] = 1
    a[:n, n + 1:], a[n + 1:, :n] = q, q.T
    w = np.linalg.solve(a, np.r_[y, 0, 0, 0])

    def surface(x, z):
        s = np.stack([np.ravel(x), np.ravel(z)], 1)
        return (-np.linalg.norm(s[:, None] - q[None], axis=2) @ w[:n] + w[n] + s @ w[n + 1:]).reshape(np.shape(x))
    return surface


def away(points, line):
    """Distance of points in the plane from a closed line."""
    a, b = line, np.roll(line, -1, 0)
    ab = b - a
    t = np.clip(((points[:, None] - a) * ab).sum(2) / np.maximum((ab * ab).sum(1), 1e-18), 0, 1)
    return np.linalg.norm(points[:, None] - (a + ab * t[..., None]), axis=2).min(1)


def inside(points, line):
    a, b = line, np.roll(line, -1, 0)
    x, z = points[:, None, 0], points[:, None, 1]
    cross = ((a[:, 1] > z) != (b[:, 1] > z)) & (
        x < (b[:, 0] - a[:, 0]) * (z - a[:, 1]) / np.where(b[:, 1] == a[:, 1], 1e-12, b[:, 1] - a[:, 1]) + a[:, 0])
    return cross.sum(1) % 2 == 1
