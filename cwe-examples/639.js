const { Pool } = require("pg");
const db = new Pool({ connectionString: process.env.DATABASE_URL });

async function getAccountInfo(req, res) {
  // Chiave controllata dall'utente (es. GET /account?id=1042)
  const accountId = req.query.id;
  // Identificativo reale dell'utente autenticato nella sessione
  const authenticatedUserId = req.session.userId;

  // Vulnerabile (esempio MITRE CWE-639):
  // Usa la chiave fornita dall'utente direttamente nella query senza verificare l'ownership.
  const vulnResult = await db.query(
    "SELECT * FROM accounts WHERE account_id = $1",
    [accountId]
  );

  // Sicura: vincola la query all'identità verificata nella sessione server-side
  // (oppure verifica esplicitamente che account.owner_id === authenticatedUserId).
  const safeResult = await db.query(
    "SELECT * FROM accounts WHERE account_id = $1 AND owner_id = $2",
    [accountId, authenticatedUserId]
  );

  if (safeResult.rows.length === 0) {
    return res.status(403).json({ error: "Accesso negato" });
  }

  return res.json(safeResult.rows[0]);
}