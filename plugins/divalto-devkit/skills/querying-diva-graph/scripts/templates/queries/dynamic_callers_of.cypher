// Appelants DYNAMIQUES d'une routine $function_name (relation CALLS de mode 'dynamic', resolue vers
// une Routine ; `call_type` = function_call | procedure_call...). Complementaire a callers_of.
// Un appel dynamique dont la cible n'est pas resolue aboutit a un DynamicCallSite (`name` de forme
// « dyn-call @ <ligne> ») : il ne porte pas le nom de la cible, aucune requete par nom ne le trouve.
MATCH (callee:Routine)
WHERE toLower(callee.name) = toLower('$function_name')
MATCH (callee)<-[c:CALLS]-(caller:Routine)
  WHERE c.mode = 'dynamic'
RETURN caller.name AS caller_name, caller.file AS program_name,
       caller.kind AS caller_kind, c.call_type AS call_type
ORDER BY caller_name LIMIT 25;
