"""Bounded post-change measurements. No prompts, pair IDs or references in results."""
from datetime import date
import re

from opportunities.engine import quality, validate
from .ingest import check, code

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
        check(isinstance(item['started'], str) and
              date.fromisoformat(item['started']).isoformat() == item['started'])
        check(item['evaluation'] is None or isinstance(item['evaluation'], dict))
        results[row] = item
    return core, key, results


def result(status='unknown', summary='No fresh quality evidence for this period.', **metrics):
    return dict(dict(status=status, summary=summary, count=None, lost=None,
                     before=None, latency=None), **metrics)


def assess(old, terms, obs, start, end, as_of):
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
    if e['dataset'] == prior['dataset'] or any(p['id'] in used for p in e['pairs']):
        return result(summary='Use new test cases that were not used to choose the model.')
    if not e['pairs']:
        return result()
    q = quality(old, joined, as_of)
    facts = {k:q[k] for k in ('count','base','passed','lost','gained','before','latency','criticalCount')}
    if q['criticalCount']:
        return result('critical', 'A fresh paired check flagged a critical failure.', **facts)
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
