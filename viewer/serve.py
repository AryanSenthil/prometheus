"""Loopback-only, dependency-free viewer control and confined result-file service."""
import argparse
import copy
import json
import math
import mimetypes
import os
from pathlib import Path
import queue
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

APP = Path(__file__).resolve().parent
VIEWS = {"home", "front", "top", "right", "fit"}


def number(value, low=-1e9, high=1e9):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Expected a finite number")
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError("Number outside the permitted range")
    return value


def vector(value):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError("Expected a three-number vector")
    return [number(v) for v in value]


class Viewer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, root):
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_relative_to(APP.parent):
            raise ValueError('--root must stay inside this app folder')
        if address[0] != '127.0.0.1':
            raise ValueError('Only 127.0.0.1 may be bound')
        if not self.root.is_dir():
            raise ValueError("--root must be a directory")
        self.lock = threading.RLock()
        self.listeners = set()
        self.shots = {}
        self.state = {"dir": None, "model": None, "revision": 0, "open_revision": 0, "view_revision": 0, "t": 0,
                      "playing": False, "opacity": 0.23, "visible": {}, "highlight": None,
                      "view": {"name": "home"},
                      "section": {"on": False, "normal": [0, -1, 0], "offset": 0}}
        self.epoch = time.monotonic()
        super().__init__(address, Handler)

    def confined(self, name):
        if not isinstance(name, str) or not name or "\x00" in name:
            raise ValueError("Expected a path under --root")
        if name.startswith(("\\\\", "//")):
            raise ValueError("Network and device paths are not allowed")
        # Check the lexical path first, before touching an outside/UNC filesystem.
        candidate = Path(os.path.abspath(self.root / name))
        if not candidate.is_relative_to(self.root):
            raise ValueError("Path must stay under --root")
        cursor = self.root
        for part in candidate.relative_to(self.root).parts:
            cursor /= part
            if cursor.is_symlink() or (hasattr(cursor, "is_junction") and cursor.is_junction()):
                raise ValueError("Result assets must not use links or junctions")
        path = candidate.resolve(strict=True)
        if not path.is_relative_to(self.root):
            raise ValueError("Path must stay under --root")
        return path

    def snapshot(self):
        with self.lock:
            state = copy.deepcopy(self.state)
            if state["playing"]:
                state["t"] = (state["t"] + (time.monotonic() - self.epoch) / 8) % 1
            return state

    def models(self):
        folders=[]
        for path in self.root.glob('*/mold.json'):
            if path.resolve().is_relative_to(self.root):folders.append(path.parent.name)
        if (self.root/'mold.json').is_file():folders.insert(0,'.')
        return sorted(folders)

    def emit(self, event, payload):
        packet = f"event: {event}\ndata: {json.dumps(payload, allow_nan=False)}\n\n".encode()
        for listener in tuple(self.listeners):
            try:
                listener.put_nowait(packet)
            except queue.Full:
                # A stale client reconnects and receives the current full state.
                self.listeners.discard(listener)

    def open_model(self, name):
        folder = self.confined(name)
        if not folder.is_dir():
            raise ValueError("Open expects a result directory")
        manifest = self.confined(str(folder / "mold.json"))
        if manifest.stat().st_size > 4 * 1024 * 1024:
            raise ValueError("Manifest exceeds 4 MB")
        model = json.loads(manifest.read_text(encoding="utf-8"))
        part = model["part"]
        bounds = part["bbox"]
        if len(bounds) != 2:
            raise ValueError("Invalid part bounds")
        vector(bounds[0]); vector(bounds[1])
        if any(bounds[0][i] >= bounds[1][i] for i in range(3)):
            raise ValueError("Part bounds must have positive extent")
        vector(model["pull"])
        names = set()
        for piece in model["pieces"]:
            name_ = piece["name"]
            if not isinstance(name_, str) or not name_ or name_ in names:
                raise ValueError("Piece names must be unique nonempty strings")
            names.add(name_)
            if piece["role"] not in {"core", "cavity", "slider", "lifter"}:
                raise ValueError("Unknown piece role")
            for move in piece["moves"]:
                direction = vector(move["dir"])
                if abs(sum(v*v for v in direction) - 1) > 0.01:
                    raise ValueError("Move direction must be a unit vector")
                number(move["mm"], 0)
                number(move["start"], 0, 1); number(move["end"], 0, 1)
                if move["start"] >= move["end"]:
                    raise ValueError("Move end must follow start")
        for item in [part, *model["pieces"], *model["undercuts"]]:
            relative = Path(item["file"])
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("Mesh file must be relative to its result directory")
            mesh = self.confined(str(folder / relative))
            if not mesh.is_relative_to(folder) or not mesh.is_file():
                raise ValueError("Mesh must stay in the result directory")
        self.confined(str(folder / "edges.json"))
        return folder.relative_to(self.root).as_posix() or ".", model

    def command(self, route, data):
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object")
        with self.lock:
            state = self.snapshot()
            if route == "/open":
                folder, model = self.open_model(data["dir"])
                state.update(dir=folder, model=model, visible={p["name"]: True for p in model["pieces"]},
                             t=0, playing=False, highlight=None, view={"name": "home"})
                state["open_revision"] += 1
                state["view_revision"] += 1
                state["section"] = {"on": False, "normal": [0, -1, 0],
                                    "offset": -(model["part"]["bbox"][0][1] + model["part"]["bbox"][1][1])/2}
            elif route == "/view":
                state["view_revision"] += 1
                if "name" in data:
                    if data["name"] not in VIEWS:
                        raise ValueError("Unknown view")
                    state["view"] = {"name": data["name"]}
                else:
                    eye, target = vector(data["eye"]), vector(data["target"])
                    if sum((a-b)**2 for a,b in zip(eye,target)) < 1e-12:
                        raise ValueError("Eye and target must differ")
                    state["view"] = {"eye": eye, "target": target}
                    if "scale" in data:
                        state["view"]["scale"] = number(data["scale"], 0.001, 1e8)
            elif route == "/time":
                state["t"] = number(data["t"], 0, 1)
                state["playing"] = False
            elif route == "/play":
                on = data.get("on", True)
                if not isinstance(on, bool):
                    raise ValueError("on must be boolean")
                state["playing"] = on
            elif route == "/opacity":
                state["opacity"] = number(data["value"], 0, 1)
            elif route == "/show":
                if data["piece"] not in state["visible"] or not isinstance(data["on"], bool):
                    raise ValueError("Unknown piece or invalid on value")
                state["visible"][data["piece"]] = data["on"]
            elif route == "/highlight":
                if data["piece"] not in state["visible"]:
                    raise ValueError("Unknown piece")
                state["highlight"] = data["piece"]
            elif route == "/section":
                section = dict(state["section"])
                if "on" in data:
                    if not isinstance(data["on"], bool):
                        raise ValueError("on must be boolean")
                    section["on"] = data["on"]
                if "normal" in data:
                    normal = vector(data["normal"])
                    length = math.sqrt(sum(v*v for v in normal))
                    if length < 1e-9:
                        raise ValueError("Section normal must not be zero")
                    section["normal"] = [v/length for v in normal]
                if "offset" in data:
                    section["offset"] = number(data["offset"])
                state["section"] = section
            else:
                raise ValueError("Unknown command")
            self.state = state
            self.epoch = time.monotonic()
            self.state["revision"] += 1
            result = self.snapshot()
            self.emit("state", result)
            return result


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def allowed(self):
        host = self.headers.get("Host", "").split(":")[0]
        origin = self.headers.get("Origin")
        expected = f"http://{self.headers.get('Host', '')}"
        if host not in {"127.0.0.1", "localhost"} or (origin and origin != expected):
            self.reply(403, {"error": "Only same-origin loopback requests are allowed"})
            return False
        return True

    def reply(self, status, value, mime="application/json"):
        body = json.dumps(value, allow_nan=False).encode() if mime == "application/json" else value
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.allowed():
            return
        parsed = urlsplit(self.path)
        route = parsed.path
        try:
            if route == "/state":
                self.reply(200, self.server.snapshot())
            elif route == "/models":
                self.reply(200, self.server.models())
            elif route == "/events":
                self.events()
            elif route == "/screenshot":
                self.screenshot()
            elif route == "/asset":
                args = parse_qs(parsed.query)
                path = self.server.confined(args["path"][0])
                if path.suffix.lower() not in {".stl", ".json"} or not path.is_file():
                    raise ValueError("Only STL and JSON result assets are served")
                mime = "application/json" if path.suffix.lower() == ".json" else "application/octet-stream"
                # Stream meshes instead of retaining another full copy on the server.
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(path.stat().st_size))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                with path.open("rb") as stream:
                    while chunk := stream.read(256 * 1024):
                        self.wfile.write(chunk)
            elif route in {"/", "/index.html", "/viewer.js", "/picking.js", "/style.css"}:
                path = APP / ("index.html" if route == "/" else route[1:])
                self.reply(200, path.read_bytes(), mimetypes.guess_type(path.name)[0] or "text/plain")
            else:
                self.reply(404, {"error": "Unknown endpoint"})
        except (ValueError, KeyError, TypeError, OSError) as exc:
            self.reply(400, {"error": str(exc)})

    def events(self):
        listener = queue.Queue(maxsize=64)
        with self.server.lock:
            self.server.listeners.add(listener)
            initial = self.server.snapshot()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            self.wfile.write(f"event: state\ndata: {json.dumps(initial)}\n\n".encode())
            self.wfile.flush()
            while listener in self.server.listeners:
                try:
                    packet = listener.get(timeout=5)
                except queue.Empty:
                    packet = b": heartbeat\n\n"
                self.wfile.write(packet)
                self.wfile.flush()
        except (OSError, ConnectionError):
            pass
        finally:
            with self.server.lock:
                self.server.listeners.discard(listener)
            self.close_connection = True

    def screenshot(self):
        token = secrets.token_hex(16)
        result = queue.Queue(maxsize=1)
        with self.server.lock:
            if not self.server.listeners:
                self.reply(503, {"error": "Open the viewer page to render a screenshot"})
                return
            if len(self.server.shots) >= 4:
                self.reply(429, {"error": "Too many pending screenshots"})
                return
            self.server.shots[token] = result
            self.server.emit("screenshot", {"id": token, "revision": self.server.state["revision"]})
        try:
            png = result.get(timeout=12)
            self.reply(200, png, "image/png")
        except queue.Empty:
            self.reply(504, {"error": "No rendered screenshot arrived within 12 seconds"})
        finally:
            with self.server.lock:
                self.server.shots.pop(token, None)

    def do_POST(self):
        if not self.allowed():
            return
        try:
            route = urlsplit(self.path).path
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= (32 * 1024 * 1024 if route.startswith("/capture/") else 65536):
                raise ValueError("Invalid body size")
            body = self.rfile.read(length)
            if route.startswith("/capture/"):
                token = route.split("/")[-1]
                if not body.startswith(b"\x89PNG\r\n\x1a\n"):
                    raise ValueError("Capture must be a PNG")
                with self.server.lock:
                    target = self.server.shots.get(token)
                    if target is None:
                        raise ValueError("Expired screenshot request")
                    if target.empty():
                        target.put_nowait(body)
                self.reply(200, {"ok": True})
            else:
                result = self.server.command(route, json.loads(body))
                self.reply(200, result)
        except (ValueError, KeyError, TypeError, OSError, IndexError) as exc:
            self.reply(400, {"error": str(exc)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8791)
    parser.add_argument("--root", default="samples")
    args = parser.parse_args()
    server = Viewer(("127.0.0.1", args.port), args.root)
    candidates = sorted(server.root.glob("*/mold.json"))
    if (server.root / "mold.json").is_file():
        server.command("/open", {"dir": "."})
    elif candidates:
        server.command("/open", {"dir": candidates[0].parent.name})
    print(f"Viewer at http://127.0.0.1:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
