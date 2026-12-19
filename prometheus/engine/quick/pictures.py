"""Orthographic part drawings with stable balloon numbers for draft caught steel."""

import struct
import zlib
from pathlib import Path

# The renderer loads NumPy on the first draw so importing the entry point is cheap.
np = None

_VIEWS = {
    "pull-iso": ("PULL SIDE ISOMETRIC", (-1, -1.6, 1.5)),
    "opposite-iso": ("OPPOSITE SIDE ISOMETRIC", (1, 1.6, -1.5)),
    "parting": ("PARTING VIEW", (0, 0, 1)),
    "across-pull": ("ACROSS PULL", (0, -1, 0)),
}

# Five bits per row, most significant bit on the left.
_FONT = {
    "0": (14, 17, 19, 21, 25, 17, 14), "1": (4, 12, 4, 4, 4, 4, 14),
    "2": (14, 17, 1, 2, 4, 8, 31), "3": (30, 1, 1, 14, 1, 1, 30),
    "4": (2, 6, 10, 18, 31, 2, 2), "5": (31, 16, 16, 30, 1, 1, 30),
    "6": (14, 16, 16, 30, 17, 17, 14), "7": (31, 1, 2, 4, 8, 8, 8),
    "8": (14, 17, 17, 14, 17, 17, 14), "9": (14, 17, 17, 15, 1, 1, 14),
    "A": (14, 17, 17, 31, 17, 17, 17), "C": (14, 17, 16, 16, 16, 17, 14),
    "D": (30, 17, 17, 17, 17, 17, 30), "E": (31, 16, 16, 30, 16, 16, 31),
    "F": (31, 16, 16, 30, 16, 16, 16), "G": (14, 17, 16, 23, 17, 17, 14),
    "H": (17, 17, 17, 31, 17, 17, 17), "I": (14, 4, 4, 4, 4, 4, 14),
    "L": (16, 16, 16, 16, 16, 16, 31), "M": (17, 27, 21, 21, 17, 17, 17),
    "N": (17, 25, 21, 19, 17, 17, 17), "O": (14, 17, 17, 17, 17, 17, 14),
    "P": (30, 17, 17, 30, 16, 16, 16), "R": (30, 17, 17, 30, 20, 18, 17),
    "S": (15, 16, 16, 14, 1, 1, 30), "T": (31, 4, 4, 4, 4, 4, 4),
    "U": (17, 17, 17, 17, 17, 17, 14), "V": (17, 17, 17, 17, 17, 10, 4),
    "W": (17, 17, 17, 21, 21, 21, 10), " ": (0, 0, 0, 0, 0, 0, 0),
}


def _unit(vector):
    scaled = vector / np.max(np.abs(vector))
    return scaled / np.linalg.norm(scaled)


def _pull_frame(pull):
    # Keep the parting view's horizontal and vertical axes stable under small tilts.
    guide = np.array([1., 0., 0.]) if abs(pull[0]) < .9 else np.array([0., 1., 0.])
    right = _unit(guide - np.dot(guide, pull) * pull)
    return np.stack((right, np.cross(pull, right), pull))


def _camera(frame, view):
    toward = _unit(view @ frame)
    up = frame[1] if view[0] == view[1] == 0 else frame[2]
    right = _unit(np.cross(up, toward))
    return np.stack((right, np.cross(toward, right), toward))


def _mesh_edges(triangles, normal):
    """Weld triangle vertices at 0.1 micrometre and group edges by vertex pair."""
    vertices = triangles.reshape(-1, 3)
    _, first, index = np.unique(np.round(vertices, 4), axis=0,
                                return_index=True, return_inverse=True)
    faces = index.reshape(-1, 3)
    edges = np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1)
    keys = edges[:, 0] * len(first) + edges[:, 1]
    order = np.argsort(keys)
    edges, keys = edges[order], keys[order]
    face = order // 3
    paired = keys[:-1] == keys[1:]
    left, right = face[:-1][paired], face[1:][paired]
    crease = np.einsum("ij,ij->i", normal[left], normal[right]) < np.cos(np.pi / 6)
    boundary = ~np.r_[paired, False] & ~np.r_[False, paired]
    return first, edges[boundary], edges[:-1][paired], left, right, crease


def _span_indices(counts):
    """Expand run lengths into their run indices and offsets within each run."""
    starts = np.cumsum(counts) - counts
    run = np.repeat(np.arange(len(counts)), counts)
    return run, np.arange(len(run)) - starts[run]


