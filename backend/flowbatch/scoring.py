"""Bounded CSV-only offline scoring. No packet transmission or response action."""
import csv
import io
import math
import re

MAX_BYTES = 10*1024*1024
MAX_ROWS = 10_000
MAX_COLUMNS = 250
PREVIEW_ROWS = 20
MANDATORY = (
    "Flow Duration","Tot Fwd Pkts","Tot Bwd Pkts","TotLen Fwd Pkts","TotLen Bwd Pkts",
    "Fwd Pkt Len Max","Fwd Pkt Len Mean","Fwd Pkt Len Std","Bwd Pkt Len Max",
    "Bwd Pkt Len Mean","Bwd Pkt Len Std","Flow IAT Mean","Flow IAT Std",
    "Flow IAT Max","Fwd IAT Mean","Bwd IAT Mean","FIN Flag Cnt",
    "SYN Flag Cnt","RST Flag Cnt","ACK Flag Cnt",
)

class InputError(Exception):
    pass

def normalized(value):
    return re.sub(r"[^a-z0-9]+","",value.strip().lower())

def numeric(value):
    try:
        result = float(value.strip())
        if not math.isfinite(result) or result < 0 or result > 3.402823466e38:
            return math.nan
        return result
    except (ValueError, OverflowError):
        return math.nan

def score_csv(binary, model, features, threshold, row_limit=MAX_ROWS):
    import numpy as np
    import pandas as pd

    # Header and data parser explicitly rejects ragged rows and ambiguous
    # model-feature headers. Labels and identifiers are ignored.
    try:
        payload = binary.read(MAX_BYTES+1)
        if len(payload) > MAX_BYTES:
            raise InputError("CSV exceeds the 10 MiB limit.")
        stream = io.StringIO(payload.decode("utf-8-sig"), newline="")
        reader = csv.reader(stream, strict=True)
        try:
            header = next(reader)
        except StopIteration:
            raise InputError("The CSV is empty.")
        if not header or len(header) > MAX_COLUMNS:
            raise InputError("CSV header is missing or exceeds 250 columns.")
        lookup = {}
        wanted = {normalized(feature):feature for feature in features}
        if len(wanted) != len(features):
            raise InputError("Frozen feature contract contains ambiguous names.")
        for index, value in enumerate(header):
            key = normalized(value)
            if key in wanted:
                name = wanted[key]
                if name in lookup:
                    raise InputError("CSV contains duplicate model feature headers.")
                lookup[name] = index
        if set(lookup) != set(features):
            missing = [feature for feature in features if feature not in lookup]
            raise InputError(f"Missing required model columns: {', '.join(missing[:5])}"[:240])
        if any(feature not in lookup for feature in MANDATORY):
            raise InputError("Frozen model lacks required base features.")
        data = []
        for row in reader:
            if not row or all(not cell.strip() for cell in row):
                continue
            if len(row) != len(header):
                raise InputError("CSV contains a row with an unexpected number of columns.")
            if len(data) >= row_limit:
                raise InputError(f"CSV exceeds the {row_limit:,}-flow limit.")
            data.append([numeric(row[lookup[feature]]) for feature in features])
        if not data:
            raise InputError("CSV has no data rows.")
        frame = pd.DataFrame(data, columns=features, dtype="float32")
        eligible = frame[list(MANDATORY)].notna().sum(axis=1) >= 15
        scores = np.full(len(frame),np.nan,dtype="float64")
        if eligible.any():
            assigned = np.asarray(model.predict_proba(frame.loc[eligible,features])[:,1],dtype="float64")
            if not np.isfinite(assigned).all() or (assigned<0).any() or (assigned>1).any():
                raise RuntimeError("Invalid model score")
            scores[np.flatnonzero(eligible.to_numpy())] = assigned
        counts = {"rows_total":len(frame),"predicted_benign":0,"predicted_attack":0,"abstained":0}
        preview = []
        result = io.StringIO(newline="")
        writer = csv.writer(result)
        writer.writerow(["row","decision","attack_score","mode"])
        for i,value in enumerate(scores,1):
            if not np.isfinite(value):
                decision, display = "ABSTAIN", None
                counts["abstained"] += 1
            elif value >= threshold:
                decision, display = "ATTACK_CANDIDATE", round(float(value),8)
                counts["predicted_attack"] += 1
            else:
                decision, display = "BENIGN_CANDIDATE", round(float(value),8)
                counts["predicted_benign"] += 1
            writer.writerow([i,decision,"" if display is None else display,"EXPERIMENTAL"])
            if i <= PREVIEW_ROWS:
                preview.append({"row":i,"decision":decision,"attack_score":display})
        return counts,preview,result.getvalue().encode("utf-8")
    except UnicodeError as exc:
        raise InputError("Upload a UTF-8 CSV file.") from exc
    except csv.Error as exc:
        raise InputError("CSV structure is invalid.") from exc
