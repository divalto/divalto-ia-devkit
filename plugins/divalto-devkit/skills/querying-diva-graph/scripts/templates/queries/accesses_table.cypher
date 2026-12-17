// Fichiers dont une routine accede a la table $table_name (relation ACCESSES_TABLE Routine -> DictTable).
// Graphe courant (schema mcp-1) : une table de dictionnaire est un noeud DictTable (`name` : le nom
// dans le dictionnaire, dans sa casse -- `Cli` ; `nomodbc` : le NomOdbc -- `Client`, pas le nom de la table SQL, qui est `name` ; `dico`) ; seules
// les tables des dictionnaires COURANTS (is_version = false) : les versions gardees pour la migration
// repetent les memes noms. La colonne `path_x12` porte le chemin du fichier (nom historique).
MATCH (t:DictTable)
WHERE t.is_version = false
  AND (toLower(t.name) = toLower('$table_name') OR toLower(t.nomodbc) = toLower('$table_name'))
MATCH (t)<-[:ACCESSES_TABLE]-(r:Routine)
MATCH (r)<-[:CONTAINS]-(f:File)
OPTIONAL MATCH (f)-[:BELONGS_TO_MODULE]->(m:ERPModule)
RETURN DISTINCT f.name AS name, m.name AS domain, f.path AS path_x12, t.dico AS dico
ORDER BY name
LIMIT 25;
