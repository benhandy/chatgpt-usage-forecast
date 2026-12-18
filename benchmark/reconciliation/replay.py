"""Rebuild three independently frozen evaluators from shared, content-addressed sources."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def restore(study, dest):
    """Exact file names and bytes, including the original documentation."""
    dest.mkdir()
    library = {hashlib.sha256(p.read_bytes()).hexdigest(): p
               for p in HERE.glob('study*/*') if p.suffix in ('.py', '.md')}
    manifest = study / 'freeze.json'
    shutil.copyfile(manifest, dest / manifest.name)
    for name, digest in json.loads(manifest.read_bytes())['files'].items():
        if Path(name).name != name or Path(name).suffix not in ('.py', '.md'):
            raise ValueError('Invalid evaluator file name')
        shutil.copyfile(library[digest], dest / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, required=True, help='Extracted 1409fce source')
    parser.add_argument('--candidate', type=Path, required=True, help='Extracted candidate')
    parser.add_argument('--out', type=Path, required=True, help='New report directory')
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    for n in (1, 2, 3):
        study = f'study{n}'
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / study
            restore(HERE / study, dest)
            subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover'],
                           cwd=dest, check=True)
            subprocess.run([sys.executable, '-B', dest / 'runner.py', 'pair',
                            '--baseline', args.baseline.resolve(),
                            '--candidate', args.candidate.resolve(),
                            '--out', args.out / study], check=True)
        rows = json.loads((args.out / study / 'paired.json').read_bytes())['cases']
        if len(rows) != 600:
            raise ValueError('Incomplete population')
        for row in rows:
            result = row['candidate']
            if result['unsafe'] or result.get('repeat', {}).get('unsafe'):
                raise ValueError('Unsafe result in ' + study + ' ' + row['case']['id'])
            if row['baseline']['correct'] and not result['correct']:
                raise ValueError('Paired loss in ' + study + ' ' + row['case']['id'])


if __name__ == '__main__':
    main()
