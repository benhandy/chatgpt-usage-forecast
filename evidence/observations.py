"""Bounded post-change measurements. No prompts, pair IDs or references in results."""
from collections import Counter
from math import ceil
import re

from opportunities.engine import CONTEXT, quality, validate
from .ingest import check, code, day

COUNTS = {'percent', 'eligible', 'switched', 'skipped', 'returns', 'protectedTouched'}
FLAGS = {'active', 'termsConfirmed', 'remainingCovered'}
FIELDS = COUNTS | FLAGS | {'row', 'action', 'started', 'baseline', 'candidate',
                          'lostTasks', 'extraFee', 'evaluation'}


def separate(data):
    """The sibling evidence is opt-in. Keep follow-1's exact schema and semantics."""
    if not isinstance(data, dict) or data.get('schema') != 'follow-2':
        return data, None, {}
    core = dict(data, schema='follow-1')
    key = core.pop('receipt', None)
    check(isinstance(key, str) and re.fullmatch('[a-f0-9]{64}', key))
    observed = core.pop('observations', None)
    check(isinstance(observed, list) and len(observed) <= 256)
    results = {}
    for item in observed:
        check(isinstance(item, dict) and item.keys() == FIELDS)
        row = code(item['row'])
        check(row not in results and item['action'] in ('route', 'clean', 'both'))
        check(all(type(item[k]) is int and 0 <= item[k] <= 10**9 for k in COUNTS))
        check(all(type(item[k]) is bool for k in FLAGS))
        check(item['percent'] <= 100 and item['returns'] <= item['switched'] <= item['eligible'])
        for k in ('lostTasks', 'extraFee'):
            check(item[k] is None or type(item[k]) is int and 0 <= item[k] <= 10**12)
        for k in ('baseline', 'candidate'):
            check(isinstance(item[k], str) and len(item[k]) <= 160)
        day(item['started'])
        check(item['evaluation'] is None or isinstance(item['evaluation'], dict))
        results[row] = item
    return core, key, results


def result(status='unknown', summary='No fresh quality evidence for this period.', **metrics):
    return dict(dict(status=status, summary=summary, count=None, lost=None,
                     before=None, latency=None), **metrics)


def overlaps(terms, observations):
    """Reject reuse across independent rows, even if only one row is selected."""
    owners, repeats = {}, set()
    def collect(e, key):
        if e and e['pairs']:
            for mark in [('set', e['dataset']), *(('id', p['id']) for p in e['pairs'])]:
                if mark in owners:
                    repeats.update((key, owners[mark]))
                owners[mark] = key

    for t in terms.values():
        collect(t.get('evaluation'), None)
    for key, item in observations.items():
        if key in terms and item['evaluation'] is not None:
            validate(dict(terms[key], evaluation=item['evaluation']))
            collect(item['evaluation'], key)
    return repeats - {None}


def assess(old, terms, obs, start, end, as_of, reused=False):
    """Strict pair guard on a separate, period-specific cohort. Safety precedes economics."""
    if obs['protectedTouched']:
        return result('critical', 'Protected calls were affected. Restore their original routing.')
    cleanup = obs['action'] in ('clean', 'both')
    if cleanup and obs['lostTasks']:
        return result('critical', 'Removal of duplicates suppressed distinct work.')
    if obs['action'] == 'clean':
        if obs['lostTasks'] is None or not terms['attested']:
            return result(summary='Check for distinct outcomes lost among the removed requests.')
        return result('pass', 'No distinct tasks reported lost in the duplicate audit.')
    e = obs['evaluation']
    prior = terms['evaluation']
    if not e or not prior:
        return result()
    joined = dict(terms, evaluation=e)
    validate(joined)
    if (not start <= e['tested'] < end or e['tested'] < obs['started'] or
            any(e[key] != prior[key] for key in ('candidate','baseline','region','rubric','workflow'))):
        return result(summary='Test the same models and rubric during the rollout period.')
    used = {pair['id'] for pair in prior['pairs']}
    def signatures(pairs):
        return Counter(tuple(p[k] for k in ('base','candidate','critical','baseMs','candidateMs','fallbackMs'))
                       for p in pairs)
    if (reused or e['dataset'] == prior['dataset'] or any(p['id'] in used for p in e['pairs'])
            or signatures(prior['pairs']) == signatures(e['pairs'])):
        return result(summary='Use new test cases that were not used to choose the model.')
    if 'validation' in e and any(e['validation'][key] != e[key] for key in CONTEXT):
        return result(summary='Match the validation to the exact post-change tests.')
    if not e['pairs']:
        return result()
    q = quality(old, joined, as_of)
    facts = {k:q[k] for k in ('count','base','passed','lost','gained','before','latency','criticalCount')}
    if q['bound'] is not None:
        facts['upperPct'] = ceil(q['bound'] * 10000) / 100
    if any(p['critical'] and p['base'] and not p['candidate'] for p in e['pairs']):
        return result('critical', 'A fresh paired check flagged a critical failure.', **facts)
    if q['criticalCount']:
        return result('fail', 'Investigate critical flags without a new paired failure.', **facts)
    if q['lost'] == 1:
        return result('fail', 'One previously passing case now fails.', **facts)
    if q['lost']:
        return result('fail', f"{q['lost']:,} previously successful cases now fail.", **facts)
    if q['latency'] > q['ceiling']:
        return result('fail', f"Response time at the 95th percentile was {q['latency']:,} ms, above {q['ceiling']} ms.", **facts)
    if not q['strictPass']:
        return result('unknown' if not q['qualified'] or q['bound'] is None else 'fail',
                      q['strictReasons'][0].rstrip('.') + '.', **facts)
    if cleanup and obs['lostTasks'] is None:
        return result(summary='Check the removed requests for lost tasks as well.', **facts)
    return result('pass', f"No new failures in {q['count']:,} fresh paired checks.", **facts)
