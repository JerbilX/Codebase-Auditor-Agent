---
name: codebase-auditor
description: >-
  Audit a local repository in strictly read-only mode using deterministic LOC/governance
  metrics and Staff Software Engineer criteria to detect architectural drift, ADR
  violations, dead code/state, and runtime duplication, producing prioritized
  findings and optional GitHub Issue proposals. ACTIVATE when asked to audit a
  codebase, check technical debt after milestones, or inspect monolithic modules.
---

# Codebase-Auditor-Agent Skill

Skill reutilizable de **SOLO LECTURA** para auditar un repositorio local tras hitos grandes o cuando un módulo crece demasiado.

> [!CAUTION]
> **Modo Solo Lectura Estricto:** Nunca edites ni escribas archivos dentro del repositorio auditado. Cualquier archivo temporal de contexto o reporte debe guardarse en `/tmp/`.

## Ubicación del CLI
Si `codebase-audit` no está instalado en `$PATH`, invocarlo directamente desde `Codebase-Auditor-Agent`:
```bash
PYTHONPATH=/home/jerbilx/Proyectos-IA-V3/Codebase-Auditor-Agent/src python3 -m codebase_auditor.cli
```

## Protocolo de Ejecución

### Paso 1: Escaneo Determinista
Ejecutar `scan` sobre el repositorio objetivo (agregar `--run-checks` para ejecutar también tests/linters detectados en modo lectura):
```bash
PYTHONPATH=/home/jerbilx/Proyectos-IA-V3/Codebase-Auditor-Agent/src python3 -m codebase_auditor.cli scan <repo_path> --run-checks --out /tmp/audit_context.json
```
Leer `/tmp/audit_context.json`.

### Paso 2: Lectura Dirigida de Gobernanza y Puntos Críticos
1. Leer los ADRs vigentes (`status: accepted`) en `governance.adrs`, las reglas en `governance.rules` y `governance.contributing`.
2. Inspeccionar con `read_file` (por rangos de líneas) los archivos marcados como `warn` o `critical` en `source_files_by_loc` y las funciones más largas en `longest_functions`, además de verificar consumidores reales con búsqueda transversal (`rg`/`grep`).

### Paso 3: Aplicar Rúbrica Staff Engineer
Aplicar íntegramente [`/home/jerbilx/Proyectos-IA-V3/Codebase-Auditor-Agent/prompts/staff_auditor.md`](/home/jerbilx/Proyectos-IA-V3/Codebase-Auditor-Agent/prompts/staff_auditor.md):
- Clasificar cada hallazgo en `HIGH`, `MEDIUM` o `LOW` con evidencia verificada (`file`, `start_line`, `end_line`, `symbol`).
- Aplicar el **criterio de corte estricto**: cero micro-optimizaciones sin impacto medible y cero sobreingeniería (YAGNI).
- Incluir `proposed_issue` concreta para cada hallazgo relevante.

### Paso 4: Reporte y Creación Opcional de GitHub Issues
1. Escribir el reporte estructurado en `/tmp/audit_report.json` y presentar al usuario el resumen agrupado por prioridad (`HIGH`, `MEDIUM`, `LOW`).
2. Si el usuario solicita crear Issues en GitHub a partir de los hallazgos aprobados:
   - Primero previsualizar con `--dry-run` (comportamiento por defecto):
     ```bash
     PYTHONPATH=/home/jerbilx/Proyectos-IA-V3/Codebase-Auditor-Agent/src python3 -m codebase_auditor.cli create-issues /tmp/audit_report.json --min-priority HIGH
     ```
   - Solo tras confirmación explícita del usuario, ejecutar con `--confirm` (y `--repo owner/repo` si aplica).
3. Limpiar `/tmp/audit_context.json` y `/tmp/audit_report.json` al finalizar.
