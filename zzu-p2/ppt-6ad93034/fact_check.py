"""Match reported values without accepting a suffix or sign flip of a different measurement."""
import re
import unicodedata


def normalize(s):
    s = unicodedata.normalize("NFKC", str(s)).replace("−", "-").replace("≤", "<=").replace("≥", ">=")
    s = re.sub(r"([<>]=?|[±+-])\s+(?=\d)", r"\1", s)
    return re.sub(r"(?<=\d)\s+(?=%)", "", " ".join(s.split()))


def contains(text, literal):
    value = normalize(literal)
    if not value:
        return False
    left = right = ""
    if re.match(r"[<>±+\d.-]", value):
        left = r"(?<![\d.±+<>-])(?<![<>]=)(?<!\d,)"
    if value[-1].isdigit():
        right = r"(?!\d|[.,]\d|[eE][+-]?\d|%)"
    elif re.search(r"\d", value) and value[-1].isascii() and value[-1].isalpha():
        right = r"(?![A-Za-z0-9/])"
    return bool(re.search(left + re.escape(value) + right, normalize(text)))


def in_table(slide, spec, literal):
    hits = []
    for shape in slide.shapes:
        if not shape.has_table or ("shape_id" in spec and shape.shape_id != spec["shape_id"]):
            continue
        table = shape.table
        for col in range(1, len(table.columns)):
            if normalize(table.cell(0, col).text) != normalize(spec["column"]):
                continue
            for row in range(1, len(table.rows)):
                if normalize(table.cell(row, 0).text) == normalize(spec["row"]):
                    hits.append(table.cell(row, col).text)
    return len(hits) == 1 and contains(hits[0], literal)
