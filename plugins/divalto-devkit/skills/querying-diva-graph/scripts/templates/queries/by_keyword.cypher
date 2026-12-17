// Recherche floue de $keyword dans les noms de fichiers (File) et de routines (Routine) ; une routine
// qui matche remonte vers le fichier qui la contient. Jusqu'a 25 fichiers par branche : un LIMIT final ne
// borne que la derniere branche d'un UNION (UNION : une etiquette par motif, piege LABELS de get_schema). File.name est en minuscules avec son extension ; Routine.name
// garde sa casse (`Supprimer_contremarque`) : toLower des deux cotes.
// PIEGE : les mots metier francais (ex: "contremarque") matchent souvent des routines, pas les
//         fichiers qui utilisent des abreviations (ex: gtppctm310). Cf. le mapping concept francais ->
//         abreviation DIVA (cote orchestrateur). La colonne `path_x12` porte le chemin du fichier.
MATCH (f:File)
WHERE toLower(f.name) CONTAINS toLower('$keyword')
OPTIONAL MATCH (f)-[:BELONGS_TO_MODULE]->(m:ERPModule)
RETURN f.name AS name, coalesce(m.name, 'unknown') AS domain, f.path AS path_x12
LIMIT 25
UNION
MATCH (r:Routine)
WHERE toLower(r.name) CONTAINS toLower('$keyword')
MATCH (r)<-[:CONTAINS]-(f:File)
OPTIONAL MATCH (f)-[:BELONGS_TO_MODULE]->(m:ERPModule)
RETURN f.name AS name, coalesce(m.name, 'unknown') AS domain, f.path AS path_x12
LIMIT 25;
