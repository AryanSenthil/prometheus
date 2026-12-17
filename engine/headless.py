"""Talks to the installed SolidCraft command-line program (`solidcraft-cli mcp --headless`), used only as a boolean cutter."""
import json
import subprocess


class Headless:

    def __init__(self, cli):
        self.n = 0
        self.p = subprocess.Popen([cli, "mcp", "--headless", "--allow-any-path"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        self.ask("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "prometheus", "version": "1"}})
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        self.p.stdin.flush()

    def ask(self, method, params):
        self.n += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params}) + "\n")
        self.p.stdin.flush()
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("the command-line build ended")
            m = json.loads(line)
            if m.get("id") == self.n:
                return m

    def run(self, command, params=None):
        m = self.ask("tools/call", {"name": "execute", "arguments": {"command": command, "params": params or {}}})
        if "error" in m:
            return False, str(m["error"])
        r = m["result"]
        text = "\n".join(c.get("text", "") for c in r.get("content", []))
        if r.get("isError"):
            return False, text
        return True, r["structuredContent"] if "structuredContent" in r else json.loads(text)

    def must(self, command, params=None):
        ok, r = self.run(command, params)
        if not ok:
            raise RuntimeError(f"{command}: {r}")
        return r
