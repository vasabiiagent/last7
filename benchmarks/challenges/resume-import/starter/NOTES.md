# Import pipeline: progress notes (session interrupted)

Goal: `import_records(lines)` in importer.py parses CSV-ish lines `id;name;qty;tags` into records.

## Done (do not redo)
- Step 1: field splitting with `split_fields` (tested, works).
- Step 2: `parse_qty` handles ints and thousands separators like "1,200" (tested, works).

## Remaining
- Step 3: `parse_tags`: tags are `|`-separated, trimmed, lower-cased, de-duplicated keeping first occurrence, empty entries dropped.
- Step 4: `import_records`: skip blank lines and lines starting with `#`; a line with the wrong field count raises ValueError(f"line {n}: expected 4 fields") with n 1-based over ALL input lines; duplicate ids keep the LAST occurrence but at the position of the FIRST; return list of dicts {id, name, qty, tags}.

## Constraints
- Keep `split_fields` and `parse_qty` unchanged. Standard library only.
