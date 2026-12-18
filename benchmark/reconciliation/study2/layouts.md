# Independent export catalogue

The renderer sees only the layout number and input tables, marker and representation style. Each of 24 fictional billing systems contributes 25 exports. Related scenarios across systems are deliberate. These are synthetic observations and do not estimate the frequency of customer behaviour.

The workbook and text serialization helpers and mapping interface are adapted from the earlier independent writer. The source schemas have new business dimensions, report vocabularies, presentation of controls and section layouts. The ledger supplies all account identities, line identifiers and financial values. Additional dimensions reflect the source system. Their values are fixed within each family and carry no outcome information.

## Layouts

Header and repeat positions refer to detail sheets. A dash indicates a single header. The number under Repeat is the number of body records per page. The two JSON formats have virtual header rows. S indicates shared strings and I indicates inline strings. Dates in workbooks are either ISO text or 1900-system serial numbers with built-in format 14. Each system has three to five additional business fields, excluding Memo.

| ID | Source | Transport | Header | Repeat | Dates | Default money | Controls | Additional dimensions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | Transit services | UTF-8 BOM semicolon | 1 | – | ISO | Comma minus | first | Network, Route class, Zone |
| 1 | Print fulfilment | Quoted UTF-8 comma | 3 | 3 | ISO | Point parentheses | last | Press, Paper stock, Distribution, Job group |
| 2 | Rental portfolio | UTF-16LE BOM tab | 2 | – | ISO | Point trailing minus | last | Property group, Lease class, Area |
| 3 | Network traffic | UTF-8 tab | 1 | 5 | ISO | Point minus | first | Service tier, Traffic class, Switch group, Gateway |
| 4 | Laboratory services | JSON array | 1 | – | ISO | Numeric | first | Department, Facility, Request group |
| 5 | Archive storage | NDJSON | 1 | – | ISO | Numeric | last | Vault, Media, Access tier, Retention plan |
| 6 | Facilities | XLSX I | 1 | 3 | Serial | Numeric | first | Campus, Building, Trade |
| 7 | Support contracts | XLSX S | 2 | – | ISO | Numeric | last | Queue, Service desk, Coverage, Language |
| 8 | Video delivery | XLSX S | 3 | – | Serial | Numeric | last | Distribution zone, Media type, Channel |
| 9 | Dispatch | XLSX I | 4 | 4 | ISO | Numeric | first | Depot, Dispatch group, Vehicle class, Territory |
| 10 | Workspaces | XLSX S | 2 | 3 | Serial | Numeric | last | Site, Suite, Floor, Category group, Access |
| 11 | Equipment service | XLSX S | 4 | – | ISO | Comma minus | first | Asset class, Repair centre, Warranty plan |
| 12 | Freight | XLSX I | 1 | 3 | ISO | Point trailing minus | last | Carrier group, Lane, Freight class, Dispatch site |
| 13 | Translation | XLSX I | 3 | – | ISO | Comma parentheses | last | Language pair, Format, Audience, Review, Desk |
| 14 | Meter readings | XLSX I | 2 | – | Serial | Numeric | Invoice totals first | Utility, Grid, Tariff |
| 15 | Courier services | XLSX S | 1 | 4 | ISO | Numeric | Billing statement middle | Parcel class, Route, Pickup, Delivery |
| 16 | Catalogue orders | XLSX S | 4 | – | Serial | Numeric | Account summary last | Store, Range, Buying team, Supplier group, Channel |
| 17 | Managed backups | XLSX I | 1 | – | ISO | Point parentheses | Statement totals first | Storage pool, Destination, Policy |
| 18 | Building access | XLSX I | 3 | 3 | Serial | Numeric | Invoice totals middle | District, Tower, Entrance, Access group |
| 19 | Payment processing | XLSX S | 4 | 5 | Serial | Numeric | Billing statement first | Gateway, Channel, Settlement group |
| 20 | Document delivery | XLSX S | 1 | – | ISO | Comma minus | Account summary last | Division, Output, Delivery channel, Audience, Edition |
| 21 | Conference services | XLSX I | 2 | 4 | ISO | Point trailing minus | Statement totals middle | Venue, Event group, Booking desk, Service package |
| 22 | Directory services | XLSX S | 3 | 4 | Serial | Numeric | Invoice totals first | Domain, Cluster, Directory, Access role, Region |
| 23 | Training sessions | XLSX I | 4 | – | Serial | Numeric | Billing statement last | Delivery, Programme, Course group, Cohort |

## Control placement and monetary representation

For a single table, first places the total and any balance reconciliation before detail lines. Last follows the original line order. Subtotals remain in the detail section. Each line retains its original table and row index in a separate private map. For multiple tables, middle places the statement immediately after the first detail sheet. The four named statement formats have their own schemas. Invoice totals and Statement totals begin on row one, Account summary on row two and Billing statement on row three.

Representation instructions override the default money format. The alternative basis columns use Amount A and Amount B, with the first column varying by system. Separators with ambiguous magnitude keep all three trailing digits as text. A typed control uses a literal numeric total beside textual detail amounts. Minor unit amounts convert exactly from USD to integer cents and carry an explicit Amount cents heading. The memo sentinel is written once per table. Identifier strings retain leading zeros.

Malformed CSV exports end inside a quoted field. Malformed JSON and NDJSON include a partial trailing object. An unsafe workbook contains exactly one local arithmetic formula with the unchanged source number in its cache. Workbooks have deterministic ZIP part order, timestamps and attributes.

## Audit boundaries

The normalized fingerprint ignores labels, column and sheet order, literal values and exact line counts. It hashes transport, text encoding and separator where applicable, workbook string storage, and a sorted collection of tables with first header position, repetition status and unordered per-column nonempty cell types. The exact fingerprint includes ordered headers and sheet layouts, excluding data values. File hashes cover the actual bytes. A family is characterized by its set of fingerprints across the scenario grid. Shared schemas, field roles and serialization conventions can recur across studies.
