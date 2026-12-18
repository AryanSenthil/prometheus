import json
import os
import sys
from pathlib import Path
from . import read, build, save


def main(job_file, output):
    job = json.loads(Path(job_file).read_text(encoding='utf-8-sig'))
    solids = read(job['step'])
    entries = []
    for p in job['parts']:
        result = build(solids[p['solid']]['tri'], p['pull'], p.get('decisions', []),
                       p.get('guess', False) or os.getenv('PROMETHEUS_GUESS') == '1',
                       ways=p.get('ways', True))
        entries.append(save(result, output, p['name']))
    (Path(output) / 'mold.json').write_text(json.dumps(dict(format='prometheus-mold-3',
                    engine='prometheus', parts=entries), indent=1), encoding='utf-8')


if __name__ == '__main__':
    main(*sys.argv[1:])
