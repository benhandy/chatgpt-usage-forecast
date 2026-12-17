"""Cumulative settlement in USD cents, with native unit counters kept separate."""
from dataclasses import dataclass
from calendar import monthrange


@dataclass(frozen=True)
class Terms:
    company: str
    kind: str
    budget: int
    rate: int = 1
    fixed: int = 0
    pool: int = 0
    minimum: int = 0
    tier: int = 0
    tail: int = 0
    seats: int = 0
    credit: int = 0

    def bill(self, units, carried=0):
        """Fixed amount is due once. Recognize only this month's incremental excess."""
        if self.tier:
            variable = min(units, self.tier)*self.rate + max(0, units-self.tier)*self.tail
        else:
            variable = max(0, units-max(0, self.pool-carried))*self.rate
        return self.fixed + self.seats*3000 + max(self.minimum, variable) - self.credit

    @property
    def quarterly(self):
        return self.kind == 'Quarterly pool'

    def advance(self, prior, units, month):
        return prior+units if self.quarterly and month % 3 else 0


COMPANIES = ('Northstar Support', 'Fieldwork Studio', 'Orchard Commerce',
             'Relay Systems', 'Cedar Research', 'Harbor Services')
OWNERS = ('Ari', 'Bea', 'Cy', 'Dev', 'Eli', 'Fran')


def terms(company, month, year=2025):
    name = COMPANIES[company]
    days = monthrange(year, month)[1]
    seats = 40 + 5*((month-1)//3)
    opening = 540000 if month % 3 == 1 else 0
    return (
        Terms(name, 'Metered', 15000*days),
        Terms(name, 'Included credits', 410000, 6, fixed=320000, pool=340000),
        Terms(name, 'Marginal tiers', 3150000, 10, tier=220000, tail=6),
        Terms(name, 'Monthly minimum', 465000, minimum=405000, credit=2500 if month==6 else 0),
        Terms(name, 'Quarterly pool', opening+65000, 5, fixed=opening, pool=970000),
        Terms(name, 'Seats + add-ons', 13400*days+seats*3000, seats=seats),
    )[company]
