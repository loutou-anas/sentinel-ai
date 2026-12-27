"""Explicit feature contract: CICFlowMeter 2018 CSVs, no identifiers."""
import re

# Names become a stable, ordered model input schema.
FEATURES = (
    "Flow Duration",
    "Tot Fwd Pkts",
    "Tot Bwd Pkts",
    "TotLen Fwd Pkts",
    "TotLen Bwd Pkts",
    "Fwd Pkt Len Max",
    "Fwd Pkt Len Mean",
    "Fwd Pkt Len Std",
    "Bwd Pkt Len Max",
    "Bwd Pkt Len Mean",
    "Bwd Pkt Len Std",
    "Flow IAT Mean",
    "Flow IAT Std",
    "Flow IAT Max",
    "Fwd IAT Mean",
    "Bwd IAT Mean",
    "FIN Flag Cnt",
    "SYN Flag Cnt",
    "RST Flag Cnt",
    "ACK Flag Cnt",
)
LABEL = "Label"

def normalized(value):
    return re.sub(r"[^a-z0-9]+", "", str(value).strip().lower())

KNOWN_ATTACKS = {
    normalized(label) for label in (
        "FTP-BruteForce", "SSH-Bruteforce", "DoS attacks-GoldenEye",
        "DoS attacks-Slowloris", "DoS attacks-Hulk", "DoS attacks-SlowHTTPTest",
        "DDoS attacks-LOIC-HTTP", "DDOS attack-HOIC",
        "DDOS attack-LOIC-UDP", "Brute Force -Web", "Brute Force -XSS",
        "SQL Injection", "Infilteration", "Infiltration", "Bot",
    )
}

def resolve_columns(headers):
    mapping = {}
    accepted = {normalized(col): col for col in (*FEATURES, LABEL)}
    for actual in headers:
        key = normalized(actual)
        if key in accepted:
            canonical = accepted[key]
            if canonical in mapping:
                raise ValueError(f"Duplicate column for {canonical!r}")
            mapping[canonical] = actual
    missing = [col for col in (*FEATURES, LABEL) if col not in mapping]
    if missing:
        raise ValueError(f"Missing required CSE-CIC-IDS2018 columns: {missing}")
    return mapping
