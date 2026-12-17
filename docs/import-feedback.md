# Recover from a rejected import

In **Data**, choose a de-identified [spend-1 file](evidence.md) or an [opportunity scenario](opportunities.md). Use UTF-8 JSON up to 16,000,000 bytes. Choose **Check the next bill** from the original plan for a later invoice.

A failed check leaves the current source, plan and comparisons in place. Correct the file locally and choose it again. The same filename works. To continue with the current source, close the dialog. Only **Open validated source** switches to the new evidence. Reopen the file after a page reload or when the one-hour preview or session expires.

## Try a fictional failure

1. Keep the demo open. Save the example below as a new local JSON file and select it in **Data**.
2. The message identifies row 1 and asks for a quoted decimal charge. Close the dialog and verify that the demo remains visible.
3. Replace the numeric `72` with the string `"72"`. Choose the corrected file. The preview now shows CAD 72, no supplied budget and no statement. Its historical dates and currency limit the file to exploration. Keep the original evidence intact when reviewing old periods.

```json
{
  "schema": "spend-1",
  "workspace": "Fictional-import",
  "source": "example",
  "revision": 1,
  "recorded": "2024-12-01T00:00:00Z",
  "start": "2024-11-01",
  "end": "2024-12-01",
  "currency": "CAD",
  "rows": [
    {"id": "one", "provider": "Test", "product": "Test", "account": "acct", "amount": 72}
  ]
}
```

## Understand the diagnosis

- A line and column locate JSON syntax errors. A row number counts service records from 1 in the original file order. The first error can conceal another.
- For a duplicate ID, check for a repeated charge before editing any identifiers. For missing coverage, check the original export. Preserve unknown quantities and dates.
- **Exploration only** means the file passed structural checks but supports no recommended change. Check dates, statement reconciliation, currency and workflow evidence. **Coverage and ownership** shows how many days have records and which costs lack assignment.
- An unavailable preview can result from expiry or a local service failure. Verify that the dashboard is running and select the file again.

The local server receives the JSON text for validation. Rejection messages use fixed guidance and numeric positions. They omit filenames, submitted field names, values and exception text. Unrecognized errors receive general format guidance. Valid local files can contain sensitive aliases. Follow the [retention and deletion guide](evidence.md).

## Reproduce the checks

Run `python3 -m unittest discover -s tests -p 'test_import_feedback.py'`. With the [browser dependencies](../CONTRIBUTING.md) available, start a disposable `python3 dashboard.py --demo --port 8834` and run `node tests/import_feedback.cjs` in a second terminal. The browser journey checks malformed documents, keyboard retry, a simulated expired preview, preservation of both demo and imported sources, and six viewport widths.
