"""Build an ordinary three-sheet statement for the Workspace walkthrough."""
from decimal import Decimal
from pathlib import Path

from benchmark.workbook import workbook


def example():
    fields = ['Invoice ID','Account ID','Project','Line ID','Service date','Type','Currency','Amount']
    a = ['0041','07']
    return workbook({
        'Support': [fields, a + ['Support','01','2026-05-04','Service','USD',Decimal('124.60')]],
        'Operations': [
            fields[::-1],
            (a + ['Ops','02','2026-05-09','Service','USD',Decimal('81.98')])[::-1],
            (a + ['Ops','03','2026-05-09','Credit','USD',Decimal('-6.58')])[::-1],
        ],
        'Statement': [
            ['Invoice ID','Account ID','Type','Currency','Amount'],
            a + ['Invoice total','USD',200],
            a + ['Previous balance','USD',34],
            a + ['Payment applied to previous balance','USD',-19],
            a + ['Amount due','USD',215],
        ],
    })


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    (root/'examples/imports/departments.xlsx').write_bytes(example())
