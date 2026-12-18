"""Stateless, local preview. Re-read original terms and archive for every comparison."""
from base64 import b64decode
import json
import re

from evidence import ordinary, tables
from evidence.ingest import check, loads
from shadow.archived import load
from . import service


def _original(files, file, choices):
    """An operator-configured original or a single explicit original in this selection."""
    prior = None
    for index, raw in enumerate(files):
        if not raw.lstrip().startswith(b'{') or b'"evidence"' not in raw or b'"terms"' not in raw:
            continue
        try:
            data = loads(raw.decode('utf8'))
        except ValueError:
            continue
        if isinstance(data, dict) and isinstance(data.get('evidence'),dict) and 'terms' in data:
            check(prior is None)
            prior = index
    if prior is not None:
        raw = files.pop(prior)
        choices = {str(i): choices.get(str(i + (i >= prior)), {}) for i in range(len(files))}
    else:
        raw = service.read_bytes(file)
    return prior, service.decode(raw) if raw is not None else None, choices


def _outcome(view, saved, original, doc, proposed):
    """Use the archive's plan and terms. No receipt or join key leaves this boundary."""
    from evidence.follow import compare
    bill = compare(view, saved['plan'], 'upload', json.dumps(doc), saved=saved,
                   original=original, proposed=proposed)
    old = {r['id']: r for r in view['rows']}
    previous = []
    for pos, row in enumerate(bill['rows']):
        entry = old[row['id']]
        previous.append(dict(id=pos,requests=entry['requests'],amount=entry['amount']))
        row.pop('owner',None)
        row.update(id=pos,workflow='Approved workflow' if len(bill['rows']) == 1 else f'Workflow {pos+1}')
    return dict(bill=bill, previous=previous,
                view=dict(start=view['start'],end=view['end'],simulated=view['source']=='synthetic-import'))


def preview(path, request, file=None):
    check(request.keys() <= {'op','files','choices','memory','next'})
    encoded = request['files']
    check(type(encoded) is list and 1 <= len(encoded) <= 12 and all(isinstance(x,str) for x in encoded))
    files = [b64decode(x,validate=True) for x in encoded]
    check(sum(map(len,files)) <= 16_000_000)
    choices, memory = request.get('choices',{}), request.get('memory',{})
    check(type(choices) is dict and len(choices)<=12 and type(memory) is dict and len(memory)<=32)
    for group in choices.values():
        check(type(group) is dict and group.keys() <= {'sheet','amount','dates','numbers','summaryNumbers','credit','scale','association','invoice'} and
              all(isinstance(value,str) and len(value)<16 for value in group.values()))
    check(all(re.fullmatch('[a-f0-9]{64}',k) and isinstance(v,str) and v in ordinary.LAYOUT
              for k,v in memory.items()))
    prior, original, choices = _original(files, file, choices)
    saved = None
    if original:
        try:
            view = service.book(original, service.utc().date().isoformat(), False, strict=True)
            view = dict(view, simulated=False)
            saved = load(path,view)
        except (KeyError, TypeError, ValueError, ArithmeticError, AttributeError):
            saved = None
    with tables.limited():
        result, doc = ordinary.review(files,choices,memory,original=original,saved=saved)
    if prior is not None:
        result['items'].insert(prior,dict(role='Original terms',notes=[
            'Matched a saved local plan.' if saved else 'No matching local approval. No action authorized.']))
    if doc:
        try:
            result['outcome'] = _outcome(view,saved,original,doc,request.get('next'))
        except (ValueError, KeyError, TypeError, ArithmeticError):
            if request.get('next') is not None:
                raise ValueError('Invalid goal.') from None
            result['operation'].update(detail='The comparison did not pass the saved plan checks.',
                                       next='Check dates, prices and service quantities')
    return result
