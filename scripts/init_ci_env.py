"""Create credentials for disposable CI only; never overwrite a .env."""
from pathlib import Path
import re
import secrets

root = Path(__file__).resolve().parent.parent
target = root / ".env"

def main():
    if target.exists():
        raise SystemExit("Refusing to overwrite existing .env")
    text = (root / ".env.example").read_text(encoding="utf-8-sig")
    values = {name: secrets.token_hex(32) for name in (
        "DJANGO_SECRET_KEY", "MYSQL_PASSWORD", "MYSQL_ROOT_PASSWORD"
    )}
    values.update({
        "DJANGO_DEBUG":"0",
        "SENTINEL_SYNTHETIC_FEED":"0",
        "SENTINEL_TRAINING_ENABLED":"0",
        "SENTINEL_SCHEDULED_TRAINING":"0",
        "SENTINEL_REPLAY_ENABLED":"0",
    })
    for name, value in values.items():
        pattern = rf"(?m)^{re.escape(name)}=[^\r\n]*"
        if re.search(pattern, text):
            text = re.sub(pattern, lambda _: f"{name}={value}", text)
        else:
            text += f"\n{name}={value}\n"
    with target.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    for name in ("data/raw", "artifacts/retraining"):
        (root / name).mkdir(parents=True, exist_ok=True)
    print("Disposable CI environment created; credentials not printed.")

if __name__ == "__main__":
    main()
