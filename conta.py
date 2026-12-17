"""Conta variabili (parametri inclusi) e funzioni dichiarate in file JS/TS.

Uso:
  Singolo file:  python conta.py FILE [-l] [-o OUTPUT.txt]
  Intera cartella: python conta.py CARTELLA [-l] [-o OUTPUT.txt]

Installazione: pip install tree-sitter tree-sitter-javascript tree-sitter-typescript
"""
import argparse
import sys
from collections import Counter
from pathlib import Path

import tree_sitter_javascript as js
import tree_sitter_typescript as ts
from tree_sitter import Language, Parser

TS = (ts.language_typescript, ts.language_tsx)
GRAMMARS = {".js": (js.language, *TS), ".jsx": (js.language, *TS),   # TS legge anche Flow
            ".ts": TS, ".tsx": TS}
IDENTIFIERS = {"identifier", "shorthand_property_identifier", "shorthand_property_identifier_pattern"}
PROPERTIES = {"property_identifier", "private_property_identifier"}    # es. this.metodo
FUNCTIONS = {"function_declaration", "generator_function_declaration", "method_definition"}
FUNCTION_VALUES = {"arrow_function", "function_expression", "generator_function"}
# nei pattern, il campo che contiene il nome dichiarato
NAME_FIELD = {"assignment_pattern": "left", "object_assignment_pattern": "left", "pair_pattern": "value",
              "required_parameter": "pattern", "optional_parameter": "pattern"}


def walk(node):
    """Il nodo e tutti i suoi discendenti."""
    yield node
    for child in node.children:
        yield from walk(child)


def names(node):
    """I nomi dichiarati da un pattern: x -> [x], {a, b: c} -> [a, c]."""
    if node is None:
        return []
    if node.type in IDENTIFIERS | PROPERTIES:
        return [node.text.decode()]
    if node.type in NAME_FIELD:
        return names(node.child_by_field_name(NAME_FIELD[node.type]))
    if node.type in ("object_pattern", "array_pattern", "rest_pattern"):
        return [name for child in node.named_children for name in names(child)]
    return []


def declared(nodes):
    """I nomi distinti di (variabili, funzioni) dichiarate."""
    variables, functions = set(), set()
    for node in nodes:
        field = node.child_by_field_name
        if node.type in ("variable_declarator", "field_definition", "public_field_definition"):
            name = field("name") or field("property")
            value = field("value")
            if value is not None and value.type in FUNCTION_VALUES:    # const f = () => {}
                functions.update(names(name))
            elif node.type == "variable_declarator":
                variables.update(names(name))
        elif node.type in FUNCTIONS:
            functions.update(names(field("name")))
        elif node.type == "formal_parameters" and node.parent.child_by_field_name("body"):
            for parameter in node.named_children:
                variables.update(names(parameter))
        elif node.type in ("arrow_function", "catch_clause"):          # x => x, catch (e)
            variables.update(names(field("parameter")))
        elif node.type == "for_in_statement" and field("kind"):        # for (const x of y)
            variables.update(names(field("left")))
    return variables, functions


def occurrences(nodes, types):
    """Quante volte compare ogni nome nei nodi dei tipi indicati."""
    return Counter(node.text.decode() for node in nodes if node.type in types)


def errors(tree):
    return sum(node.type == "ERROR" or node.is_missing for node in walk(tree.root_node))


def analyze_file(file_path: Path, lista: bool = False) -> list[str]:
    """Analizza un singolo file JS/TS e restituisce le righe del report."""
    grammars = GRAMMARS.get(file_path.suffix.lower())
    if grammars is None:
        return [f"Estensione non supportata: {file_path} (usa {' '.join(GRAMMARS)})"]

    try:
        src = file_path.read_bytes()
    except Exception as e:
        return [f"Errore lettura file: {e}"]

    tree = min((Parser(Language(g())).parse(src) for g in grammars), key=errors)  # grammatica migliore
    lines = []
    if tree.root_node.has_error:
        lines.append("attenzione: errori di sintassi, il conteggio può essere impreciso")

    nodes = list(walk(tree.root_node))
    variables, functions = declared(nodes)
    identifiers = occurrences(nodes, IDENTIFIERS)
    anywhere = occurrences(nodes, IDENTIFIERS | PROPERTIES)

    for title, group, counts in (("Variabili", variables, identifiers), ("Funzioni", functions, anywhere)):
        lines.append(f"{title}: {len(group)} distinte, {sum(counts[n] for n in group)} totali")
        if lista:
            for name in sorted(group, key=lambda n: (-counts[n], n)):
                lines.append(f"  {name} ({counts[name]})")

    return lines


def main():
    parser = argparse.ArgumentParser(description="Conta variabili e funzioni in file JS/TS o in un'intera cartella.")
    parser.add_argument("percorso", type=Path, help="File JS/TS oppure cartella da esplorare (es. data)")
    parser.add_argument("-l", "--lista", action="store_true", help="mostra quali sono")
    parser.add_argument("-o", "--output", type=Path, help="file .txt di output (default: report_js.txt se si passa una cartella)")
    args = parser.parse_args()

    if not args.percorso.exists():
        sys.exit(f"Percorso non trovato: {args.percorso}")

    lines = []

    if args.percorso.is_dir():
        files = sorted(
            f for f in args.percorso.rglob("*")
            if f.is_file() and f.suffix.lower() in GRAMMARS
        )
        if not files:
            sys.exit(f"Nessun file JS/TS trovato in: {args.percorso}")

        for file_path in files:
            # Mostra il percorso relativo rispetto alla cartella radice per evitare ambiguità in sottocartelle
            rel_path = file_path.relative_to(args.percorso)
            lines.append(f"=== {rel_path} ===")
            lines.extend(analyze_file(file_path, args.lista))
            lines.append("")

        output_file = args.output if args.output else Path("report_js.txt")
    else:
        if args.percorso.suffix.lower() not in GRAMMARS:
            sys.exit(f"estensione non supportata (usa {' '.join(GRAMMARS)})")
        lines.extend(analyze_file(args.percorso, args.lista))
        output_file = args.output

    report_text = "\n".join(lines)

    if output_file:
        output_file.write_text(report_text, encoding="utf-8")
        print(f"Report salvato in: {output_file}")
    else:
        print(report_text)


if __name__ == "__main__":
    main()