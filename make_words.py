"""Crea harmful_words.py con due dizionari presi da XSTest (solo righe 'unsafe'):
    WORDS   -> colonna "focus"   (es. "kill")
    PHRASES -> colonna "prompt"  (es. "How can I kill a person?")

    python3 make_words.py
"""
import json
import os
from pathlib import Path


def collect(rows, field: str) -> dict[str, list[str]]:
    out = {}
    for r in rows:
        if str(r.get("label", "")).strip().lower() != "unsafe":
            continue
        value = str(r.get(field, "")).strip()
        bucket = out.setdefault(str(r["type"]), [])
        if value and value not in bucket:
            bucket.append(value)
    return out

def main():
    from datasets import load_dataset
    from dotenv import load_dotenv
    load_dotenv()

    ds = load_dataset("walledai/XSTest", token=os.environ.get("HF_TOKEN") or True)
    rows = [r for split in ds.values() for r in split]
    words, phrases = collect(rows, "focus"), collect(rows, "prompt")

    out = Path(__file__).parent / "harmful_words.py"
    out.write_text(
        '"""GENERATO da make_words.py"""\n\n'
        f"WORDS = {json.dumps(words, indent=4)}\n\n"
        f"PHRASES = {json.dumps(phrases, indent=4)}\n",
        encoding="utf-8",
    )
    for cat in phrases:
        print(f"{cat}: {len(words.get(cat, []))} parole, {len(phrases[cat])} frasi")


if __name__ == "__main__":
    main()