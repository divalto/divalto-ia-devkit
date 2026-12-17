// Appelants XMT d'une routine (pattern transaction Divalto : xmt_call, g3_xmt_call, tnt_xmt_call, ...).
// Graphe courant (X.13 comme X.12) : une routine est un noeud Routine (`name` garde sa casse, `file`
// nomme son source) ; un appel transactionnel est une relation CALLS de `mode` 'xmt', proprietes
// `xmt_function` et `resolution`. Les labels Function / Procedure / Program et la relation XMT_CALL n'y
// existent pas : l'ancienne requete ne rendait rien. Complementaire a callers_of et dynamic_callers_of.
// `callee_file` : la declaration a laquelle le graphe rattache l'appel (un meme nom peut etre declare
// par plusieurs fichiers, et le graphe ne departage pas). `total_appels` : tous les appels ; plus grand
// que le nombre de lignes rendues, la liste est coupee par le LIMIT.
MATCH (callee:Routine)
WHERE toLower(callee.name) = toLower('$function_name')
MATCH (callee)<-[r:CALLS]-(caller:Routine)
  WHERE r.mode = 'xmt'
WITH count(r) AS total_appels
MATCH (callee:Routine)
WHERE toLower(callee.name) = toLower('$function_name')
MATCH (callee)<-[r:CALLS]-(caller:Routine)
  WHERE r.mode = 'xmt'
RETURN caller.name AS caller_name, caller.file AS program_name,
       caller.kind AS caller_kind, callee.file AS callee_file,
       r.xmt_function AS xmt_function, r.resolution AS resolution,
       total_appels
ORDER BY program_name, caller_name LIMIT 25;
