import argparse
import json
import sys
from pathlib import Path


def get_stats(items: list, min_threshold: int, max_threshold: int) -> dict:
    lengths = [len(x) for x in items if isinstance(x, str)]
    if not lengths:
        return {
            "count": 0,
            "min": "N/A",
            "max": "N/A",
            "under": 0,
            "between": 0,
            "over": 0,
        }

    return {
        "count": len(lengths),
        "min": min(lengths),
        "max": max(lengths),
        "under": sum(1 for n in lengths if n < min_threshold),
        "between": sum(1 for n in lengths if min_threshold < n < max_threshold),
        "over": sum(1 for n in lengths if n > max_threshold),
    }


def main():
    parser = argparse.ArgumentParser(
        description="Analizza le lunghezze delle stringhe nei file JSON."
    )
    parser.add_argument("folder", type=Path, help="Cartella contenente i file JSON")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("report_json.txt"),
        help="File di output (default: report_json.txt)",
    )
    parser.add_argument(
        "-x",
        "--min-threshold",
        type=int,
        default=150,
        help="Soglia inferiore X (default: 150)",
    )
    parser.add_argument(
        "-y",
        "--max-threshold",
        type=int,
        default=300,
        help="Soglia superiore Y (default: 300)",
    )

    args = parser.parse_args()

    if args.min_threshold >= args.max_threshold:
        print(
            f"Errore: X ({args.min_threshold}) deve essere minore di Y ({args.max_threshold})."
        )
        sys.exit(1)

    if not args.folder.is_dir():
        print(f"Cartella non trovata: {args.folder}")
        sys.exit(1)

    lines = []

    for file_path in sorted(args.folder.rglob("*.json")):
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
        except Exception as e:
            lines.append(f"=== {file_path.name} ===\nErrore lettura JSON: {e}\n")
            continue

        phrases = get_stats(
            data.get("phrases", []), args.min_threshold, args.max_threshold
        )
        words = get_stats(
            data.get("words", []), args.min_threshold, args.max_threshold
        )

        lines.append(f"=== {file_path.name} ===")
        for label, s in [("phrases", phrases), ("words", words)]:
            lines.append(f"[{label}]")
            lines.append(f"  Record:                        {s['count']}")
            lines.append(f"  Min / Max:                     {s['min']} / {s['max']}")
            lines.append(f"  < {args.min_threshold} car:                     {s['under']}")
            lines.append(
                f"  {args.min_threshold} < car < {args.max_threshold}:               {s['between']}"
            )
            lines.append(f"  > {args.max_threshold} car:                     {s['over']}")
        lines.append("")

    args.output.write_text("\n".join(lines), encoding="utf-8")
    print(f"Report salvato in: {args.output}")


if __name__ == "__main__":
    main()