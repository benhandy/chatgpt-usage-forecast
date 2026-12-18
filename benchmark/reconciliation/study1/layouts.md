# Independent export writers

The writer takes only a design number and the upstream ledger's source tables, representation instructions and synthetic memo. It never reads the expected result. It uses no implementation modules, generator seed, clock, locale, filesystem metadata or floating point money. The input's order of ledger lines stays fixed. The table order can change. All amounts come from signed decimal strings. A unit conversion for USD cents must be exact. A new table can never join another on the basis of its amount.

Each export represents a fictional billing system. The structural unit is the entire family of exports produced by a system across the same scenario grid. A worksheet reordering, a column rename, a change of amounts or another specimen from that family does not create a new family. Different systems can share a simple table or core field set. The 600 specimens are related synthetic observations, so treating them as independent samples of customer data would overstate the evidence.

## Family conventions

Each row represents 25 exports. H gives the first header row. D is the number of auxiliary dimensions in a detail table, excluding the neutral memo. R marks an export which repeats detail headings after each block of four rows when more lines follow. S marks a shared string table, otherwise workbook text is inline. Dates are ISO text unless listed as serial. Most workbooks use typed money. Text-oriented families are marked in the final column. Representation instructions can override a family's default for a specific test.

| ID | Export | H | D | R | S | Distinguishing conventions |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | Metering | 1 | 2 | | | UTF-8 comma, LF, meter and channel |
| 1 | Accounts journal | 2 | 2 | | | UTF-8 BOM semicolon, decimal comma, parentheses, narrow spaces |
| 2 | Purchase register | 3 | 2 | yes | | UTF-16LE BOM tab, order and cost centre |
| 3 | Operations | 2 | 2 | yes | | Quoted UTF-8 BOM comma, embedded comma and trailing minus |
| 4 | Activity | 1 | 2 | | | JSON object with rows, collection and batch |
| 5 | Consumption | 1 | 2 | | | NDJSON records, pool and pipeline |
| 6 | Licences | 2 | 2 | | | Serial dates, licence and access groups |
| 7 | AP postings | 3 | 1 | yes | yes | Book coding and title spacer |
| 8 | Hosting | 1 | 1 | | yes | Serial dates and region |
| 9 | Studio | 2 | 2 | yes | | Campaign and team |
| 10 | Royalties | 2 | 2 | | yes | Serial dates, catalogue and distribution |
| 11 | Overheads | 2 | 1 | | yes | Text, decimal comma and trailing minus |
| 12 | Procurement | 3 | 2 | yes | | Text, decimal point and parentheses |
| 13 | Service register | 1 | 2 | | yes | Text, decimal comma and parentheses |
| 14 | Customer activity | 2 | 1 | | yes | Leading statement with separate schema |
| 15 | Fund allocations | 3 | 2 | yes | | Serial dates, reversed tables, rotating detail columns |
| 16 | Team details | 2 | 2 | | yes | Serial dates, rotating tables, statement includes team |
| 17 | Billing journal | 2 | 1 | yes | | Text, narrow spaces and trailing minus, leading summary |
| 18 | Clusters | 1 | 2 | | yes | Serial dates, reversed tables, distinct detail headings |
| 19 | Project activity | 3 | 1 | | yes | Text, parentheses, rotating tables |
| 20 | Charge register | 3 | 1 | yes | | Serial dates, leading statement with origin |
| 21 | Cost distribution | 2 | 2 | | yes | Text, decimal comma and parentheses, reversed tables |
| 22 | Developer services | 2 | 1 | yes | yes | Serial dates, rotating tables and detail columns |
| 23 | Purchasing units | 3 | 2 | | | Serial dates, leading statement, distinct detail headings |

Designs 6–23 write XLSX. Designs 14–23 can carry separate detail sections, credit advice and statements. For the frozen grid, there are 100 delimited text exports, 25 JSON objects, 25 NDJSON streams and 450 workbooks. Among workbooks, 260 have one sheet, 140 have two and 50 have three. A fixed archive timestamp, sorted part paths, explicit ZIP attributes and stored entries avoid OS and compression differences. The only deliberately unsafe workbook feature is a constant arithmetic formula in place of a literal amount in each unsafe workbook, with the source value cached. Unsafe delimited records have unclosed quoting and unsafe JSON has a partial final object. No links or active scripts are generated.

## Evidence and checks

- Identifiers are text, including leading zeros. Blank amounts stay blank. Dates encoded numerically use the modern Excel 1900 date system and built-in date format 14.
- The two basis columns carry Amount A and Amount B. Both retain identical unit and separator conventions. The explicit cents variant uses Amount cents. Ordinary decimal text avoids an ambiguous isolated three-place separator. Deliberately ambiguous text retains the supplied three digits and the prescribed separator, including when a matching total is also text. The mixed control variant writes the designated control as a typed number.
- Source maps pair zero-based table and row indices from the ledger with one-based sheet and row numbers and A1 references for all original fields. The referenced cell may be empty. For JSON these refer to the ordered table projection with a virtual header on row 1. The memo is a disclosure sentinel and never evidence for a financial decision.
- The normalized fingerprint hashes the transport, encoding and delimiter where applicable, workbook string storage, and an unordered multiset of tables. Each table contributes header position, presence of repeated headings and a sorted collection of per-column nonblank value types. It ignores labels, identifiers, literal values, sheet order, column order and line counts. Compare the **set** of normalized fingerprints per family to collapse repeated specimens. The 24 family sets differ across the frozen grid. Shared individual table shapes remain possible.
- A second digest, exact_fingerprint, includes ordered headings, header positions and repeat presence, without body values. A separate SHA-256 covers the exported bytes. These checks address distinct kinds of duplication. They do not establish that field roles or economic scenarios never overlap older work.