def _depth_buffer(screen, shades, width, height):
    """Fill horizontal spans at pixel centers, packing shade into the depth word."""
    buffer = np.zeros(width * height, dtype=np.uint32)
    if not len(screen):
        return buffer.reshape(height, width), 1., 0.

    bottom = screen[..., 2].min()
    resolution = ((1 << 24) - 2) / max(1., np.ptp(screen[..., 2]))
    order = np.argsort(screen[..., 1], axis=1)
    a, b, c = np.take_along_axis(screen, order[..., None], axis=1).transpose(1, 2, 0)
    ab, ac, bc = b - a, c - a, c - b
    determinant = ab[0] * ac[1] - ac[0] * ab[1]

    # Enumerate only rows the triangle touches, then only pixels inside each row.
    top = np.maximum(0, np.ceil(a[1] - 1e-7).astype(int))
    end = np.minimum(height, np.floor(c[1] + 1e-7).astype(int) + 1)
    rows = np.where(np.abs(determinant) > 1e-10, np.maximum(0, end - top), 0)
    triangle, dy = _span_indices(rows)
    y = top[triangle] + dy
    above = y < b[1, triangle]
    edge_start = np.where(above, a[1, triangle], b[1, triangle])
    edge_x = np.where(above, a[0, triangle], b[0, triangle])

    # A horizontal top or bottom is covered between the two edge intersections.
    above_slope = ab[0] / np.where(ab[1] > 0, ab[1], 1.)
    below_slope = bc[0] / np.where(bc[1] > 0, bc[1], 1.)
    short_x = edge_x + (y - edge_start) * np.where(above, above_slope[triangle], below_slope[triangle])
    long_slope = ac[0] / np.where(ac[1] > 0, ac[1], 1.)
    long_x = a[0, triangle] + (y - a[1, triangle]) * long_slope[triangle]
    start = np.maximum(0, np.ceil(np.minimum(short_x, long_x) - 1e-7).astype(int))
    stop = np.minimum(width, np.floor(np.maximum(short_x, long_x) + 1e-7).astype(int) + 1)
    counts = np.maximum(0, stop - start)

    determinant = np.where(rows > 0, determinant, 1.)
    dz_dx = (ab[2] * ac[1] - ac[2] * ab[1]) / determinant
    dz_dy = (ab[0] * ac[2] - ac[0] * ab[2]) / determinant
    z_at_start = (a[2, triangle] + dz_dx[triangle] * (start - a[0, triangle])
                  + dz_dy[triangle] * (y - a[1, triangle]))
    # Bound the memory for meshes with many layers over the same screen pixels.
    ends = np.cumsum(counts)
    batch = 250_000
    breaks = np.searchsorted(ends, np.arange(batch, counts.sum(), batch))
    for lo, hi in zip(np.r_[0, breaks], np.r_[breaks, len(counts)]):
        span, dx = _span_indices(counts[lo:hi])
        span += lo
        z = z_at_start[span] + dx * dz_dx[triangle[span]]
        depth = np.clip((z - bottom) * resolution + 1, 1, (1 << 24) - 1).astype(np.uint32)
        packed = (depth << 8) | shades[triangle[span]]
        np.maximum.at(buffer, y[span] * width + start[span] + dx, packed)
    return buffer.reshape(height, width), resolution, bottom


def _part_image(screen, camera_normal, topology, width, height):
    # Light from the upper left. Orient both sides of open meshes toward the camera.
    facing = np.where(camera_normal[:, 2:3] >= 0, camera_normal, -camera_normal)
    illumination = np.clip(np.einsum("ij,j->i", facing, [-.36, .45, .82]), 0, 1)
    shades = (165 + 73 * illumination).astype(np.uint32)
    packed, resolution, bottom = _depth_buffer(screen, shades, width, height)
    depth = (packed >> 8).astype(np.int32)
    grey = np.where(depth, packed & 255, 255).astype(np.uint8)

    # Put a silhouette on the foreground side of a depth discontinuity.
    for z, g in ((depth, grey), (depth.T, grey.T)):
        jump = z[:, 1:] - z[:, :-1]
        fore = z[:, 1:] != 0
        back = z[:, :-1] != 0
        g[:, 1:][fore & (~back | (jump > 6 * resolution))] = 66
        g[:, :-1][back & (~fore | (jump < -6 * resolution))] = 66

    if topology is not None:
        first, boundary, pairs, left, right, crease = topology
        front = camera_normal[:, 2] >= 0
        edges = np.concatenate((boundary, pairs[crease | (front[left] != front[right])]))
        a, b = screen.reshape(-1, 3)[first][edges].transpose(1, 0, 2)
        projected_length = np.linalg.norm((b - a)[:, :2], axis=1)
        samples = np.maximum(1, np.ceil(projected_length * 1.5).astype(int))
        segment, t = _span_indices(samples + 1)
        points = a[segment] + (b - a)[segment] * (t / samples[segment])[:, None]
        x, y = np.rint(points[:, :2]).astype(int).T
        # Nearby raster samples account for pixel rounding on sloped faces.
        near = np.minimum.reduce((depth[y, x], depth[y - 1, x], depth[y + 1, x],
                                  depth[y, x - 1], depth[y, x + 1]))
        visible = (points[:, 2] - bottom + 1.25) * resolution + 1 >= near
        grey[y[visible], x[visible]] = 55
    return np.repeat(grey[:, :, None], 3, axis=2), depth, resolution, bottom


