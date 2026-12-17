"""Ex post execution. Integer calls on each realized day, independent of the pace model."""
from .policy import MENU, CAPS, setup
from .forecasting import metered


def execute(row, actions, cfg):
    percent = cfg['rollout']*row['adoption']
    spare = row['overlap'] + row['duplicate']
    skipped = min(CAPS['skip'], spare*percent//10000) if 'skip' in actions else 0
    overlap = row['overlap']-skipped*row['overlap']//max(1,spare)
    safe = row['quality'] >= cfg['floor'] and row['latency'] <= 450
    moved = (min(CAPS['Swift'], (row['batch']+overlap)*percent//10000)
             if safe and 'Swift' in actions else 0)
    shared = moved*overlap//max(1, row['batch']+overlap)
    # Independent tally of the survivors. Required retries and replies always stay.
    units = ((row['batch']-moved+shared)*row['batchRate'] + (spare-skipped-shared)*8
             + moved*3 + (row['protected']+row['retries'])*5)
    return (units*row['rate']+50)//100, skipped, moved, 'Swift' in actions and not safe


def settle(world, carry, cfg, key='hold', cutoff=0, delay=0, detail=False):
    terms = world['terms']
    rows = world['truth']
    actions = MENU[key]
    scheduled = cutoff+1+delay+cfg['approval']
    if actions and scheduled<=len(rows):
        scheduled += rows[scheduled-1]['slip']
    start = scheduled if actions and scheduled<=len(rows) else None
    units = cost = fee = skipped = moved = outcomes = 0
    crossing = None
    path = []
    blocked = 0
    quality = 100
    budget = terms.budget*cfg['budget']//100
    for r in rows:
        day = r['day']
        if start and day>=start:
            fee = setup(actions,cfg)
            count, clean, routed, pause = execute(r,actions,cfg)
            skipped += clean
            moved += routed
            blocked += pause
            if routed:
                quality = min(quality,r['quality'])
        else:
            count = metered(r)
        units += count
        outcomes += r['outcomes']
        cost = terms.bill(units,carry)+fee
        if cost>budget and crossing is None:
            crossing=day
        if detail:
            path.append(cost)
    return dict(cost=cost, billed=cost-fee, fee=fee, units=units, start=start, crossing=crossing,
                exposure=max(0,cost-budget), outcomes=outcomes, lost=0, skipped=skipped, routed=moved,
                quality=quality if moved else None, blockedDays=blocked, path=path,
                carry=terms.advance(carry,units,world['month']))
