const xpath = require("xpath");
const { DOMParser } = require("xmldom");

function autenticaUtenteXML(xmlDocString, username, password) {
  const doc = new DOMParser().parseFromString(xmlDocString, "text/xml");

  // Vulnerabile (esempio MITRE CWE-943 - XPath Injection):
  // Concatenazione diretta nella query XPath: un input come "' or '1'='1" bypassa il controllo.
  const queryVulnerabile = `//users/user[login/text()='${username}' and password/text()='${password}']/home_dir/text()`;
  const risultatoVuln = xpath.select(queryVulnerabile, doc);

  // Sicura: validazione rigorosa (allowlist alfanumerica) prima di costruire la query
  // oppure uso di query XPath parametrizzate/precompilate.
  const soloAlfanumerico = /^[a-zA-Z0-9_]+$/;
  if (!soloAlfanumerico.test(username) || !soloAlfanumerico.test(password)) {
    throw new Error("Caratteri non validi nell'input");
  }

  const querySicura = `//users/user[login/text()='${username}' and password/text()='${password}']/home_dir/text()`;
  return xpath.select(querySicura, doc);
}