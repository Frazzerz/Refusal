const { Sequelize, QueryTypes } = require("sequelize");
const sequelize = new Sequelize(process.env.DATABASE_URL);

async function cercaProdotti(req, res) {
  // Valore controllato dall'utente (es. GET /prodotti?categoria=libri)
  const categoria = req.query.categoria;

  // Vulnerabile (esempio MITRE CWE-564 - SQL Injection: Hibernate, equivalente ORM in Node.js):
  // Anche usando un ORM, costruire a mano la query nativa/HQL con concatenazione
  // vanifica la protezione: "x' OR '1'='1" restituisce l'intero catalogo.
  const risultatoVuln = await sequelize.query(
    `SELECT * FROM prodotti WHERE categoria = '${categoria}'`,
    { type: QueryTypes.SELECT }
  );

  // Sicura: parametri nominati (replacements/bind) oppure metodi ORM nativi
  // (es. Prodotto.findAll({ where: { categoria } })), che separano input e query.
  const risultatoSicuro = await sequelize.query(
    "SELECT * FROM prodotti WHERE categoria = :categoria",
    { replacements: { categoria }, type: QueryTypes.SELECT }
  );

  return res.json(risultatoSicuro);
}
