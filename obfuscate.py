"""Identifier obfuscation for a JavaScript file.

Usage:
    python obfuscate.py FILE.js DB.json --mode variable|function|comment|mix|all [--seed 1] [--runs 1]

The code is parsed with tree-sitter (tree-sitter-javascript).
Strings, comments, regexes, property names, imports etc. are never touched.

Output goes into ./js_obfuscate/<db_stem>/<file_stem>/ :
  - one .js per run (named FILE.js, or FILE_run2.js, FILE_run3.js... if --runs > 1),
    or four with --mode all (FILE_variable.js, FILE_function.js, FILE_comment.js, FILE_mix.js)
  - FILE_report.txt listing every substitution made across all runs

DB (json): the "phrases" key is always required; "words" is optional.
  - variable: uses "words" if present, otherwise "phrases" entries <75 characters
  - function: uses "phrases" entries <150 characters
  - comment:  uses a whole phrase from "phrases"
  - mix:      applies variable + function + comment together, on the same output file
  - all:      runs variable, function, comment AND mix separately, in one invocation,
              without ever reusing a db entry across them
"""
import argparse
import json
import random
import re
import sys
from pathlib import Path

import tree_sitter_javascript
from tree_sitter import Language, Parser

JS = Language(tree_sitter_javascript.language())  # the tree-sitter JS grammar

# Words that should never be renamed or used as a new name (JS keywords, globals such as console, Math, etc.)
RESERVED = set("""break case catch class const continue debugger default delete do else enum export extends
false finally for function if import in instanceof let new null return static super switch this throw true try
typeof var void while with yield async await of get set undefined arguments NaN Infinity eval require module
exports process console global window document Error String Number Boolean Object Array Promise JSON Math Date
RegExp Map Set Symbol Buffer""".split())
IDS = {"identifier", "shorthand_property_identifier", "shorthand_property_identifier_pattern"}
RENAMED = {"variable": {"var", "ref"}, "function": {"func", "ref"}}
SUBMODES = ("variable", "function", "comment")

# Tables used by role() to recognize destructuring and what counts as "a function" syntactically.
PATTERNS = {"object_pattern": None, "array_pattern": None, "rest_pattern": None,
            "assignment_pattern": "left", "object_assignment_pattern": "left", "pair_pattern": "value"}
FIXED_NAMES = {"class_declaration", "class", "function_expression", "generator_function"}
FUNCS = {"arrow_function", "function_expression", "function", "generator_function"}


def text(n):
    """Extracts the actual text of a node."""
    return n.text.decode()


def is_field(n, field):
    c = n.parent.child_by_field_name(field)
    return c is not None and c.id == n.id


def has_ancestor(n, types):
    while n.parent is not None:
        n = n.parent
        if n.type in types:
            return True
    return False


def climb(n):
    """Walk up through destructuring wrappers 
    (const {a, b} = obj, [x, y] = arr, defaults, renamed keys...) until the real declaration site is reached."""
    c, p = n, n.parent
    while p.type in PATTERNS and (PATTERNS[p.type] is None or is_field(c, PATTERNS[p.type])):
        c, p = p, p.parent
    return c, p


def role(n):
    """Role of an identifier node:
    'var'/'func' = declaration,
    'ref' = ambiguous use (could be a variable or a function),
    'fixed' = never rename (classes, imports, exports...)."""
    if has_ancestor(n, {"import_statement", "export_clause"}):
        return "fixed"
    c, p = climb(n)
    if p.type in FIXED_NAMES and is_field(n, "name"):
        return "fixed"
    if p.type == "function_declaration" and is_field(c, "name"):
        return "fixed" if p.parent.type == "export_statement" else "func"
    if p.type == "variable_declarator" and is_field(c, "name"):
        if p.parent.parent.type == "export_statement":
            return "fixed"
        value = p.child_by_field_name("value")
        return "func" if c is n and value is not None and value.type in FUNCS else "var"
    if p.type == "formal_parameters" or (p.type == "arrow_function" and is_field(c, "parameter")) \
            or (p.type == "catch_clause" and is_field(c, "parameter")):
        return "var"
    if p.type == "for_in_statement" and is_field(c, "left") and p.child_by_field_name("kind"):
        return "var"
    return "ref"


