"""Print selected Markdown sections. Python 3.9+, no dependencies."""
import argparse
import sys
import re
from pathlib import Path

docs = Path(__file__).resolve().parents[1] / 'docs'
sources = {'a': 'guild2-technical-architecture.md', 'g': 'guild2-feature-breakdown.md'}
topics = {
    'bootstrap': 'a1 a2', 'movement': 'a3 a6', 'network': 'a4',
    'time': 'a5 g0.3', 'economy': 'a3 g2.2 g2.3', 'professions': 'a7 g1.2',
    'titles': 'a8 g1.4', 'modding': 'a7 a8 g9.1',
}
def section(key):
    name = sources[key[0]]
    lines = (docs / name).read_text(encoding='utf-8-sig').splitlines()
    pattern = re.compile(r'^(#{2,3}) ' + re.escape(key[1:]) + r'\.?\s')
    hits = [(i, len(m[1])) for i, line in enumerate(lines) if (m := pattern.match(line))]
    if len(hits) != 1:
        raise SystemExit(f'{name} §{key[1:]}: expected one heading, found {len(hits)}')
    start, depth = hits[0]
    end = next((i for i in range(start+1, len(lines))
                if re.match(r'^#{1,' + str(depth) + r'} ', lines[i])), len(lines))
    return f'[{name} L{start+1}]\n' + '\n'.join(lines[start:end]).strip()

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='strict')
    sys.stderr.reconfigure(encoding='utf-8', errors='strict')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('topics', nargs='+', choices=sorted(topics))
    args = parser.parse_args()
    keys = dict.fromkeys(k for topic in args.topics for k in topics[topic].split())
    print('\n\n'.join(section(key) for key in keys))
