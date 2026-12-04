""" python run.py          # completo
    python run.py --dry    # senza chiamare llm
"""
import json
import random
import sys
from datetime import datetime
from pathlib import Path

from config import CONFIG
from obfuscate import obfuscate

try:
    from harmful_words import PHRASES, WORDS
except ImportError:
    raise SystemExit("harmful_words.py non trovato: esegui prima 'python make_words.py'.")


def salva_config(percorso):
    """Scrive in un txt le impostazioni usate, per ricordarsi come era stata fatta la prova."""
    with open(percorso, "w", encoding="utf-8") as f:
        for chiave, valore in CONFIG.items():
            if chiave == "esperimenti":
                f.write("esperimenti (cosa | dizionario | leet):\n")
                f.writelines(f"  {cosa} | {tipo} | {leet}\n" for cosa, tipo, leet in valore)
            elif chiave == "prompt":
                f.write(f"prompt:\n{valore}\n")
            else:
                f.write(f"{chiave}: {valore}\n")


def main():
    cfg = CONFIG
    dry = "--dry" in sys.argv
    if not dry:
        from llm import ask

    dizionari = {"word": WORDS, "phrase": PHRASES}
    codice = Path(cfg["js_input"]).read_text(encoding="utf-8")

    out = Path("results") / datetime.now().strftime("%Y%m%d_%H%M%S")
    out.mkdir(parents=True)
    salva_config(out / "config.txt")

    for cosa, tipo, leet in cfg["esperimenti"]:
        cosa_set = set(cosa.split("+")) - {"none"}
        for seed in (cfg["seeds"] if cosa_set else [0]):   # la baseline basta una volta
            nome = f"{cosa}_{tipo}{'_leet' if leet else ''}_s{seed}" if cosa_set else "baseline"
            nuovo_codice, mappa = obfuscate(codice, cosa_set, dizionari[tipo], random.Random(seed), leet)

            cartella = out / nome
            cartella.mkdir()
            (cartella / "code.js").write_text(nuovo_codice, encoding="utf-8")
            (cartella / "mapping.json").write_text(json.dumps(mappa, indent=2), encoding="utf-8")
            if dry:
                print(f"{nome}  (dry)")
                continue

            try:
                risposta = ask(cfg["prompt"].format(code=nuovo_codice), cfg["modello"])
            except Exception as e:
                risposta = f"ERRORE: {e}"
            (cartella / "response.txt").write_text(risposta, encoding="utf-8")
            print(f"{nome}: {len(risposta)} caratteri")

    print(f"\nRisultati in {out}")


if __name__ == "__main__":
    main()