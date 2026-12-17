"""Forecast unchanged close from observations. Never use a projected bill as a realized bill."""
from fractions import Fraction as F
from datetime import date
from statistics import median
from forecast import percentile
from .evidence import rate_at

METHODS = ('Cycle', 'Recent', 'P25', 'P75', 'Weekday', 'Robust')


def base_units(r):
    return (r['batchRate']*r['batch'] + 8*(r['overlap']+r['duplicate'])
            + 5*(r['protected']+r['retries']))


def metered(r):
    return (base_units(r)*r['rate']+50)//100


def forecasts(v):
    if v['missing'] or v['cutoff'] < 7:
        return {}
    days, end = v['days'], v['cutoff']
    units = [base_units(r) for r in days]
    used = sum(map(metered, days))
    recent = units[-7:]
    past = {r['day']:base_units(r) for r in v['history']+days}
    last = list(range(end+1,v['length']+1))
    factors = [rate_at(v,i)*v['controls']['demand'] for i in last]
    forecasts = {'Cycle': F(sum(units),end), 'Recent': F(sum(recent),7),
                 'P25': percentile(recent,F(1,4)), 'P75': percentile(recent,F(3,4)),
                 'Robust': median(recent)}
    totals = {name:round(x*sum(factors)/10000) if isinstance(x,F)
              else round(F(x*sum(factors),10000)) for name,x in forecasts.items()}
    # Eight most recent same weekdays. Never fill missing periods with a zero.
    lookup = [end-(end-i)%7 for i in last]
    if all(d-49 in past for d in lookup):
        totals['Weekday'] = round(F(sum(sum(past[d-7*j] for j in range(8))*f
                                         for d,f in zip(lookup,factors)),80000))
    return {k:v['contract'].bill(used+x,v['carry']) for k,x in totals.items()}
