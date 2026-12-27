"""Bounded recorded CSV replay; never captures or injects packets."""
import csv
import hashlib
import io
from flowbatch.scoring import InputError, MAX_BYTES, MAX_ROWS, MAX_COLUMNS, score_csv

CHUNK_SIZES = (50, 100, 250)

def read_source(binary, expected_total):
    payload = binary.read(MAX_BYTES + 1)
    if not 0 < len(payload) <= MAX_BYTES:
        raise InputError("Replay source is empty or exceeds 10 MiB.")
    try:
        reader = csv.reader(io.StringIO(payload.decode("utf-8-sig"), newline=""), strict=True)
        header = next(reader, [])
        if not 0 < len(header) <= MAX_COLUMNS:
            raise InputError("Invalid replay CSV header.")
        rows = []
        for row in reader:
            if not row or all(not cell.strip() for cell in row):
                continue
            if len(row) != len(header) or len(rows) >= MAX_ROWS:
                raise InputError("Replay CSV row structure or row count is invalid.")
            rows.append(row)
        if len(rows) != expected_total or not rows:
            raise InputError("Replay source row count differs from the completed batch.")
        return hashlib.sha256(payload).hexdigest(), header, rows
    except (UnicodeError, csv.Error) as exc:
        raise InputError("Invalid UTF-8 replay CSV.") from exc

def score_chunk(header, rows, offset, size, model, features, threshold):
    chunk = rows[offset:offset + size]
    if not chunk:
        raise InputError("No flows remain at the requested cursor.")
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(header)
    writer.writerows(chunk)
    counts, _, result = score_csv(io.BytesIO(buf.getvalue().encode("utf-8")), model, features, threshold, row_limit=size)
    # Only bounded numeric/decision output leaves this function; no network identifiers.
    examples = []
    for row in csv.DictReader(io.StringIO(result.decode("utf-8"))):
        examples.append({"row":offset+int(row["row"]), "decision":row["decision"],
                         "attack_score":float(row["attack_score"]) if row["attack_score"] else None})
    return counts, examples[-20:]