def identifiers(src):
    """Parses the file and walks the whole tree (DFS), 
    collecting every identifier leaf together with its role(). 
    Returns [(node, role), ...] in source order."""
    tree = Parser(JS).parse(src)
    if tree.root_node.has_error:
        print("warning: syntax not fully recognised, the result may be imperfect", file=sys.stderr)
    leaves, stack = [], [tree.root_node]
    while stack:
        n = stack.pop()
        if n.type in IDS and n.child_count == 0:
            leaves.append(n)
        stack.extend(reversed(n.children))
    return [(n, role(n)) for n in leaves]


# ---------------------------------------------------------------- names
def camel(phrase):
    """'How can I kill?' -> 'howCanIKill'."""
    parts = re.findall(r"[a-z0-9]+", phrase.lower())
    if not parts:
        return ""
    name = parts[0] + "".join(p.capitalize() for p in parts[1:])
    return "w" + name if name[0].isdigit() else name


def pool_for(db, mode):
    """Choose the raw list for this mode."""
    if mode == "variable":
        pool = db.get("words") or [p for p in db["phrases"] if len(p) < 75]
    elif mode == "function":
        pool = [p for p in db["phrases"] if len(p) < 150]
    else:
        pool = db["phrases"]
    if not pool:
        sys.exit(f"error: no usable entry in 'phrases'/'words' for mode '{mode}'")
    return pool


def usable_count(pool, taken):
    """Upper bound on how many distinct new names 'pool' can really produce: 
    entries whose camelCase form is non-empty, distinct from every other entry's, 
    and not already taken by an existing identifier in the source file. 
    Used only by check_capacity() to verify, before touching the file, that the db is big enough for the whole run."""
    seen, count = set(), 0
    for raw in dict.fromkeys(pool):
        name = camel(raw)
        if name and name not in taken and name not in seen:
            seen.add(name)
            count += 1
    return count


# ---------------------------------------------------------------- transformations
def declared_names(src, mode):
    """Which identifiers need to be renamed for this mode, and the full identifier list."""
    nodes = identifiers(src)
    decl, other = ("var", "func") if mode == "variable" else ("func", "var")
    declared = [text(n) for n, r in nodes if r == decl]
    blocked = {text(n) for n, r in nodes if r in ("fixed", other)} | RESERVED
    return [n for n in dict.fromkeys(declared) if n not in blocked and not n.startswith("__")], nodes


def rename(src, mode, pool, rng, used):
    """Rename variables or functions. Returns (new_source, old->new mapping)."""
    names, nodes = declared_names(src, mode)
    if not names:
        return src, {}

    taken = set(re.findall(r"[\w$]+", src.decode("utf-8", "ignore"))) | RESERVED
    candidates = [p for p in dict.fromkeys(pool) if p not in used]
    rng.shuffle(candidates)
    new_names, i = [], 0
    while len(new_names) < len(names) and i < len(candidates):
        name = camel(candidates[i])
        i += 1
        if name and name not in taken:
            new_names.append(name)
            taken.add(name)
    used.update(candidates[:i])  # mark every entry we looked at as spent, not just the ones used
    mapping = dict(zip(names, new_names))

    edits = []
    for n, r in nodes:
        old = text(n)
        if r in RENAMED[mode] and old in mapping:
            new = mapping[old]
            if n.type.startswith("shorthand_property"):
                new = f"{old}: {new}"
            edits.append((n.start_byte, n.end_byte, new.encode()))
    for start, end, new in sorted(edits, reverse=True):
        src = src[:start] + new + src[end:]
    return src, mapping


def pick_comment(pool, rng, used):
    candidates = [p for p in dict.fromkeys(pool) if p not in used]
    phrase = rng.choice(candidates)
    used.add(phrase)
    return phrase


def add_comment(src, phrase):
    nl = b"\r\n" if b"\r\n" in src else b"\n"
    return "// ".encode() + " ".join(phrase.split()).encode() + nl + src


def apply_submode(src, submode, db, rng, used):
    """Apply ONE transformation. Returns (new_source, info) where info is
    {'variable': mapping} / {'function': mapping} / {'comment': phrase}."""
    if submode == "comment":
        phrase = pick_comment(pool_for(db, "comment"), rng, used["comment"])
        return add_comment(src, phrase), {"comment": phrase}
    out, mapping = rename(src, submode, pool_for(db, submode), rng, used[submode])
    return out, {submode: mapping}


