"""Offline drawing check. Run with python -B -m prometheus.tests.checks_quick_pictures."""

import argparse
import json
import struct
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

_import_started = perf_counter()
from prometheus.engine.quick import pictures  # noqa: E402

_import_seconds = perf_counter() - _import_started
import numpy as np  # noqa: E402


FIXTURE = Path(__file__).with_name("fixtures") / "pictures-housing.npz"


def _check_png(path):
    png = path.read_bytes()
    assert png.startswith(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"), path
    width, height, bits, color, method, filter_, interlace = struct.unpack(">IIBBBBB", png[16:29])
    assert (width, height, bits, color, method, filter_, interlace) == (900, 648, 8, 2, 0, 0, 0), path
    pos = 8
    kinds = []
    pixels = None
    while pos < len(png):
        size, kind = struct.unpack_from(">I4s", png, pos)
        data = png[pos + 8:pos + 8 + size]
        crc, = struct.unpack_from(">I", png, pos + 8 + size)
        assert zlib.crc32(kind + data) == crc, (path, kind)
        if kind == b"IDAT":
            rows = np.frombuffer(zlib.decompress(data), dtype=np.uint8).reshape(height, 1 + width * 3)
            assert np.all(rows[:, 0] == 1), path
            pixels = np.cumsum(rows[:, 1:].reshape(height, width, 3), axis=1, dtype=np.uint8)
        kinds.append(kind)
        pos += 12 + size
    assert kinds == [b"IHDR", b"IDAT", b"IEND"], path
    return pixels


def _geometry(centers, leaders, width, height, radius):
    assert np.all(centers >= radius)
    assert np.all(centers + radius < [width, height])
    n = len(centers)
    if not n:
        return dict(balloons=0, min_center_px=None, leaders_through_balloons=0, leader_crossings=0)
    distances = np.linalg.norm(centers[:, None] - centers, axis=2)
    np.fill_diagonal(distances, np.inf)
    assert distances.min() > 2 * radius

    # Find the closest point on each segment to every other balloon center.
    starts = leaders[:, :-1]
    vectors = np.diff(leaders, axis=1)
    offsets = centers - starts[:, :, None]
    dot = np.einsum("nscd,nsd->nsc", offsets, vectors)
    length2 = (vectors**2).sum(axis=-1)
    param = np.clip(dot / np.maximum(length2[:, :, None], 1), 0, 1)
    clearance = np.linalg.norm(offsets - param[..., None] * vectors[:, :, None], axis=-1)
    other = ~np.eye(n, dtype=bool)[:, None, :]
    hits = np.count_nonzero((clearance <= radius + 1) & other)
    assert hits == 0

    # Count proper intersections between different leaders, excluding shared endpoints.
    starts, vectors = starts.reshape(-1, 2), vectors.reshape(-1, 2)
    delta = starts - starts[:, None]

    def cross(a, b):
        return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]

    origin_side = cross(vectors[:, None], delta)
    end_side = cross(vectors[:, None], delta + vectors)
    straddle = origin_side * end_side < -1e-9
    pairs = np.arange(len(starts)) // 2
    crossings = np.count_nonzero(straddle & straddle.T & (pairs[:, None] < pairs))
    assert crossings == 0
    return dict(balloons=n, min_center_px=round(float(distances.min()), 2) if n > 1 else None,
                leaders_through_balloons=int(hits), leader_crossings=int(crossings))


def check(triangles, pull, lumps, out_dir):
    layouts = []
    place = pictures._balloons

    def record(points, width, height, top, radius, margin):
        centers, leaders = place(points, width, height, top, radius, margin)
        layouts.append((centers, leaders, width, height, radius))
        return centers, leaders

    before = set(out_dir.glob("*"))
    with patch.object(pictures, "_balloons", record):
        start = perf_counter()
        result = pictures.draw(triangles, pull, lumps, out_dir)
        elapsed = perf_counter() - start

    paths = [Path(path) for path in result["paths"]]
    assert len(paths) == len(layouts) == 4
    assert set(out_dir.iterdir()) == before | set(paths)
    assert [path.stem for path in paths] == ["pull-iso", "opposite-iso", "parting", "across-pull"]
    for i, (row, lump) in enumerate(zip(result["legend"], lumps, strict=True), 1):
        assert (row["n"], row["name"], row["mm3"], row["feature"]) == (
            i, lump["name"], lump["mm3"], lump["feature"])
        assert row["action"].split()[0] == lump["action"]["kind"]
    # Ringed (hidden) balloons are named per view with numbers from the legend.
    assert list(result["hidden"]) == [path.stem for path in paths]
    assert all(set(rings) <= set(range(1, len(lumps) + 1)) for rings in result["hidden"].values())
    geometry = {}
    for path, layout in zip(paths, layouts):
        assert len(layout[0]) == len(lumps)
        geometry[path.stem] = _geometry(*layout)
        pixels = _check_png(path)
        x, y = layout[0].astype(int).T
        assert np.all(pixels[y, x + layout[-1]] == 35), f"Missing balloon outline in {path}"
        red = pixels[:, :, 0] > pixels[:, :, 1]
        assert np.any(red) == bool(lumps), f"Wrong caught marker colour in {path}"
    assert elapsed < 3., f"Four views in {elapsed:.3f} s (limit 3 s)"
    return dict(triangles=len(triangles), import_s=round(_import_seconds, 4),
                draw_s=round(elapsed, 4), geometry=geometry, hidden=result["hidden"])


def _step_input(path, mesh):
    """The staged prototype supplies real draft lumps when reproducing the report."""
    import sys

    sys.path.insert(0, str(Path("incoming/draw").resolve()))
    from quickmold import _read, quick

    path = path.resolve()
    draft = quick(path)
    stat = path.stat()
    part = _read(str(path), 0, stat.st_mtime_ns, stat.st_size)
    if mesh == "quick":
        triangles = part.tri + part.center
    else:
        from prometheus.engine import cad

        triangles = cad.triangles(cad.solids_in(path)[0], .02)
    return triangles, draft["pull"], draft["lumps"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--step", type=Path, help="Generate input using the staged quick-mold prototype")
    parser.add_argument("--mesh", choices=("exact", "quick"), default="exact")
    parser.add_argument("--out", type=Path, help="Keep the four PNGs in this folder")
    parser.add_argument("--save-fixture", type=Path, help="Save the input mesh and draft legend for offline checks")
    args = parser.parse_args()
    if args.step:
        triangles, pull, lumps = _step_input(args.step, args.mesh)
    else:
        with np.load(FIXTURE, allow_pickle=False) as data:
            triangles, pull, lumps = data["triangles"], data["pull"], json.loads(str(data["lumps"]))
        assert len(triangles) == 18_924 and len(lumps) == 11
    if args.save_fixture:
        args.save_fixture.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(args.save_fixture, triangles=triangles, pull=pull, lumps=json.dumps(lumps))
    with TemporaryDirectory(prefix="prometheus-pictures-") as scratch:
        result = check(triangles, pull, lumps, args.out if args.out else Path(scratch))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
