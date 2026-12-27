import argparse
import sys
import unittest
from pathlib import Path

from .dataset import SEED, download
from .training import run_training

def main():
    parser = argparse.ArgumentParser(description="Sentinel AI offline ML pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    d = sub.add_parser("download", help="Fetch four official dataset CSVs")
    d.add_argument("--raw-dir", type=Path, default=Path("/data/raw"))
    t = sub.add_parser("train", help="Train both CPU models using separate capture days")
    t.add_argument("--raw-dir", type=Path, default=Path("/data/raw"))
    t.add_argument("--artifact-dir", type=Path, default=Path("/artifacts"))
    t.add_argument("--rows-per-file", type=int, default=100_000)
    t.add_argument("--seed", type=int, default=SEED)
    sub.add_parser("test", help="Run unit and synthetic fixture integration tests")
    args = parser.parse_args()
    if args.command == "download":
        download(args.raw_dir)
    elif args.command == "train":
        if not 1000 <= args.rows_per_file <= 250_000:
            parser.error("--rows-per-file must be between 1000 and 250000")
        run_training(args.raw_dir, args.artifact_dir, args.rows_per_file, args.seed)
    elif args.command == "test":
        directory = Path(__file__).resolve().parent.parent / "tests"
        suite = unittest.defaultTestLoader.discover(str(directory))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.wasSuccessful() else 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
