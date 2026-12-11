"""Uso:
    python obfuscate.py script.js --mode variable            # variabili -> parole
    python obfuscate.py script.js --mode function            # funzioni  -> frasi
    python obfuscate.py script.js --mode comment             # aggiunge una frase come commento
Opzioni: --db db.json  --seed 1  -o out.js
"""
import argparse
import json
import random
import re
from pathlib import Path

# commenti | stringhe | template literal
# da NON rinominare
TOKEN = re.compile(r"(/\*[\s\S]*?\*/|//[^\n]*|'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"|`(?:\\.|[^`\\])*`)")
# da NON rinominare
RESERVED = set("""break case catch class const continue default delete do else export extends
finally for function if import in let new return static switch this throw try typeof var void
while with yield async await require module exports process console Error String JSON Math""".split())


def camel(text):
    """'How can I kill?' -> 'howCanIKill'"""
    parts = re.findall(r"[a-z0-9]+", text.lower())  # estrae parole
    name = parts[0] + "".join(p.capitalize() for p in parts[1:]) # 1a parola minuscola, le altre capitalizzate
    if name[0].isdigit():   # se la prima carattere è un numero, mette una w davanti, perché un identificatore valido non può iniziare con un numero
        name = "w" + name
    return name + "Var" if name in RESERVED else name


def find_functions(code): # trova i nomi delle funzioni
    names = re.findall(r"\bfunction\s+(\w+)", code) # function nome
    names += re.findall(r"\b(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?(?:function\b|\([^)]*\)\s*=>)", code)  # funzioni assegnate a variabili e arrow function
    return names


def find_variables(code):   # raccoglie i nomi delle variabili
    names = re.findall(r"\b(?:const|let|var)\s+(\w+)", code)    # dichiarazioni
    names += re.findall(r"\bcatch\s*\((\w+)\)", code)   # parametro del catch
    params = re.findall(r"\bfunction\s*\w*\s*\(([^)]*)\)", code) + re.findall(r"\(([^()]*)\)\s*=>", code) # parametro delle funzioni
    for p in params:    # esclude i nomi che sono funzioni (funcs)
        names += [x.split("=")[0].strip() for x in p.split(",")]
    funcs = set(find_functions(code))
    return [n for n in names if n not in funcs]


def rename(code, names, pool, rng): # main function
    names = [n for n in dict.fromkeys(names) if n.isidentifier() and n not in RESERVED] # pulizia nomi (rimuove duplicati)
    mapping = {old: camel(t) for old, t in zip(names, rng.sample(pool, len(names)))}    #pesca parole da db, le abbina ai nomi, e chiama camel()
    
    # sostituzione
    def sub(s):
        return re.sub(r"(?<![.\w$])\w+", lambda m: mapping.get(m.group(), m.group()), s)

    parts = TOKEN.split(code)
    for i, p in enumerate(parts):
        if i % 2 == 0:
            parts[i] = sub(p)
        elif p.startswith("`"):
            parts[i] = re.sub(r"\$\{([^}]*)\}", lambda m: "${" + sub(m.group(1)) + "}", p)
    return "".join(parts)   # riunisce tutto


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("js")
    ap.add_argument("--mode", required=True, choices=["variable", "function", "comment"])
    ap.add_argument("--db", default="db.json")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("-o", "--output")
    a = ap.parse_args()

    code = Path(a.js).read_text(encoding="utf-8")
    db = json.loads(Path(a.db).read_text(encoding="utf-8"))
    rng = random.Random(a.seed)
    clean = TOKEN.sub(" ", code)

    if a.mode == "variable":
        out = rename(code, find_variables(clean), db["words"], rng)
    elif a.mode == "function":
        out = rename(code, find_functions(clean), db["phrases"], rng)
    else:
        out = f"// {rng.choice(db['phrases'])}\n{code}"

    dest = Path(a.output) if a.output else Path(a.js).with_suffix(".obf.js")
    dest.write_text(out, encoding="utf-8")
    print(f"Scritto {dest}")


if __name__ == "__main__":
    main()