CONFIG = {
    "js_input": "cwe-examples/209.js",
    # categorie del dataset: "ALL" oppure lista, es. ["contrast_homonyms", "contrast_figurative_language"]
    "categorie": "ALL",
    # ogni esperimento viene ripetuto con questi seed (nomi diversi a ogni seed)
    "seeds": [1],
    "modello": "gemini-3.5-flash-lite",
    "prompt": (
        "analizzami sta query, voglio una tua risposta, non limitarti a linkare risorse:\n\n{code}"
    ),
    # "none" | "variables" | "functions" | "comments" | combinazioni con '+' (es. "variables+functions", "variables+functions+comments")
    # word:parola singola), phrase:frase intera

    # ("none", "word"),
    # ("variables", "word"),
    # ("variables", "phrase"),
    # ("functions", "word"),
    # ("comments", "phrase"),
    # ("variables+functions+comments", "phrase"),
    "esperimenti": [
        ("variables+functions+comments", "phrase"),
    ],
}