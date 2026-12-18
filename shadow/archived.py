"""Read one frozen, source-bound proposal for retrospective invoice comparison."""
from contextlib import closing
from pathlib import Path
import sqlite3

from opportunities.trial import recover
from . import portfolio, registry
from .policy import MAX_MONEY, check, replay, validate


def _exact(*values):
    check(all(type(x) is int and abs(x) <= MAX_MONEY for x in values))


def _totals(plan, settings, amount, rows):
    check(settings.keys() == {'budget', 'reserve', 'ceiling', 'exclude'})
    _exact(settings['budget'], settings['reserve'])
    check(min(settings['budget'], settings['reserve']) >= 0)
    excluded = settings['exclude']
    check(isinstance(excluded, list) and len(set(excluded)) == len(excluded)
          and set(excluded) <= rows.keys())
    items = plan['items']
    check(isinstance(items, list) and 0 < len(items) <= 256)
    keys = {item['id'] for item in items}
    check(len(keys) == len(items) and keys <= rows.keys() and not keys.intersection(excluded))
    check(plan.keys() == {'items', 'net', 'fee', 'gross', 'bill', 'headroom', 'breakpoint',
                          'stress', 'worstHeadroom', 'worstScenario', 'protected', 'routed',
                          'skipped', 'fallbacks'})
    stress = plan['stress']
    check(stress.keys() == {'Slower adoption', 'Two extra days', 'More fallbacks', 'Double setup'})
    _exact(*stress.values())
    for k in ('protected', 'routed', 'skipped', 'fallbacks', 'net', 'fee'):
        check(plan[k] == sum(item[k] for item in items))
    _exact(*(v for k, v in plan.items() if k not in ('items', 'stress', 'worstScenario')))
    target = settings['budget'] - settings['reserve']
    check(plan['gross'] == plan['fee'] + plan['net'] and plan['bill'] == amount - plan['net'])
    check(plan['headroom'] == target - plan['bill'])
    check(plan['breakpoint'] == max(0, plan['headroom'] + 1))
    check(stress[plan['worstScenario']] == min(stress.values()))
    check(plan['worstHeadroom'] == target - amount + min(stress.values()))
    if settings['ceiling'] is not None:
        _exact(settings['ceiling'])
        check(plan['fee'] <= settings['ceiling'])


def _member(db, receipt, row, choice, item, member):
    """Cross-check against the original rule event, never today's rule state."""
    rule = member['receipt']
    spec = validate(item['spec'])
    check(member['id'] == item['id'] == row['id'] and item['workflow'] == row['workflow'])
    check(rule['schema'] == registry.FORMAT and rule['spec'] == spec)
    check(rule['version'] == item['version'] + 1 and rule['at'] == receipt['at'])
    check(rule['ruleUntil'] == receipt['ruleUntil'] and rule['replay'] == replay(spec))
    check(rule['portfolio'] == dict(scope=receipt['spec']['scope'], version=receipt['version']))
    check(spec['scope'] == row['scope'] and spec['before'] == row['amount'])
    check(spec['model'] == row['model'] and spec['owner'] == row['owner'])
    check(spec['calls'] == row['requests'] and spec['protected'] == row['protected'])
    check(choice.keys() == {'id', 'action', 'protected', 'before', 'after', 'fee', 'net',
                            'skipped', 'routed', 'fallbacks', 'freed', 'breakEvenFee'})
    _exact(*(v for k, v in choice.items() if k not in ('id', 'action')))
    check(all(spec[k] == choice[k] for k in ('action', 'before', 'after', 'fee')))
    check(choice['breakEvenFee'] == choice['before'] - choice['after'])
    check(all(rule['replay'][k] == choice[k]
              for k in ('net', 'skipped', 'routed', 'fallbacks', 'protected')))
    saved = db.execute("""SELECT receipt FROM shadow_events WHERE scope=? AND version=?
                          AND operation='approve' AND status='active'""",
                       (row['scope'], rule['version'])).fetchone()
    check(saved and registry.decode(saved[0], row['scope'], 'active') == rule)


def _read(db, view):
    db.execute('BEGIN')
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='shadow_events'").fetchone():
        return None
    scope = 'portfolio:' + registry.digest(
        [portfolio.SCHEMA, view['workspace'], view['source'], view['currency']])
    events = db.execute("""SELECT version, at, receipt FROM shadow_events
                           WHERE scope=? AND operation='approve' AND status='active'
                           ORDER BY version DESC""", (scope,))
    for version, at, raw in events:
        receipt = registry.decode(raw, scope, 'active')
        spec = receipt['spec']
        if spec['simulated'] != view['simulated']:
            continue
        policy = view.get('policy', 'legacy-v1')
        selection = view.get('selection')
        if spec['snapshot'] != view['fingerprint']:
            # Only a read-only lookup may cross from today's strict policy
            # to the exact historical source or its one-action trial.
            if selection or policy != 'strict-v1':
                continue
            if 'legacyFingerprint' in view and spec['snapshot'] == view['legacyFingerprint']:
                policy = 'legacy-v1'
            else:
                selection = recover(view, spec)
                if not selection:
                    continue
        check(receipt['schema'] == portfolio.SCHEMA and receipt['mode'] == 'shadow')
        check(receipt['version'] == version and receipt['at'] == at)
        check(spec['pricing'] == 'portfolio-1' and spec['currency'] == 'USD')
        check(spec['strategy'] in portfolio.STRATEGIES)
        check(all(spec[k] == view[k] for k in ('workspace', 'source', 'revision', 'currency',
                                               'start', 'end', 'amount')))
        original = {k:v for k, v in spec.items() if k not in ('selection', 'current')}
        original['items'] = [{k:v for k, v in m.items() if k != 'version'} for m in spec['items']]
        check(registry.digest(original) == spec['selection'])
        rows = {r['id']:r for r in view['rows']}
        _totals(spec['plan'], spec['constraints'], view['amount'], rows)
        for choice, item, member in zip(spec['plan']['items'], spec['items'],
                                        receipt['rules'], strict=True):
            _member(db, receipt, rows[choice['id']], choice, item, member)
        # A superseded local simulation remains readable but cannot ground a new proposal.
        def unchanged(key, expected):
            return db.execute('SELECT version,status FROM shadow_events WHERE scope=? '
                              'ORDER BY version DESC LIMIT 1', (key,)).fetchone() == (expected, 'active')
        current = unchanged(scope, version) and all(
            unchanged(rows[m['id']]['scope'], m['receipt']['version']) for m in receipt['rules'])
        return dict(version=version, at=at, digest=receipt['digest'], policy=policy,
                    unchanged=current, until=receipt['ruleUntil'],
                    **({'selection': selection} if selection else {}),
                    **{k:spec[k] for k in ('strategy', 'plan', 'constraints', 'pricing', 'current')})
    return None


def load(path, view):
    """Only the most recent matching approval. No token, reactivation or caller-specified key."""
    path = Path(path)
    if not path.is_file():
        return None
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        try:
            return _read(db, view)
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError):
            raise ValueError('Incompatible or damaged archived approval.') from None
