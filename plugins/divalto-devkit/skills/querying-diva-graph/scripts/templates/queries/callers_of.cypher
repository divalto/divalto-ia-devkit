// Appelants STATIQUES d'une routine $function_name (relation CALLS de mode 'static').
// Graphe courant (schema mcp-1, X.13 comme X.12) : une routine est un noeud Routine (`name` garde sa
// casse : toLower des deux cotes ; `file` nomme son source ; `kind` = procedure | function | main).
// Le noeud lie est ecrit en premier (ArcadeDB planifie depuis le premier noeud du MATCH). Les appels
// depuis du code hors routine partent d'un File : ils ne sont pas rendus ici.
MATCH (callee:Routine)
WHERE toLower(callee.name) = toLower('$function_name')
MATCH (callee)<-[c:CALLS]-(caller:Routine)
  WHERE c.mode = 'static'
RETURN caller.name AS caller_name, caller.file AS program_name,
       caller.kind AS caller_kind, c.resolution AS resolution
ORDER BY caller_name LIMIT 25;
