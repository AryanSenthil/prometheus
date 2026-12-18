"""Talk to the tool server the way an agent's client does, and print what comes back.

    python -B talk.py [server options] < calls.txt

Each line of input is a tool name, then its arguments as JSON:   set_pull {"direction": [0, 0, 1]}
Lines starting with # are printed as they are. Used to make the transcript and to time the tools.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Client:
    def __init__(self, options=()):
        self.server = subprocess.Popen([sys.executable, '-B', str(HERE / 'server.py'), *options], stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, text=True, encoding='utf-8')
        self.n = 0
        self.ask('initialize', dict(protocolVersion='2025-06-18', capabilities={}, clientInfo=dict(name='talk', version='0')))
        self.server.stdin.write(json.dumps(dict(jsonrpc='2.0', method='notifications/initialized')) + '\n')

    def ask(self, method, params=None):
        self.n += 1
        self.server.stdin.write(json.dumps(dict(jsonrpc='2.0', id=self.n, method=method, params=params or {})) + '\n')
        self.server.stdin.flush()
        answer = json.loads(self.server.stdout.readline())
        assert answer['id'] == self.n, answer
        return answer

    def call(self, name, **arguments):
        """Call a tool. Returns (the answer as the agent sees it, seconds, whether it was an error)."""
        started = time.perf_counter()
        answer = self.ask('tools/call', dict(name=name, arguments=arguments))
        seconds = time.perf_counter() - started
        if 'error' in answer:
            return answer['error'], seconds, True
        return json.loads(answer['result']['content'][0]['text']), seconds, answer['result']['isError']

    def close(self):
        self.server.stdin.close()
        self.server.wait(10)


if __name__ == '__main__':
    client = Client(sys.argv[1:])
    for line in sys.stdin:
        line = line.strip()
        if not line or line.startswith('#'):
            print(line)
            continue
        name, _, rest = line.partition(' ')
        answer, seconds, failed = client.call(name, **(json.loads(rest) if rest.strip() else {}))
        print(f'-> {name} {rest}'.rstrip())
        print(f"<- ({seconds:.2f} s{', error' if failed else ''}) {json.dumps(answer)}")
    client.close()
