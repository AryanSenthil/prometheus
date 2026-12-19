"""Door 1: MCP over standard input and output, for Claude Code. Forwards every call to the app, and starts the app
if it is not running. See mcp.example.json for the entry to put in a .mcp.json.

    python -B prometheus/mcp.py [--port N]

With no --port it uses this copy's port, in .prometheus-port beside the prometheus folder (see ports.py).
"""
import base64
import json
import sys
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))      # this folder's tool.py, whichever Python runs this
from tool import ask, ensure_app, port_from                    # noqa: E402


def main(argv):
    port = port_from(argv)
    sys.stdin.reconfigure(encoding='utf-8')
    sys.stdout.reconfigure(encoding='utf-8', newline='\n')

    def reply(message_id, result=None, error=None):
        out = dict(jsonrpc='2.0', id=message_id)
        out.update(dict(error=error) if error else dict(result=result))
        sys.stdout.write(json.dumps(out) + '\n')
        sys.stdout.flush()

    listed = None
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            reply(None, error=dict(code=-32700, message='not JSON'))
            continue
        method, message_id, params = message.get('method'), message.get('id'), message.get('params') or {}
        if message_id is None:
            continue                                         # a notification: nothing to answer
        try:
            if method == 'initialize':
                ensure_app(port)
                listed = ask(port, '/tools')
                reply(message_id, dict(protocolVersion=params.get('protocolVersion', '2025-06-18'), capabilities=dict(tools={}),
                                       instructions=listed['instructions'], serverInfo=dict(name='prometheus', version='2')))
            elif method == 'ping':
                reply(message_id, {})
            elif method == 'tools/list':
                ensure_app(port)
                listed = ask(port, '/tools')
                reply(message_id, dict(tools=listed['tools']))
            elif method == 'tools/call':
                ensure_app(port)
                arguments = params.get('arguments')         # only a missing one is {}: [] or 5 is refused by the app with a do
                answer = ask(port, f"/tool/{params.get('name')}", {} if arguments is None else arguments)
                image = answer.pop('image', None)
                content = [dict(type='text', text=json.dumps(answer, ensure_ascii=False))]
                if image:
                    content.append(dict(type='image', data=image, mimeType='image/jpeg'))
                if params.get('name') == 'look':          # the part's pictures, so the agent sees them in the answer
                    for path in answer.get('pictures') or []:
                        if isinstance(path, str) and path.lower().endswith('.png'):
                            try:
                                content.append(dict(type='image', data=base64.b64encode(Path(path).read_bytes()).decode('ascii'),
                                                    mimeType='image/png'))
                            except OSError:
                                pass
                reply(message_id, dict(content=content, structuredContent=answer, isError='error' in answer))
            else:
                reply(message_id, error=dict(code=-32601, message=f'unknown method: {method}'))
        except (urllib.error.URLError, OSError, ValueError, SystemExit) as error:
            reply(message_id, error=dict(code=-32603, message=f'The Prometheus app did not answer: {error}'))


if __name__ == '__main__':
    main(sys.argv[1:])
