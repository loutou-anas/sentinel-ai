"""Guard staged files and reachable Git commit trees against unsafe artifacts.

This is a path/size check, not a complete secret detector.
"""
import argparse
from pathlib import PurePosixPath
import subprocess

MAX_SIZE=10*1024*1024
BLOCKED_SUFFIXES={".csv",".pcap",".pcapng",".joblib",".pkl",".pickle",".onnx",
                  ".h5",".pt",".pth",".sqlite3",".pem",".key",".pfx",".p12",".zip"}
BLOCKED_DIRS={"data","artifacts","node_modules","__pycache__",".venv","dist"}

def git(*args):
    return subprocess.check_output(["git",*args])

def violation(name, size):
    path=PurePosixPath(name)
    if not path.parts:
        return None
    basename=path.name.lower()
    if (basename==".env" or basename.startswith(".env.")) and basename!=".env.example":
        return "private environment file"
    if any(part.lower() in BLOCKED_DIRS for part in path.parts[:-1]):
        return "generated, dataset, or artifact directory"
    if path.suffix.lower() in BLOCKED_SUFFIXES:
        return "raw data, serialized model, archive, or key"
    if size>MAX_SIZE:
        return "file over 10 MiB"
    return None

def inspect_index():
    for record in git("ls-files","--stage","-z").split(b"\0"):
        if not record:
            continue
        meta,name=record.split(b"\t",1)
        mode,sha,stage=meta.split()
        if mode==b"160000":
            continue
        size=int(git("cat-file","-s",sha.decode("ascii")))
        yield name.decode("utf-8","surrogateescape"),size

def inspect_tree(commit):
    for record in git("ls-tree","-r","-l","-z",commit).split(b"\0"):
        if not record:
            continue
        meta,name=record.split(b"\t",1)
        _,kind,_,size=meta.split()
        if kind!=b"blob":
            continue
        yield name.decode("utf-8","surrogateescape"),int(size)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--history",action="store_true",help="also inspect every reachable commit")
    args=parser.parse_args()
    bad=set()
    def check(items):
        for name,size in items:
            reason=violation(name,size)
            if reason:
                bad.add((name,reason))
    check(inspect_index())
    if args.history:
        for commit in git("rev-list","--all").decode("ascii").splitlines():
            check(inspect_tree(commit))
    if bad:
        for name,reason in sorted(bad):
            print(f"BLOCKED: {name!r} ({reason})")
        raise SystemExit(1)
    print("Repository path/size guard passed. Review source content and history for secrets separately.")

if __name__=="__main__":
    main()
