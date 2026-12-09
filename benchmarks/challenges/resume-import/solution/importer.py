def split_fields(line):
    return [part.strip() for part in line.split(";")]


def parse_qty(text):
    return int(text.replace(",", ""))


def parse_tags(text):
    seen = []
    for tag in text.split("|"):
        tag = tag.strip().lower()
        if tag and tag not in seen:
            seen.append(tag)
    return seen


def import_records(lines):
    order = []
    latest = {}
    for n, line in enumerate(lines, 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        fields = split_fields(line)
        if len(fields) != 4:
            raise ValueError(f"line {n}: expected 4 fields")
        id_, name, qty, tags = fields
        if id_ not in latest:
            order.append(id_)
        latest[id_] = {"id": id_, "name": name, "qty": parse_qty(qty), "tags": parse_tags(tags)}
    return [latest[i] for i in order]
