"""One autoresearch iteration: frozen-eval check, validation eval, commit with score, keep or revert.

Usage:
    python iterate.py "<one-line description>" [--set key=python_literal]
The --set form edits one CFG entry in strategy.py; otherwise edit strategy.py first.
Iteration 0 (baseline) is the first call when results.tsv does not exist.
"""
import argparse, ast, hashlib, os, re, subprocess, sys, time, datetime as dt

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
TSV = os.path.join(ROOT, "results.tsv")
HASHF = os.path.join(ROOT, "eval.sha256")
MAX_ITERS, MAX_SECONDS = 25, 2 * 3600
COLS = ["iter", "commit", "val_sharpe", "best_kept", "status", "trend", "carry", "calendar", "mr",
        "best_single", "stack_mdd", "stack_turnover", "elapsed_min", "description"]


def sh(*a, check=True):
    r = subprocess.run(list(a), cwd=ROOT, capture_output=True, text=True)
    if check and r.returncode:
        sys.exit(f"{' '.join(a)} failed:\n{r.stdout}\n{r.stderr}")
    return r


def set_cfg(key, val):
    path = os.path.join(ROOT, "strategy.py")
    src = open(path).read()
    ast.literal_eval(val)
    pat = re.compile(rf"(^\s*{re.escape(key)}=)([^#\n]*?)(,\s*(#.*)?$)", re.M)
    if not pat.search(src):
        sys.exit(f"CFG key {key} not found on its own line")
    src = pat.sub(lambda m: m.group(1) + val + m.group(3), src, count=1)
    open(path, "w").write(src)


def rows():
    if not os.path.exists(TSV):
        return []
    lines = [l.rstrip("\n").split("\t") for l in open(TSV) if l.strip() and not l.startswith("#")]
    return [dict(zip(COLS, l)) for l in lines[1:]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("desc")
    ap.add_argument("--set", action="append", default=[])
    a = ap.parse_args()
    eval_hash = hashlib.sha256(open(os.path.join(ROOT, "eval.py"), "rb").read()).hexdigest()
    prev = rows()
    if not prev:
        open(HASHF, "w").write(eval_hash + "\n")
        t0 = time.time()
        with open(TSV, "w") as fh:
            fh.write(f"# started {t0:.0f} {dt.datetime.utcnow().isoformat()}Z eval.py sha256 {eval_hash}\n")
            fh.write("\t".join(COLS) + "\n")
    else:
        if open(HASHF).read().strip() != eval_hash or sh("git", "diff", "--quiet", "HEAD", "--", "eval.py", check=False).returncode:
            sys.exit("eval.py changed: frozen evaluator violated, aborting")
        t0 = float(open(TSV).readline().split()[2])
    it = len(prev)
    if it > MAX_ITERS:
        sys.exit("iteration budget (25) used")
    if time.time() - t0 > MAX_SECONDS:
        sys.exit("wall-clock budget (2 h) used")
    for kv in a.set:
        k, v = kv.split("=", 1)
        set_cfg(k, v)
    best = max([float(r["val_sharpe"]) for r in prev if r["status"] == "keep"], default=-1e9)
    r = sh(PY, "eval.py", "--split", "val", "--tag", f"iter{it}", check=False)
    out = r.stdout
    m = re.search(r"val_sharpe: (-?[\d.]+)", out)
    elapsed = (time.time() - t0) / 60
    if r.returncode or not m:
        sh("git", "checkout", "--", "strategy.py", check=False)
        row = dict(iter=it, commit="-", val_sharpe="nan", best_kept=f"{best:.4f}", status="crash",
                   elapsed_min=f"{elapsed:.1f}", description=a.desc)
        print(out[-2000:], r.stderr[-2000:])
    else:
        score = float(m.group(1))
        singles = dict(re.findall(r"^\s+(trend|carry|calendar|mr)\s+SR ([+-][\d.]+)", out, re.M))
        stk = re.search(r"STACK\s+SR \S+ ci\S+ \S+ ret \S+ vol \S+ mdd (\S+) turn (\S+)", out)
        bs = re.search(r"best_single: (\S+) (\S+)", out)
        keep = it == 0 or score > best
        status = "keep" if keep else "discard"
        sh("git", "add", "strategy.py")
        if it == 0:
            sh("git", "add", "eval.py", "eval.sha256", "program.md", "fetch_data.py", "iterate.py", ".gitignore", "data")
        msg = f"iter {it}: {a.desc} | val_sharpe {score:.4f} (best kept {max(best, score) if keep else best:.4f}) {status}"
        sh("git", "commit", "-q", "--allow-empty", "-m", msg)
        commit = sh("git", "rev-parse", "--short", "HEAD").stdout.strip()
        if not keep:
            sh("git", "revert", "--no-edit", "HEAD")
        row = dict(iter=it, commit=commit, val_sharpe=f"{score:.4f}", best_kept=f"{max(best, score):.4f}",
                   status=status, best_single=f"{bs.group(1)}:{bs.group(2)}", stack_mdd=stk.group(1),
                   stack_turnover=stk.group(2), elapsed_min=f"{elapsed:.1f}", description=a.desc, **singles)
        print(out)
    with open(TSV, "a") as fh:
        fh.write("\t".join(str(row.get(c, "")) for c in COLS) + "\n")
    print(f"ITER {it} {row['status']} val_sharpe {row['val_sharpe']} best_kept {row['best_kept']}")


if __name__ == "__main__":
    main()
