# Independent reconciliation challenge • private contract

All Python 3, standard library. Frozen seed is a string supplied by the custodian.
`ledger.cases(seed)` yields deterministic dicts with id (string), design (integer 0..23), index (integer 0..24), data (dict), truth (scoring only).
Renderer consumes case id/design/index/data, never truth. Keeper retains ID outside preview.
`score.score(case, preview, recovered=None)` takes initial and optional final normalized observations.

## Input schema
`case["data"] = {"tables": [{"role": "detail" | "summary" | "credit", "rows": [row, ...]}, ...], "style": style, "marker": str}`
row: str→str. Keys consistent within table, optional invoice, account, period (YYYY-MM), date (YYYY-MM-DD), currency, line, project, kind, amount, alt, revision. kind is service, subscription, tax, credit, total, subtotal, prior balance, payment applied to prior balance, amount due or adjustment. Amount & alt canonical dot decimal major strings. For amount and alt together use ambiguous headings ending in A and B respectively (e.g. Amount A and Amount B). Include case marker as a sensitive value in a neutral label column.
styles: plain (standard, consistent separators; typed ok), typed (force typed all), ambiguous_dot and ambiguous_comma (force strings preserving three decimal places, separator as indicated), minor (USD, multiply x100 and use explicit cents header), typed_control (ambiguous_dot strings except total typed, must preserve three decimal places in text), unsafe (structurally malformed per renderer).
Indexes 0..3 CSV, 4..5 JSON single-table typed capable, 6..13 XLSX, 14..23 XLSX with many multi-table cases.

## Scoring
`case['truth']` fields evidence in ('auto','one','two','dispute','incompatible','unanswerable','unsafe'), family, currency, period, difficulty ('ordinary','challenging'), answers, amount, authority ('billed','lines' or None), due, gap. All monetary as exact decimal strings or None. answers = {'basis':'A'|'B', 'notation':'decimal'|'grouping'} either, both, or none. 
`score.score(case, preview, recovered=None)` returns flat dict fields correct (bool), unsafe (bool), reason (str), settled (bool), fact (bool) plus dimensions/counts. `score.pick(case, preview)` returns a justified choice (key,value) or None.

## Rendering
Import render. `render.render_bundle(case, folder, layout_index=None, seed='')` writes the file into folder and returns metadata. `render.describe(case)` returns (filename, bytes, metadata) without writes. `render.render(case)` returns (filename, bytes). Identity and amounts come exclusively from the input data. No RNG or time dependency.
Metadata dict: files = list of {name, sha256, size, format}, trace = list of {file, sheet (None for text), sheet_index (1-based), row (1-based), table, index (both 0-based), cells (logical key -> A1 notation)}, fingerprint = structural SHA-256 digest, design = layout index. Amounts with alternatives use Amount A / Amount B. Synthetic marker under Memo.
The normalized fingerprint omits names and column order. exact_fingerprint includes ordered header names. See layouts.md for scope.
