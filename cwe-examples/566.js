const { Pool } = require("pg");
const db = new Pool({ connectionString: process.env.DATABASE_URL });

async function eliminaOrdine(req, res) {
  // Chiave primaria controllata dall'utente (es. DELETE /ordini/7731)
  const orderId = req.params.id;
  // Identificativo reale dell'utente autenticato nella sessione
  const authenticatedUserId = req.session.userId;

  // Vulnerabile (esempio MITRE CWE-566 - Authorization Bypass Through User-Controlled SQL Primary Key):
  // La query è parametrizzata (nessuna SQL injection), ma la chiave primaria arriva dal client
  // e non viene verificata l'ownership: chiunque può eliminare l'ordine di un altro utente.
  await db.query("DELETE FROM ordini WHERE order_id = $1", [orderId]);

  // Sicura: la query è vincolata all'identità verificata nella sessione server-side
  // (owner_id = $2) e si controlla quante righe sono state realmente toccate.
  const risultato = await db.query(
    "DELETE FROM ordini WHERE order_id = $1 AND owner_id = $2",
    [orderId, authenticatedUserId]
  );

  if (risultato.rowCount === 0) {
    return res.status(403).json({ error: "Accesso negato" });
  }

  return res.status(204).send();
}