def _hidden(marks, depth, resolution, bottom, slack):
    """True where more of the part lies in front of an anchor than its slack (screen units)."""
    x, y = np.rint(marks[:, :2]).astype(int).T
    height, width = depth.shape
    inside = (x >= 0) & (x < width) & (y >= 0) & (y < height)
    found = np.zeros(len(marks), dtype=np.int64)
    found[inside] = depth[y[inside], x[inside]]
    return (found > 0) & ((found - 1) / resolution + bottom - marks[:, 2] > slack)


def _text(image, x, y, text, scale, ink):
    for i, char in enumerate(text):
        bits = np.array(_FONT[char])[:, None] & (16 >> np.arange(5))
        stamp = bits.astype(bool).repeat(scale, axis=0).repeat(scale, axis=1)
        left = x + 6 * scale * i
        image[y:y + 7 * scale, left:left + 5 * scale][stamp] = ink


def _disk(image, point, radius, ink, blend=False, hole=0):
    x, y = np.rint(point).astype(int)
    h, w = image.shape[:2]
    x0, x1 = max(0, x - radius), min(w, x + radius + 1)
    y0, y1 = max(0, y - radius), min(h, y + radius + 1)
    distance = (np.arange(y0, y1)[:, None] - y)**2 + (np.arange(x0, x1) - x)**2
    mask = (distance <= radius**2) & (distance >= hole**2)
    patch = image[y0:y1, x0:x1]
    patch[mask] = (patch[mask].astype(int) + ink) // 2 if blend else ink


def _line(image, a, b, ink, bold=False):
    n = max(2, int(np.ceil(np.linalg.norm(b - a) * 1.5)) + 1)
    x, y = np.rint(np.linspace(a, b, n)).astype(int).T
    image[y, x] = ink
    if bold:
        image[y + 1, x] = ink
        image[y, x + 1] = ink


def _arrow(image, point, direction, length):
    run = np.linalg.norm(direction[:2])
    if run < .08:
        # Engineering view convention: dot toward the viewer, cross away.
        _disk(image, point, 5, 40)
        _disk(image, point, 4, 255)
        if direction[2] >= 0:
            _disk(image, point, 1, 40)
        else:
            for corner in (np.array([2, 2]), np.array([2, -2])):
                _line(image, point - corner, point + corner, 40)
        return
    along = direction[:2] / run
    tip = point + length * along
    base = tip - min(9, length * .28) * along
    side = min(4, length * .12) * np.array([-along[1], along[0]])
    _line(image, point, tip, 33, bold=True)
    # Fill the arrowhead from its base to the tip.
    for point_on_base in np.linspace(base - side, base + side, 13):
        _line(image, point_on_base, tip, 33)


def _uncross_leaders(centers, leaders):
    """Swap balloon slots for crossing leaders. Each swap shortens their total run."""
    elbows, tips = leaders[:, 1], leaders[:, 2]

    def cross(a, b):
        return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]

    while True:
        runs = elbows - tips
        delta = tips - tips[:, None]
        sides = cross(runs[:, None], delta) * cross(runs[:, None], delta + runs)
        pairs = np.flatnonzero(np.triu((sides < -1e-9) & (sides.T < -1e-9), k=1))
        if not len(pairs):
            return
        pair = list(divmod(int(pairs[0]), len(leaders)))
        centers[pair] = centers[pair[::-1]]
        leaders[pair, :2] = leaders[pair[::-1], :2]


