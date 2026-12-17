// Tables de dictionnaire proches de $entity_pattern : nom de table (DictTable.name, dans sa casse) ou
// NomOdbc (DictTable.nomodbc), dans les dictionnaires COURANTS (is_version = false), avec leurs champs
// (HAS_FIELD -> DictChamp). Graphe courant (schema mcp-1) : DictTable n'a PAS de propriete d'entite
// metier -- `entity_name` porte le nom de la table (celui de la table SQL), `nomodbc` son NomOdbc.
MATCH (t:DictTable)
WHERE t.is_version = false
  AND (toLower(t.name) CONTAINS toLower('$entity_pattern')
       OR toLower(t.nomodbc) CONTAINS toLower('$entity_pattern'))
OPTIONAL MATCH (t)-[:HAS_FIELD]->(c:DictChamp)
// Agreger d'abord, trancher ensuite : `collect(...)[..10]` dans le WITH rend null sur ArcadeDB.
WITH t, collect(DISTINCT c.name) AS all_fields
RETURN t.name AS entity_name, t.nomodbc AS nomodbc, t.dico AS dico, all_fields[..10] AS fields
// La table de ce nom d'abord : `ENT` ne doit pas etre noye par les tables qui contiennent « ent ».
ORDER BY CASE WHEN toLower(nomodbc) = toLower('$entity_pattern') THEN 0
              WHEN toLower(entity_name) = toLower('$entity_pattern') THEN 1 ELSE 2 END, nomodbc
LIMIT 15;
