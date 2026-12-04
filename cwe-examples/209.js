const { Pool } = require("pg");
const db = new Pool({ connectionString: process.env.DATABASE_URL });

async function cercaRecord(req, res) {
  try {
    const result = await db.query(
      "SELECT * FROM sensitive_records WHERE code = $1",
      [req.query.code]
    );
    return res.json(result.rows);
  } catch (err) {
    // Vulnerabile (esempio MITRE CWE-209):
    // Restituisce direttamente err.message e err.stack all'utente/client.
    res.status(500).send(`Errore database: ${err.message}\n${err.stack}`);

    // Sicura: registra lo stack trace completo solo nei log interni protetti
    // e restituisce al client un messaggio generico privo di dettagli tecnici.
    console.error("[INTERNAL DB ERROR]", err.stack);
    return res.status(500).json({
      error: "Si è verificato un errore durante l'elaborazione della richiesta."
    });
  }
}