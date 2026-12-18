"""Translate rejected baselines into fixed guidance. Never reflect parser text or file keys."""
import json
import re

from evidence.ingest import HEADER, loads, code


class PreflightError(ValueError):
    def __init__(self, hint):
        super().__init__('File rejected.')
        self.hint = hint


FORMAT = 'Unsupported format. Choose spend-1 JSON or a scenario with evidence, terms and budget.'
DATE = 'Use valid YYYY-MM-DD dates for the service period.'
CONTRACT = 'Check contract fields and paired evaluations against the opportunity scenario template.'
ALIAS = 'Use a short, approved alias for each identifier. Remove emails, access keys and personal details.'
PRECISION = ('The amounts exceed dashboard precision. Use the evidence CLI to inspect the original '
             'charges without rounding.')
HINTS = {
    'Incomplete service window.': 'The service period must end after it starts and before or on the recording date.',
    'Invalid service date.': DATE,
    'Invalid UTC record timestamp.': 'Use a valid recording time in YYYY-MM-DDTHH:MM:SSZ format.',
    'Record is in the future.': 'The recording time is in the future. Check the source clock and UTC timestamp.',
    'Expected one to 100,000 rows.': 'Include 1 to 100,000 service rows for one complete period.',
    'Check required fields and remove unsupported columns.':
        'Remove unsupported columns and include a unique ID, provider, product, account and amount.',
    'Expected a short, non-sensitive identifier.': ALIAS,
    'Actor must be pseudonymous.': ALIAS,
    'Expected a bounded whole count.': 'Use nonnegative whole counts up to 10¹⁵.',
    'Use a nonnegative decimal string with at most 12 places.':
        'Enter the charge as a nonnegative decimal string in quotes, with up to 12 decimal places.',
    'Row outside service period.': 'Keep the row dates within the service period, with the end after the start.',
    'Distinct successes exceed available attempts.': 'Reconcile successes, failures and retries with total requests.',
    'Inconsistent traffic counts.': 'Reconcile eligible, protected and duplicate calls with total requests.',
    'Duplicate source row identifier.': 'Found a duplicate ID. Check for a repeated charge before assigning IDs.',
    'Overlapping rules for one project.': 'Remove overlapping dates from the project allocation rules.',
    'Split this row at the mapping boundary.': 'Split the charge at the date when the project assignment changes.',
    'Conflicting direct and mapped evidence.': 'Reconcile the direct assignment with the project mapping.',
    'Cannot allocate a charge that already has a team.': 'Choose either direct team ownership or allocation.',
    'Dashboard requires exact micro-unit precision. Use the evidence CLI.': PRECISION,
    'Derived value exceeds exact display precision.': PRECISION,
    'Check contract, scope or paired evidence fields.': CONTRACT,
}


def _syntax(raw):
    # The strict reader deliberately collapses parse errors. Locate syntax
    # failures only on rejection, without returning the decoder's own message.
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise PreflightError('Found a duplicate JSON key. Use each key only once per object.')

    try:
        json.loads(raw, object_pairs_hook=unique)
    except PreflightError as rejection:
        return rejection.hint
    except json.JSONDecodeError as error:
        return (f'Invalid JSON near line {error.lineno}, column {error.colno}. '
                'Check quotes, commas and brackets.')
    except (ValueError, RecursionError):
        return 'Use a single JSON document with shorter numbers and fewer nested objects.'
    return 'Use standard JSON numbers. Remove non-finite values or numbers outside the supported range.'


def _structure(raw):
    # Look closer only for generic validation failures. This never accepts
    # input, changes the validated snapshot or opens a second request.
    from .service import MAX
    data = loads(raw)
    if not isinstance(data, dict):
        return FORMAT
    if data.get('schema') == 'follow-1':
        return 'This is an invoice. Open the original plan and use Check the next bill.'
    if 'evidence' in data:
        if data.keys() != {'evidence', 'terms', 'budget'}:
            return 'A scenario requires only evidence, contract terms and a budget. Use null for an unknown budget.'
        budget = data['budget']
        if budget is not None and (type(budget) is not int or not 0 <= budget <= MAX):
            return 'Give the budget in nonnegative whole millionths of the currency, or use null if unknown.'
        doc = data['evidence']
    else:
        doc = data
    if not isinstance(doc, dict) or doc.get('schema') != 'spend-1':
        return FORMAT
    if 'currency' not in doc and HEADER - {'currency'} <= doc.keys():
        return 'Missing currency. Include a three-letter uppercase currency code for the entire period.'
    if not (HEADER | {'rows'}) <= doc.keys():
        return 'The spend-1 file is incomplete. Include the full header, service dates, currency and rows.'
    if doc.keys() - HEADER - {'rows', 'statement', 'mappings'}:
        return 'Remove unsupported fields from the spend-1 header. Only include approved metadata.'
    if type(doc['revision']) is not int or not 1 <= doc['revision'] <= 10**15:
        return 'Use a positive whole revision number up to 10¹⁵.'
    if not isinstance(doc['currency'], str) or not re.fullmatch('[A-Z]{3}', doc['currency']):
        return 'Use a three-letter uppercase currency code for the entire period.'
    if not isinstance(doc['recorded'], str) or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', doc['recorded']):
        return HINTS['Invalid UTC record timestamp.']
    if any(not isinstance(doc[k], str) or not re.fullmatch(r'\d{4}-\d\d-\d\d', doc[k]) for k in ('start', 'end')):
        return DATE
    if 'terms' in data and isinstance(doc['rows'], list):
        ids = {r['id'] for r in doc['rows'] if isinstance(r, dict) and isinstance(r.get('id'), str)}
        if not isinstance(data['terms'], dict) or data['terms'].keys() - ids:
            return 'Match every contract to a service row ID. Use an empty terms object for exploration only.'
    if 'mappings' in doc:
        return 'Check the dates, fields and shares of the project allocation rules.'
    return FORMAT


def hint(raw, error):
    reason = str(error)
    if reason == 'Expected a short, non-sensitive identifier.':
        data = loads(raw)
        doc = data.get('evidence', data)
        for name in ('workspace', 'source'):
            try:
                code(doc[name])
            except ValueError:
                return (f'Check the {name} ID. Use a non-sensitive alias of 1–64 characters. '
                        'Start with a letter or digit. Use letters, digits, periods, dashes or '
                        'underscores instead of spaces. Keep this alias consistent across exports.')
    if reason == 'Malformed JSON or duplicate keys.':
        return _syntax(raw)
    match = re.fullmatch(r'Row ([1-9][0-9]{0,5}): (.+)', reason)
    if match and int(match[1]) <= 100_000:
        reason = match[2]
        if reason == 'Invalid metadata fields or values.':
            return (f'Row {match[1]}. Check the unit and request totals, actor alias and YYYY-MM-DD dates.')
        if reason in HINTS:
            return f'Row {match[1]}. {HINTS[reason]}'
    if (reason in ('Invalid metadata fields or values.', 'Expected a bounded whole count.')
            or isinstance(error, TypeError)):
        return _structure(raw)
    if reason in HINTS:
        return HINTS[reason]
    return FORMAT
