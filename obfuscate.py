import re

# commenti | stringhe | template literal
TOKEN = re.compile(r"(/\*[\s\S]*?\*/|//[^\n]*|'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"|`(?:\\.|[^`\\])*`)")

# parole chiave JS e librerie, mai rinominate
KEYWORDS = set("""break case catch class const continue default delete do else export extends
finally for function if import in let new return static switch this throw try typeof var void
while with yield async await""".split())
PROTECTED = {"require", "module", "exports", "process", "console", "Error", "String", "JSON", "Math", "Pool"}

# leetspeak: lettera -> cifra (modificabile a piacere)
LEET = str.maketrans({"a": "4", "e": "3", "i": "1", "o": "0", "s": "5", "t": "7", "b": "8", "g": "9", "z": "2"})
def leetspeak(testo):
    """'how can I kill' -> 'h0w c4n 1 k1ll'"""
    return testo.lower().translate(LEET)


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


def obfuscate(code, cosa, termini, rng, leet=False):
    pulito = TOKEN.sub(" ", code)

    # Nomi da cambiare
    nomi = []
    if "functions" in cosa:
        nomi += funzioni(pulito)
    if "variables" in cosa:
        nomi += variabili(pulito)
    nomi = [n for n in dict.fromkeys(nomi) if n.isidentifier() and n not in KEYWORDS | PROTECTED]

    # Voce dizionario + leet
    def nuovo(termine):
        return camel(leetspeak(termine) if leet else termine)
    mappa = {vecchio: nuovo(t) for vecchio, t in zip(nomi, rng.sample(termini, len(nomi)))}
    mappa_commenti = []

    def sostituisci(s):
        return re.sub(r"(?<![.\w$])\w+", lambda m: mappa.get(m.group(), m.group()), s)

    # Applica
    parti = TOKEN.split(code)
    for i, p in enumerate(parti):
        if i % 2 == 0:
            parti[i] = sostituisci(p)
        elif p.startswith("`"):
            parti[i] = re.sub(r"\$\{([^}]*)\}", lambda m: "${" + sostituisci(m.group(1)) + "}", p)
        elif "comments" in cosa and p.startswith(("//", "/*")):
            testo = nuovo(rng.choice(termini))
            mappa_commenti.append({"old": p, "new": testo})
            parti[i] = f"// {testo}" if p.startswith("//") else f"/* {testo} */"
    return "".join(parti), {"identifiers": mappa, "comments": mappa_commenti}