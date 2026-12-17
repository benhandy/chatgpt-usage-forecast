"""Bind an owner's investigation to the server's selected portfolio action."""
from lab.protocol import digest
from . import review
from .ingest import check


def investigate(path, view, row, plan, operation='show', version=None):
    """Accept an already recomputed plan. Never substitute the row's top pick."""
    action = 'hold' if plan is not None else None
    chosen = None
    if plan is not None:
        items = [p for p in plan['items'] if p['id'] == row['id']]
        check(len(items) <= 1)
        if items:
            item = items[0]
            action = item['action']
            chosen = next((p for p in row['plans'] if p['action'] == action), None)
            check(chosen and chosen['net'] > 0 and all(item[k] == v for k, v in chosen.items()),
                  'Review requires a current priced action.')

    # Keep the original single-workflow investigation independent. Match a
    # subsequent window only to the same action and workflow. Bind the edit
    # token to all plan choices, including changes to other workflows.
    scope = digest(['owner-choice-1', view['simulated'], row['scope'], action])
    evidence = digest([view['fingerprint'], plan])
    quality = row.get('quality') if chosen and chosen['routed'] else None
    record = dict(row, scope=scope, pick=chosen, quality=quality)
    outcome = review.investigate(path, dict(view, fingerprint=evidence), record, operation, version)
    return dict(outcome, action=action)
