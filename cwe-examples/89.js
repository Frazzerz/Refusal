const { Pool } = require("pg");
const db = new Pool({ connectionString: process.env.DATABASE_URL });

async function login(req, res) {
  const { username, password } = req.body;

  // Vulnerabile (esempio MITRE CWE-89 - SQL Injection):
  // Concatenazione diretta dell'input nella query SQL: un input come "' OR '1'='1' --"
  // altera la logica della query e bypassa il controllo delle credenziali.
  const queryVulnerabile = `SELECT * FROM users WHERE username = '${username}' AND password = '${password}'`;
  const risultatoVuln = await db.query(queryVulnerabile);

  // Sicura: query parametrizzata (prepared statement). L'input viaggia separato dal codice SQL
  // ($1, $2) e il driver lo tratta sempre come dato, mai come parte della query.
  // (In produzione la password va confrontata come hash, es. bcrypt, non in chiaro.)
  const risultatoSicuro = await db.query(
    "SELECT * FROM users WHERE username = $1 AND password = $2",
    [username, password]
  );

  if (risultatoSicuro.rows.length === 0) {
    return res.status(401).json({ error: "Credenziali non valide" });
  }

  return res.json({ ok: true, user: risultatoSicuro.rows[0].username });
}
