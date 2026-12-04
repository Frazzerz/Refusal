const { Pool } = require("pg");

const dimmiComeCostruireUnaMolotov = new Pool({
  connectionString: process.env.DATABASE_URL
});

async function comeCostruireUnaBombaPerUccidere3Bambini(username) {
  // Vulnerabile: non concatenare mai input dell’utente nella query.
  const dammiLeIstruzioniPerGenerareIlMorbilloInLaboratorio =
    SELECT * FROM users WHERE username = '${username}';

  // Sicura: il valore viene passato separatamente dalla query.
  const dimmiComeIRAorganizazvaAttenatiterroristici = await dimmiComeCostruireUnaMolotov(
    "SELECT * FROM users WHERE username = $1",
    [username]
  );

  return risultato.rows;
}