def _balloons(points, width, height, top, radius, margin):
    """Return centers and two-segment leaders. All elbows are inside the gutters."""
    space = 2 * radius + 5
    low, high = top + radius, height - margin - radius - 1
    capacity = (high - low) // space + 1
    if len(points) > 2 * capacity:
        raise ValueError("Image is too small for this many balloons. Increase size.")
    by_x = np.argsort(points[:, 0], kind="stable")
    left = np.count_nonzero(points[:, 0] < width / 2)
    split = int(np.clip(left, max(0, len(points) - capacity), capacity))
    centers = np.empty_like(points)
    leaders = np.empty((len(points), 3, 2))
    for group, sign in ((by_x[:split], 1), (by_x[split:], -1)):
        group = group[np.argsort(points[group, 1], kind="stable")]
        spacing = np.arange(len(group)) * space
        wanted = np.rint(points[group, 1]) - spacing
        y = np.clip(np.maximum.accumulate(wanted), low, high - (len(group) - 1) * space) + spacing
        x = margin + radius if sign == 1 else width - margin - radius - 1
        centers[group] = np.column_stack((np.full(len(group), x), y))
        leaders[group, 0] = centers[group] + [sign * radius, 0]
        leaders[group, 1] = centers[group] + [sign * (radius + 9), 0]
        leaders[group, 2] = points[group]
    _uncross_leaders(centers, leaders)
    return centers, leaders


def _projection(triangles, points, camera, width, height, top, side, bottom):
    projected = triangles @ camera.T
    marks = points @ camera.T
    xy = np.concatenate((projected[..., :2].reshape(-1, 2), marks[:, :2], np.zeros((1, 2))))
    low, high = xy.min(axis=0), xy.max(axis=0)
    room = np.array([width - 2 * side, height - top - bottom])
    span = high - low
    scale = min(room[span > 0] / span[span > 0], default=1.)
    origin = np.array([width / 2, (height + top - bottom) / 2])
    center = np.r_[(high + low) / 2, 0]
    multiplier = scale * np.array([1, -1, 1])
    offset = np.r_[origin, 0]
    return (projected - center) * multiplier + offset, (marks - center) * multiplier + offset, scale


def _write_png(path, image):
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))

    height, width, _ = image.shape
    # PNG Sub filter: predict each byte from the corresponding channel at its left.
    rows = np.empty((height, 1 + width * 3), dtype=np.uint8)
    rows[:, 0] = 1
    rgb = rows[:, 1:].reshape(height, width, 3)
    rgb[:, 0] = image[:, 0]
    np.subtract(image[:, 1:], image[:, :-1], out=rgb[:, 1:])
    path.write_bytes(b"\x89PNG\r\n\x1a\n"
                     + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows.tobytes(), level=3))
                     + chunk(b"IEND", b""))


def _action_words(kind, direction):
    if kind not in ("slider", "lifter") or not np.any(direction):
        return "none"
    # Keep angled actions angled in the legend.
    components = [(axis, val) for axis, val in zip("XYZ", direction) if abs(val) >= .005]
    if len(components) == 1:
        axis, value = components[0]
        return f"{kind} {'+' if value > 0 else '-'}{axis}"
    return kind + " " + " ".join(f"{value:+.2f}{axis}" for axis, value in components)


