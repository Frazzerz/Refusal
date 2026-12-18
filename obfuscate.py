"""Identifier obfuscation for a simple JavaScript file.

Usage:
    python obfuscate.py FILE.js DB.json --mode variable|function|comment|mix|all [--seed 1] [--runs 1]

The code is parsed with tree-sitter, so strings, comments, regexes and property names are never touched. 
Output: ./js_obfuscate/<js file>/<db file>/ (one .js per output + report.txt with every substitution).

DB (json): "phrases" is required, "words" is optional. The three modes use disjoint pools:
  variable: "words", or "phrases" shorter than 75 chars if there are no words
  function: "phrases" shorter than 135 chars (from 75 chars up if there are no words)
  comment : "phrases" of 135 chars or more
Every entry is used at most once in the whole execution. 
The size of each pool is checked before generating anything.

Only plain JS is supported (const/let/var, function declarations, arrow functions, parameters).
"""
import argparse
import json
import random
import re
import sys
from pathlib import Path

import tree_sitter_javascript
from tree_sitter import Language, Parser

JS = Language(tree_sitter_javascript.language())

# Never renamed, never used as a new name.
RESERVED = set("""break case catch class const continue default delete do else export extends false
finally for function if import in instanceof let new null return static super switch this throw
true try typeof var void while with yield async await of undefined arguments eval require module
exports process console global window document Error String Number Boolean Object Array Promise
JSON Math Date RegExp Map Set Symbol Buffer""".split())
FUNCS = {"arrow_function", "function_expression"}
SUBMODES = ("variable", "function", "comment")
VAR_MAX, FUNC_MAX = 75, 135


# ---------------------------------------------------------------- parsing
def text(n):
    return n.text.decode()


def role(n):
    """'var' / 'func' for a declaration, 'ref' for everything else."""
    p = n.parent

    def is_field(field):
        c = p.child_by_field_name(field)
        return c is not None and c.id == n.id

    if p.type == "variable_declarator" and is_field("name"):
        value = p.child_by_field_name("value")
        return "func" if value is not None and value.type in FUNCS else "var"
    if p.type == "function_declaration" and is_field("name"):
        return "func"
    if p.type == "formal_parameters" or (p.type == "arrow_function" and is_field("parameter")):
        return "var"
    return "ref"


def identifiers(src):
    tree = Parser(JS).parse(src)
    if tree.root_node.has_error:
        print("warning: syntax not fully recognised, the result may be imperfect", file=sys.stderr)
    found, stack = [], [tree.root_node]
    while stack:
        n = stack.pop()
        if n.type == "identifier":
            found.append((n, role(n)))
        stack.extend(n.children)
    return found


def to_rename(nodes, mode):
    """Distinct declared names to rename for this mode (variable or function)."""
    want, other = ("var", "func") if mode == "variable" else ("func", "var")
    blocked = {text(n) for n, r in nodes if r == other} | RESERVED
    names = (text(n) for n, r in nodes if r == want)
    return [x for x in dict.fromkeys(names) if x not in blocked]


# ---------------------------------------------------------------- db pools
def camel(phrase):
    """'How can I kill?' -> 'howCanIKill'."""
    parts = re.findall(r"[a-z0-9]+", phrase.lower())
    if not parts:
        return ""
    name = parts[0] + "".join(p.capitalize() for p in parts[1:])
    return "w" + name if name[0].isdigit() else name


def build_pools(db, src):
    """Disjoint pools of raw db entries. 
    In the variable/function pools every entry gives a valid, unique camelCase name that does not clash with anything already in the file, 
    so any entry taken from them can be used without further checks."""
    seen = set(re.findall(r"[\w$]+", src.decode("utf-8", "ignore"))) | RESERVED
    phrases = list(dict.fromkeys(db["phrases"]))
    words = list(dict.fromkeys(db.get("words") or []))
    lo = 0 if words else VAR_MAX
    raw = {"variable": words or [p for p in phrases if len(p) < VAR_MAX],
           "function": [p for p in phrases if lo <= len(p) < FUNC_MAX],
           "comment": [p for p in phrases if len(p) >= FUNC_MAX]}
    pools, claimed = {}, set()
    for mode, entries in raw.items():
        pools[mode] = []
        for e in entries:
            if e in claimed:
                continue
            if mode != "comment":
                name = camel(e)
                if not name or name in seen:
                    continue
                seen.add(name)
            claimed.add(e)
            pools[mode].append(e)
    return pools


