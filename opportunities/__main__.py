"""Print a complete template, verify a local snapshot or audit the demo on stdout."""
import argparse
import json
from pathlib import Path
from operations import utc
from .service import book, source

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--file',type=Path)
parser.add_argument('--template',action='store_true')
args=parser.parse_args()
if args.template and args.file:
    parser.error('Only generated examples can be exported as templates.')
try:
    data=source(args.file)
    view=book(data,utc().date().isoformat() if args.file else data['evidence']['end'])
except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,OSError,RecursionError):
    parser.error('Invalid file. Check metadata, terms, identifiers, and paired cases.')
print(json.dumps(data if args.template else view,indent=2,sort_keys=True))