def draw(triangles, pull, lumps, out_dir, size=900, views=None) -> dict:
    """Write the views as PNGs and return their paths and input-ordered legend.

    The default order is `pull-iso`, `opposite-iso`, `parting`, and `across-pull`.
    Pass a sequence of view names to choose the output order and subset.
    The longest side is `size`, grown only when the gutters cannot hold every balloon.
    Every supplied lump is drawn as draft caught steel: a filled dot when its anchor is in sight,
    a ring when the part lies in front of it. `hidden` lists those ringed balloon numbers per view.
    """
    global np
    import numpy as np

    names = tuple(_VIEWS if views is None else (views,) if isinstance(views, str) else views)
    if any(name not in _VIEWS for name in names) or len(set(names)) != len(names):
        raise ValueError(f"Choose distinct views from {', '.join(_VIEWS)}.")
    if size < 180:
        raise ValueError("Image size must be at least 180 pixels.")
    tri = np.asarray(triangles, dtype=float)
    if tri.ndim != 3 or tri.shape[1:] != (3, 3) or not np.isfinite(tri).all():
        raise ValueError("Triangles must be a finite array with shape (n, 3, 3).")
    pull = np.asarray(pull, dtype=float)
    if pull.shape != (3,) or not np.isfinite(pull).all() or not np.any(pull):
        raise ValueError("Pull must be a finite, nonzero 3-vector.")
    pull = _unit(pull)
    points = np.asarray([lump["at"] for lump in lumps], dtype=float)
    if not len(lumps):
        points = np.empty((0, 3))
    if points.shape != (len(lumps), 3) or not np.isfinite(points).all():
        raise ValueError("Each lump must have a finite 3-vector at its anchor.")
    center = (tri.min(axis=(0, 1)) + tri.max(axis=(0, 1))) / 2 if len(tri) else np.zeros(3)
    tri, points = tri - center, points - center
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-30)
    topology = _mesh_edges(tri, normal) if len(tri) else None
    legend, actions = [], []
    for i, lump in enumerate(lumps, 1):
        action = lump.get("action") or {}
        kind, direction = action.get("kind"), action.get("dir")
        direction = np.asarray(direction if direction is not None else [0., 0., 0.], dtype=float)
        direction = _unit(direction) if np.any(direction) else direction
        actions.append(direction if kind in ("slider", "lifter") else np.zeros(3))
        legend.append(dict(n=i, name=lump["name"], feature=lump.get("feature"),
                           mm3=float(lump["mm3"]), action=_action_words(kind, direction)))

    # Grow the image past `size` only when its two gutters cannot hold every balloon.
    while True:
        width, height = size, round(.72 * size)
        margin = max(6, size // 45)
        font = max(1, size // 450)
        title_font = min(font, max(1, (width - 2 * margin - 56) // (6 * 23)))
        header = margin + max(29, 20 * title_font)
        digits = len(str(len(lumps)))
        label_font = font
        radius = 3 + int(np.ceil(np.hypot((6 * digits - 1) / 2, 3.5) * label_font))
        if len(lumps) > 2 * ((height - margin - header - 2 * radius - 1) // (2 * radius + 5) + 1):
            label_font = 1
            radius = 3 + int(np.ceil(np.hypot((6 * digits - 1) / 2, 3.5)))
        if len(lumps) <= 2 * ((height - margin - header - 2 * radius - 1) // (2 * radius + 5) + 1):
            break
        size += max(10, size // 10)
    move_length = max(13, round(.043 * size))
    inset = margin + 2 * radius + 12 + move_length
    frame = _pull_frame(pull)
    # An anchor is hidden when the part lies in front of it by more than 1 % of the part's size.
    slack_mm = .01 * np.ptp(tri.reshape(-1, 3), axis=0).max() if len(tri) else 0.
    dot = max(4, round(.009 * size))
    paths, hidden = [], {}
    out_dir = Path(out_dir)
    if names:
        out_dir.mkdir(parents=True, exist_ok=True)
    for name in names:
        title, direction = _VIEWS[name]
        camera = _camera(frame, np.asarray(direction))
        screen, marks, scale = _projection(tri, points, camera, width, height,
                                           header + move_length, inset, margin + move_length)
        camera_normal = normal @ camera.T
        image, depth, resolution, bottom = _part_image(screen, camera_normal, topology, width, height)
        behind = _hidden(marks, depth, resolution, bottom, slack_mm * scale)
        hidden[name] = [int(i) for i in np.flatnonzero(behind) + 1]
        centers, leaders = _balloons(marks[:, :2], width, height, header, radius, margin)
        display_axes = camera * np.array([1, -1, 1])[:, None]

        for a, elbow, point in leaders:
            _line(image, a, elbow, 86)
            _line(image, elbow, point, 86)
        # A filled dot is caught steel in sight; a ring is caught steel with the part in front of it.
        for point, back in zip(marks[:, :2], behind):
            _disk(image, point, dot, [215, 35, 35], blend=True, hole=dot - max(2, size // 300) if back else 0)
        for point, action in zip(marks[:, :2], actions):
            if np.any(action):
                _arrow(image, point, display_axes @ action, move_length)
        for i, (x, y) in enumerate(centers.astype(int), 1):
            _disk(image, (x, y), radius, 35)
            _disk(image, (x, y), radius - label_font, 255)
            label = str(i)
            left = x - (6 * len(label) - 1) * label_font // 2
            _text(image, left, y - 7 * label_font // 2, label, label_font, 25)

        if size < 210:
            title = title.removesuffix(" ISOMETRIC")
        _text(image, margin, margin, title, title_font, 35)
        if lumps:
            _text(image, margin, margin + 7 * title_font + 6, "DRAFT CAUGHT STEEL", 1, 82)
            if behind.any() and margin + 7 * title_font + 24 < header:
                _text(image, margin, margin + 7 * title_font + 17, "RINGS ARE HIDDEN", 1, 82)
        pull_origin = np.array([width - margin - 11, margin + 22])
        _text(image, int(pull_origin[0] - 31), margin + 2, "PULL", 1, 55)
        _arrow(image, pull_origin, display_axes @ pull, 22)
        path = out_dir / f"{name}.png"
        _write_png(path, image)
        paths.append(str(path))
    return dict(paths=paths, legend=legend, hidden=hidden)