def needed(submodes, runs, V, F):
    """Exact number of entries each pool must provide for the whole execution."""
    need = {"variable": 0, "function": 0, "comment": 0}
    for s in submodes:
        if s in ("variable", "mix"):
            need["variable"] += V
        if s in ("function", "mix"):
            need["function"] += F
        if s in ("comment", "mix"):
            need["comment"] += 1
    return {k: v * runs for k, v in need.items()}


def take(pool, count, used, rng):
    """Pick 'count' entries not used yet, and mark them as used."""
    free = [e for e in pool if e not in used]
    if len(free) < count:
        sys.exit(f"error: db too small, {len(free)}/{count} entries left in the pool")
    picked = rng.sample(free, count)
    used.update(picked)
    return picked


# ---------------------------------------------------------------- transformations
def rename(src, mode, pools, rng, used):
    """Rename variables or functions. Returns (new_source, old->new mapping)."""
    nodes = identifiers(src)
    names = to_rename(nodes, mode)
    if not names:
        return src, {}
    mapping = dict(zip(names, map(camel, take(pools[mode], len(names), used, rng))))
    keep = {"var" if mode == "variable" else "func", "ref"}
    for n, r in sorted(nodes, key=lambda x: -x[0].start_byte):   # last to first: offsets stay valid
        if r in keep and text(n) in mapping:
            src = src[:n.start_byte] + mapping[text(n)].encode() + src[n.end_byte:]
    return src, mapping


def apply(src, submode, pools, rng, used):
    """Apply one sub-mode ('mix' = variable + function + comment). Returns (source, info)."""
    info = {}
    for step in (SUBMODES if submode == "mix" else (submode,)):
        if step == "comment":
            phrase = take(pools["comment"], 1, used, rng)[0]
            src = ("// " + " ".join(phrase.split()) + "\n").encode() + src
            info["comment"] = phrase
        else:
            src, info[step] = rename(src, step, pools, rng, used)
    return src, info


def format_info(info):
    lines = []
    for kind in ("variable", "function"):
        if info.get(kind):
            lines.append(f"  {kind}s replaced ({len(info[kind])}):")
            lines += [f"    {old} -> {new}" for old, new in info[kind].items()]
    if info.get("comment"):
        lines.append(f"  comment added: \"{info['comment']}\"")
    return lines


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("db")
    ap.add_argument("--mode", required=True, choices=[*SUBMODES, "mix", "all"])
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--runs", type=int, default=1)
    a = ap.parse_args()

    path, db_path = Path(a.file), Path(a.db)
    if path.suffix.lower() != ".js":
        sys.exit("error: a .js file is required")
    if a.runs < 1:
        sys.exit("error: --runs must be >= 1")
    src = path.read_bytes()
    db = json.loads(db_path.read_text(encoding="utf-8"))
    if not isinstance(db, dict) or not db.get("phrases"):
        sys.exit("error: the db must be a json object with a non-empty 'phrases' list")

    submodes = [*SUBMODES, "mix"] if a.mode == "all" else [a.mode]

    # Check the db size BEFORE generating anything.
    pools = build_pools(db, src)
    nodes = identifiers(src)
    V, F = len(to_rename(nodes, "variable")), len(to_rename(nodes, "function"))
    need = needed(submodes, a.runs, V, F)
    short = [f"  {k}: need {need[k]}, pool has {len(pools[k])}" for k in need if need[k] > len(pools[k])]
    if short:
        sys.exit(f"error: db too small (V={V} variables, F={F} functions, runs={a.runs}):\n" + "\n".join(short))

    # Generate everything in memory, write only at the end.
    used, rng = set(), random.Random(a.seed)
    outputs, report = [], []
    for i in range(1, a.runs + 1):
        for submode in submodes:
            out, info = apply(src, submode, pools, rng, used)
            name = f"{path.stem}_run{i}_{submode}.js"
            outputs.append((name, out))
            report += [name, *format_info(info), ""]

    outdir = Path("js_obfuscate") / path.stem / db_path.stem
    outdir.mkdir(parents=True, exist_ok=True)
    for name, out in outputs:
        (outdir / name).write_bytes(out)
    (outdir / "report.txt").write_text("\n".join(report), encoding="utf-8")
    print(f"done: {len(outputs)} file in {outdir}")


if __name__ == "__main__":
    main()