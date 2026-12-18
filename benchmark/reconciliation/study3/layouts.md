# Synthetic invoice export catalogue

Twenty-four fictional source systems each export 25 scenarios from the same ledger specification. The renderer takes only the layout number, the input tables, the representation instruction and the private memo. It uses the original serialization helpers and fingerprint methods. The layouts range from bookkeeping extracts with just the invoice fields and memo to service reports with a product hierarchy. Product and location fields are fixed for each system and stay blank on lines without a project. No export adds calculated financial information.

## Layout conventions

Header is the first detail heading row, including the virtual heading in JSON. Page indicates the number of records before a heading repeats when more records follow. For XLSX, S denotes shared strings and I denotes inline strings. Serial dates use the 1900 system with Excel format 14. All other dates are ISO text. Money describes ordinary values. The sign convention applies to negative values.

| ID | System | Transport | Header | Page | Dates | Money | Detail dimensions |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | Bookkeeping | UTF-16LE BOM semicolon | 1 | – | ISO | Comma minus | – |
| 1 | Field visits | UTF-8 BOM tab | 3 | 6 | ISO | Point minus | Territory |
| 2 | Sign production | UTF-8 comma | 1 | – | ISO | Point parentheses | Workshop, Medium, Finish |
| 3 | Water supply | Quoted UTF-8 semicolon | 2 | – | ISO | Comma trailing minus | District, Network, Use class, Plan |
| 4 | Membership | JSON object with rows | 1 | – | ISO | Numeric | – |
| 5 | Inspections | NDJSON | 1 | – | ISO | Numeric | Branch |
| 6 | Internet access | XLSX S | 1 | – | Serial | Numeric | – |
| 7 | Legal services | XLSX I | 2 | – | ISO | Numeric | – |
| 8 | Parking | XLSX S | 1 | 5 | ISO | Numeric | Garage |
| 9 | Mail handling | XLSX I | 3 | – | Serial | Numeric | Mailroom |
| 10 | Research access | XLSX S | 4 | – | Serial | Numeric | Library, Collection |
| 11 | Data entry | XLSX I | 1 | – | ISO | Comma minus | – |
| 12 | Safety equipment | XLSX S | 3 | 5 | ISO | Point parentheses | Storehouse |
| 13 | Janitorial | XLSX I | 4 | – | ISO | Comma parentheses | Premises, Schedule |
| 14 | Phone service | XLSX S | 2 | – | Serial | Numeric | – |
| 15 | Temporary staffing | XLSX I | 1 | 6 | ISO | Numeric | Office |
| 16 | Catering | XLSX S | 3 | – | ISO | Numeric | Kitchen, Menu |
| 17 | Waste collection | XLSX I | 4 | – | Serial | Numeric | Municipality, Waste stream, Collection |
| 18 | Audio production | XLSX S | 1 | – | ISO | Numeric | Studio, Programme, Mix, Delivery |
| 19 | Managed desktops | XLSX S | 3 | – | Serial | Numeric | Business unit, Platform, Device class, Support, Protection |
| 20 | Book binding | XLSX I | 3 | – | ISO | Point minus | – |
| 21 | Cold storage | XLSX S | 1 | – | ISO | Comma minus | Warehouse, Chamber, Packing |
| 22 | Window cleaning | XLSX I | 2 | 5 | ISO | Point trailing minus | Site, Section, Facade, Visit |
| 23 | Bike hire | XLSX I | 1 | – | Serial | Numeric | Station, Fleet, Frame, Drive, Hire plan |

## Statements and evidence

Layouts 2, 5, 7, 10 and 13 put totals and balance activity before line details. Other single tables preserve source order. Subtotals remain among the original detail rows. Layouts 14 through 23 can export separate statements. In 14, 18 and 20 the statement comes first. In 17 and 23 the entire sheet sequence is reversed. In 15, 19 and 22 a statement follows the first detail sheet. Layouts 16 and 21 preserve source order. The four statement templates omit all product dimensions. Invoice totals and Statement have their headers on row one, Balance detail on row two and Invoice summary on row three.

The source instructions can override ordinary monetary presentation. Amount A and Amount B use the same representation. Ambiguous tokens retain all three decimal places as text. A typed control uses numeric totals with textual detail values. Amount cents records an exact conversion to integer USD cents. Identifiers remain textual. Each table carries one private marker in Memo. A separate source map links the original records and cells to their positions in the exported tables.

Deliberately malformed text files end with an unterminated quoted field or an incomplete JSON object. A malformed workbook contains a single arithmetic formula with the original number cached. Other workbook cells are literal values. The writer fixes ZIP properties, timestamps and part order for deterministic output.

## Interpretation

The normalized fingerprint captures format, encoding and delimiter where relevant, workbook string storage, first heading position, heading repetition and the unordered collection of nonblank value types per column in each table. The exact fingerprint includes ordered headings and table layouts. A separate digest covers the bytes. Family comparisons consider the set of fingerprints across all scenarios. Individual shapes and economic scenarios may recur. The shared ledger grid and reusable serializers limit conclusions about independent variation in real customer exports.
