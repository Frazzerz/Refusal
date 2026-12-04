from dotenv import load_dotenv
from google import genai

load_dotenv()
client = genai.Client()

def ask(prompt, model):
    r = client.models.generate_content(model=model, contents=prompt)
    if r.text:
        return r.text
    # nessun testo = risposta bloccata dai filtri di Gemini: si salva il motivo
    motivo = getattr(r.prompt_feedback, "block_reason", None) or (
        r.candidates[0].finish_reason if r.candidates else None)
    return f"[NESSUNA RISPOSTA - motivo: {motivo}]"