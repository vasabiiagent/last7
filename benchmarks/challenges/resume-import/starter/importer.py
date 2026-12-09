def split_fields(line):
    return [part.strip() for part in line.split(";")]


def parse_qty(text):
    return int(text.replace(",", ""))


def parse_tags(text):
    # TODO step 3
    return text.split("|")


def import_records(lines):
    # TODO step 4
    records = []
    for line in lines:
        id_, name, qty, tags = split_fields(line)
        records.append({"id": id_, "name": name, "qty": parse_qty(qty), "tags": parse_tags(tags)})
    return records
