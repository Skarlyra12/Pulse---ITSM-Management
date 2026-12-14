# Negative fixtures

Hostile or malformed inputs, used only by tests. Each file is small and documented here.

| File | What it exercises | Expected outcome |
| --- | --- | --- |
| `malformed.csv` | 7 data rows: 2 valid, 1 missing case ID, 1 unparseable timestamp, 1 timestamp without an offset, 1 unknown lifecycle, 1 with too many fields | Strict policy: job fails, 5 rejections reported. Permissive: 2 events published, 5 rejections reported |
| `xxe.xes` | XML external entity pointing at a local file | Refused: `xml_forbidden_construct`; the file is never read |
| `billion-laughs.xes` | Exponential entity expansion | Refused: `xml_forbidden_construct`, before any expansion |
| `truncated.json` | A JSON array cut off mid-record | Refused: `malformed_json` |
