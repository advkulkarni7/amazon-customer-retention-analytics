# Tableau workbook schema (TWB 2026.3)

`twb_2026.3.0.xsd` is Tableau's official XML Schema for Tableau workbook (`.twb`) files of version 2026.3, copied unchanged from the repository [tableau/tableau-document-schemas](https://github.com/tableau/tableau-document-schemas):

| Item | Value |
| --- | --- |
| File in that repository | `schemas/2026_3/twb_2026.3.0.xsd` |
| Commit | `40ed4ca1a86996d6e57af1cdb95145e8696bab3c` (2026-12-09) |
| Schema build | 20263.26.1022.1645 (published 2026-10-30) |
| SHA-256 | `24ab6c057d322dae9fc6572ba4a649b56012e4b9f8a2a0305696c6a98e03a964` |
| Licence | Apache License 2.0, Copyright (c) 2024 Salesforce, Inc. ([LICENSE.txt](LICENSE.txt)) |
| Retrieved | 2026-12-24 |

The installed Tableau Desktop is 2026.3 (build 20263.26.1214.1327), so this is the matching schema, not just the closest one. `python -m src.tableau_workbook` validates the generated workbook against it (D-064).

**The published schema is not what Tableau checks on load.** Tableau 2026.3 validates a workbook against its own schema, resolving its feature-dependent parts from the workbook's feature manifest. The repository README suggests version `26.3` with `<ManifestByVersion />`; Tableau 2026.3 (build 20263.26.1214.1327) refused a workbook written that way, although this schema accepts it (D-064). The generator therefore writes version `18.1` with an explicit feature manifest, as Tableau itself does. Passing this schema is necessary, not sufficient: opening the workbook in Tableau is the final check.

What the schema does and does not check, in the repository's own words: successful syntactic validation "doesn't guarantee that a workbook will open in Tableau"; the schema does not validate attributes in connection elements, calculated field contents, or references to other named workbook contents. Opening the workbook in Tableau is the semantic check.