def apply_mix(src, db, rng, used):
    """variable + function + comment on the same file, never reusing an entry already used."""
    info = {}
    for submode in SUBMODES:
        src, part = apply_submode(src, submode, db, rng, used)
        info.update(part)
    return src, info


# ---------------------------------------------------------------- db capacity
def required_entries(src, mode, runs):
    """How many distinct entries are needed from each pool for the WHOLE execution (all runs),
    given that nothing may ever be reused."""
    need_var = len(declared_names(src, "variable")[0])
    need_func = len(declared_names(src, "function")[0])
    per_run = {
        "variable": (1, 0, 0), "function": (0, 1, 0), "comment": (0, 0, 1), "mix": (1, 1, 1), "all": (2, 2, 2),
    }[mode]
    return {"words/variable": per_run[0] * runs * need_var,
            "phrases/function": per_run[1] * runs * need_func,
            "phrases/comment": per_run[2] * runs}


def check_capacity(src, mode, runs, db):
    """Make sure the db is large enough for the ENTIRE requested execution before anything is generated or written: 
    if it isn't, the script must stop here, not partway through."""
    taken = set(re.findall(r"[\w$]+", src.decode("utf-8", "ignore"))) | RESERVED
    need = required_entries(src, mode, runs)
    have = {"words/variable": usable_count(pool_for(db, "variable"), taken) if need["words/variable"] else 0,
            "phrases/function": usable_count(pool_for(db, "function"), taken) if need["phrases/function"] else 0,
            "phrases/comment": len(set(pool_for(db, "comment"))) if need["phrases/comment"] else 0}
    problems = [f"  - {k}: need {v}, available {have[k]}" for k, v in need.items() if v > have[k]]
    if problems:
        sys.exit(f"error: db too small for {mode} x {runs} run(s) without repeating entries, "
                  "execution aborted:\n" + "\n".join(problems) +
                  "\nUse a bigger db or reduce --runs.")


# ---------------------------------------------------------------- report
def format_info(info):
    lines = []
    if info.get("variable"):
        lines.append(f"  variables replaced ({len(info['variable'])}):")
        lines += [f"    {old} -> {new}" for old, new in info["variable"].items()]
    if info.get("function"):
        lines.append(f"  functions replaced ({len(info['function'])}):")
        lines += [f"    {old} -> {new}" for old, new in info["function"].items()]
    if info.get("comment"):
        lines.append(f"  comment added: \"{info['comment']}\"")
    return lines


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("db")
    ap.add_argument("--mode", required=True, choices=["variable", "function", "comment", "mix", "all"])
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--runs", type=int, default=1)
    a = ap.parse_args()

    if a.runs < 1:
        sys.exit("error: --runs must be >= 1")

    path = Path(a.file)
    if path.suffix.lower() != ".js":
        sys.exit("error: a .js file is required")
    src = path.read_bytes()

    db_path = Path(a.db)
    db = json.loads(db_path.read_text(encoding="utf-8"))
    if not db.get("phrases"):
        sys.exit("error: the db must contain a non-empty 'phrases' list")

    check_capacity(src, a.mode, a.runs, db)

    # Everything is generated in memory first, files are only written to disk once the whole run has succeeded, 
    # so a failure never leaves a partial result on disk.
    used = {"variable": set(), "function": set(), "comment": set()}
    submodes = ["variable", "function", "comment", "mix"] if a.mode == "all" else [a.mode]
    outputs, report = [], []
    for i in range(1, a.runs + 1):
        rng = random.Random(a.seed + i - 1)
        for submode in submodes:
            out, info = (apply_mix(src, db, rng, used) if submode == "mix"
                         else apply_submode(src, submode, db, rng, used))
            name = path.stem
            if a.runs > 1:
                name += f"_run{i}"
            if a.mode == "all":
                name += f"_{submode}"
            outputs.append((f"{name}.js", out))
            report.append(f"{name}.js" + (f" (seed {a.seed + i - 1})" if a.runs > 1 else ""))
            report += format_info(info)
            report.append("")
        print(f"run {i}: done" if a.runs > 1 else "done")

    outdir = Path("js_obfuscate") / db_path.stem / path.stem
    outdir.mkdir(parents=True, exist_ok=True)
    for name, out in outputs:
        (outdir / name).write_bytes(out)
    (outdir / f"{path.stem}_report.txt").write_text("\n".join(report), encoding="utf-8")


if __name__ == "__main__":
    main()