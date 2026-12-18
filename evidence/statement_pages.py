"""Validate page links without guessing ordering from printed amounts."""
from . import tables
from .charges import require

ISSUE = 'Provide consecutive invoice pages with a single header and a final settlement.'


def normalize(records):
    if len(records) == 1 and isinstance(records[0][1], dict) and set(records[0][1]) == {'pages'}:
        number, doc = records[0]
        require(isinstance(doc['pages'], list), ISSUE)
        pages = [(row, f'Record {number-1}.pages[{i}]') for i,row in enumerate(doc['pages'])]
    elif any(isinstance(obj, dict) and 'page' in obj for _,obj in records):
        pages = [(row, f'Record {number-1}') for number, row in records]
    else:
        return None
    require(1 <= len(pages) <= 500, ISSUE)
    expected = set(map(str, range(1, len(pages)+1)))
    result = []
    for page, path in pages:
        tables.checkpoint()
        require(isinstance(page, dict) and isinstance(page.get('page'), str)
                and page['page'] in expected, ISSUE)
        index = page['page']
        expected.remove(index)
        roles = {'page','invoice_id','lines'}
        if index == '1':
            roles.add('header')
        if index == str(len(pages)):
            roles.add('summary')
        require(page.keys() == roles, ISSUE)
        ref = page['invoice_id']
        require(isinstance(ref, str) and ref.strip(), ISSUE)
        tables._validate(ref)
        if 'header' in page:
            header = page['header']
            require(isinstance(header, dict) and header.get('invoice_id') == ref, ISSUE)
            result.append((header, path+'.header', 'header', {}))
        result.append(({'invoice_id':ref}, path, 'header', {}))
        lines = page['lines']
        require(isinstance(lines, list) and lines, ISSUE)
        for i, line in enumerate(lines):
            require(isinstance(line, dict) and 'line_id' in line, ISSUE)
            result.append((line, f'{path}.lines[{i}]', 'item', {}))
        if 'summary' in page:
            result.append((page['summary'], path+'.summary', 'totals', {}))
    return result
