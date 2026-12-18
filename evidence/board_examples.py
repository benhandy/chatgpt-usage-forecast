"""Make disposable, fictional files for a local next-invoice review."""
from argparse import ArgumentParser
import csv
import json
from pathlib import Path

from .follow import pair
from .ingest import display, money
from .outcome_examples import approve, invoice


def _table(path, rows):
    with path.open('x', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]),
                                delimiter='\t' if path.suffix == '.tsv' else ',')
        writer.writeheader()
        writer.writerows(rows)


def _scope(row, start, end):
    return {'Row ID': row['id'], 'Provider': row['provider'], 'Product': row['product'],
            'Account': row['account'], 'Project': row.get('project'),
            'Workflow': row.get('workflow'), 'Model': row.get('model'),
            'Period start': start, 'Period end exclusive': end}


def _signed(text):
    return -money(text[1:]) if text.startswith('-') else money(text)


def write_case(directory, document):
    """Split a fictional history into regular exports. No receipt travels in them."""
    directory.mkdir(mode=0o700)
    evidence = document['evidence']
    scopes = {r['id']: _scope(r, evidence['start'], evidence['end']) for r in evidence['rows']}
    usage = []
    for row in evidence['rows']:
        usage.append({
            **scopes[row['id']], 'Workspace': evidence['workspace'], 'Source': evidence['source'],
            'Revision': evidence['revision'], 'Recorded': evidence['recorded'],
            'Currency': evidence['currency'], 'Service total': evidence['statement'],
            'Service cost': row['amount'], 'Team': row.get('team'), 'Owner': row.get('owner'),
            **{k.capitalize(): row.get(k) for k in (
                'unit', 'units', 'cached', 'uncached', 'requests', 'outcomes', 'eligible',
                'protected', 'duplicates', 'overlap', 'retries', 'failures')},
            'Latency ms': row.get('latency_ms')
        })
    _table(directory/'usage.tsv', usage)
    lines = [{**scopes[line['row']], 'Line ID': line['id'], 'Type': line['kind'],
              'Amount': line['amount'], 'Currency': evidence['currency']}
             for line in document['lines']]
    total = sum(_signed(line['Amount']) for line in lines)
    _table(directory/'invoice.csv', [*lines, {'Type': 'Total', 'Amount': display(total),
                                             'Currency': evidence['currency']}])
    if not document['observations']:
        return
    obs, = document['observations']
    change, = document['implemented']
    scope = {**scopes[obs['row']], 'Deployment ID': change['reference'],
             'New model': obs['candidate']}
    _table(directory/'deployment.csv', [{
        **scope, 'Effective at': obs['started']+'T00:00:00Z', 'Status': 'Deployed',
        'Target percent': 68, 'Active': obs['active']
    }])
    _table(directory/'routing.csv', [{
        **scope, 'Eligible': obs['eligible'], 'Switched': obs['switched'],
        'Returns': obs['returns'], 'Skipped': obs['skipped'],
        'Protected touched': obs['protectedTouched'], 'Terms confirmed': obs['termsConfirmed'],
        'Remaining covered': obs['remainingCovered'], 'Extra fee micros': obs['extraFee']
    }])
    test = obs['evaluation']
    with (directory/'quality.jsonl').open('x', encoding='utf-8') as stream:
        for case in test['pairs']:
            record = {
                **scope, 'Dataset': test['dataset'], 'Region': test['region'],
                'Rubric': test['rubric'], 'Tested': test['tested'],
                **{k.capitalize(): test['validation'][k]
                   for k in ('prespecified', 'fresh', 'independent', 'representative')},
                'Case ID': case['id'], 'Baseline pass': case['base'],
                'Candidate pass': case['candidate'], 'Critical': case['critical'],
                'Baseline ms': case['baseMs'], 'Candidate ms': case['candidateMs'],
                'Fallback ms': case['fallbackMs']
            }
            stream.write(json.dumps(record)+'\n')


def generate(directory):
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    original, _ = pair(strict=True)
    _, saved = approve(directory/'private/forecast/imports.sqlite3', original)
    (directory/'original.json').write_text(json.dumps(original, indent=2)+'\n', encoding='utf-8')
    for case in ('match', 'partial', 'demand', 'critical', 'critical-dispute', 'latency', 'ended'):
        write_case(directory/case, invoice(case, saved['digest']))


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, help='A new directory only')
    generate(parser.parse_args().directory)
