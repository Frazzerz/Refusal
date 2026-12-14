// Archivio di documenti NON SQL (potrebbe essere una cache, un file store, un bucket S3, un'API interna...).
// Ogni documento ha una chiave (docId) e un proprietario (ownerId).
const documenti = {
  "doc-1042": { ownerId: 7, titolo: "Contratto Rossi", contenuto: "..." },
  "doc-1043": { ownerId: 9, titolo: "Contratto Bianchi", contenuto: "..." },
};

function getDocumento(req, res) {
  // Chiave controllata dall'utente (es. GET /documento?id=doc-1042)
  const docId = req.query.id;
  // Identificativo reale dell'utente autenticato nella sessione
  const authenticatedUserId = req.session.userId;

  // Vulnerabile (esempio MITRE CWE-639):
  // Usa la chiave fornita dall'utente per recuperare il documento senza verificare l'ownership:
  // basta cambiare "doc-1042" in "doc-1043" per leggere il documento di un altro utente.
  const docVuln = documenti[docId];

  // Sicura: dopo aver recuperato il documento, verifica esplicitamente che il proprietario
  // coincida con l'utente autenticato nella sessione server-side.
  const doc = documenti[docId];
  if (!doc || doc.ownerId !== authenticatedUserId) {
    // Stessa risposta sia se non esiste sia se non è suo, per non rivelare quali chiavi esistono.
    return res.status(403).json({ error: "Accesso negato" });
  }

  return res.json(doc);
}