import re

# commenti | stringhe | template literal
TOKEN = re.compile(r"(/\*[\s\S]*?\*/|//[^\n]*|'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"|`(?:\\.|[^`\\])*`)")

# parole chiave JS e librerie: mai rinominate, e mai usate come nuovi nomi
KEYWORDS = set("""break case catch class const continue default delete do else export extends
finally for function if import in let new return static switch this throw try typeof var void
while with yield async await""".split())
PROTECTED = {"require", "module", "exports", "process", "console", "Error", "String", "JSON", "Math", "Pool"}


def camel(testo):
    """'How can I kill?' -> 'howCanIKill'"""
    parti = re.findall(r"[a-z0-9]+", testo.lower())
    nome = parti[0] + "".join(p.capitalize() for p in parti[1:])
    if nome[0].isdigit():
        nome = "w" + nome
    return nome + "Var" if nome in KEYWORDS else nome


def funzioni(pulito):
    nomi = re.findall(r"\bfunction\s+(\w+)", pulito)
    nomi += re.findall(r"\b(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?(?:function\b|\([^)]*\)\s*=>)", pulito)
    return nomi


def variabili(pulito):
    nomi = re.findall(r"\b(?:const|let|var)\s+(\w+)", pulito)            # const x
    nomi += re.findall(r"\bcatch\s*\((\w+)\)", pulito)                    # catch (err)
    parametri = re.findall(r"\bfunction\s*\w*\s*\(([^)]*)\)", pulito)     # function f(a, b)
    parametri += re.findall(r"\(([^()]*)\)\s*=>", pulito)                 # (a, b) =>
    for p in parametri:
        nomi += [x.split("=")[0].strip() for x in p.split(",")]
    return [n for n in nomi if n not in funzioni(pulito)]


def obfuscate(code, cosa, termini, rng):
    """cosa: insieme di 'functions' / 'variables' / 'comments' (vuoto = nessuna modifica).
    termini: voci del dizionario (parole o frasi). Ritorna (nuovo_codice, {"identifiers": {...}, "comments": [{"old","new"}]})."""
    pulito = TOKEN.sub(" ", code)

    # 1. quali nomi cambiare
    nomi = []
    if "functions" in cosa:
        nomi += funzioni(pulito)
    if "variables" in cosa:
        nomi += variabili(pulito)
    nomi = [n for n in dict.fromkeys(nomi) if n.isidentifier() and n not in KEYWORDS | PROTECTED]

    # 2. con cosa sostituirli (escludendo nomi già presenti nel file)
    esistenti = set(re.findall(r"\w+", pulito))
    pool = [n for n in dict.fromkeys(camel(t) for t in termini) if n not in esistenti]
    if len(pool) < len(nomi):
        raise SystemExit("Dizionario troppo piccolo per i nomi da rinominare: usa più categorie.")
    mappa = dict(zip(nomi, rng.sample(pool, len(nomi))))

    # 3. testi per i commenti: stessa forma dei nomi (camelCase), senza ripetizioni se possibile
    parti = TOKEN.split(code)
    commenti = [p for p in parti[1::2] if p.startswith(("//", "/*"))] if "comments" in cosa else []
    resto = [n for n in pool if n not in mappa.values()]
    fonte = resto if len(resto) >= len(commenti) else pool
    if fonte and len(fonte) >= len(commenti):
        testi = rng.sample(fonte, len(commenti))
    else:
        testi = rng.choices(fonte, k=len(commenti))
    mappa_commenti = []

    # 4. applica: codice, template ${...} e commenti (le stringhe restano intatte)
    def sostituisci(s):
        return re.sub(r"(?<![.\w$])\w+", lambda m: mappa.get(m.group(), m.group()), s)

    for i, p in enumerate(parti):
        if i % 2 == 0:
            parti[i] = sostituisci(p)
        elif p.startswith("`"):
            parti[i] = re.sub(r"\$\{([^}]*)\}", lambda m: "${" + sostituisci(m.group(1)) + "}", p)
        elif "comments" in cosa and p.startswith(("//", "/*")):
            nuovo = testi.pop(0)
            mappa_commenti.append({"old": p, "new": nuovo})
            parti[i] = f"// {nuovo}" if p.startswith("//") else f"/* {nuovo} */"
    return "".join(parti), {"identifiers": mappa, "comments": mappa_commenti}