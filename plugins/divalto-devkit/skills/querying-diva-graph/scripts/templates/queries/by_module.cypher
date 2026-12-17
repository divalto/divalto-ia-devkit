// Fichiers d'un domaine identifie par son prefixe ($module_prefix = GT_, RT_, CC_...), ou d'un module
// ERP nomme ($module_prefix = achat-vente...). Relation BELONGS_TO_MODULE File -> ERPModule.
// Graphe courant (schema mcp-1) : ERPModule n'a que `key` et `name` (en minuscules : achat-vente,
// comptabilité...) -- pas de prefixe ; le prefixe d'un domaine est celui du NOM de ses fichiers
// (en minuscules, avec leur extension). La colonne `path_x12` porte le chemin du fichier.
MATCH (f:File)-[:BELONGS_TO_MODULE]->(m:ERPModule)
WHERE f.name STARTS WITH toLower(replace('$module_prefix', '_', ''))
   OR toLower(m.name) = toLower('$module_prefix')
RETURN f.name AS name, m.name AS domain, f.path AS path_x12
ORDER BY name
LIMIT 25;
