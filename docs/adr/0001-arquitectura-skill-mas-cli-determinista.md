---
status: accepted
date: 2026-11-21
decision-makers: [JerbilX, Antigravity]
supersedes: []
superseded-by: []
---

# 0001 - Arquitectura Skill Antigravity + CLI Determinista de Solo Lectura

## Contexto y Planteamiento del Problema
Tras varios hitos o PRs sucesivos, un repositorio puede acumular deriva arquitectónica (módulos monolíticos, mezcla de responsabilidades, violaciones a ADRs, estado muerto o trabajo duplicado en runtime) que no siempre es visible en diffs individuales. Necesitamos un auditor técnico bajo demanda (`Codebase-Auditor-Agent`) que opere estrictamente en **solo lectura** sobre el código fuente auditado, combine métricas objetivas deterministas con criterio de Staff Software Engineer y proponga GitHub Issues concretas para planificar en `dev`.

## Impulsores de la Decisión (Decision Drivers)
* **Seguridad (Solo Lectura):** El auditor nunca debe modificar archivos fuente del repositorio auditado.
* **YAGNI y Cero Dependencias Externas:** CLI en Python stdlib (`>=3.11`) sin dependencias de terceros ni llamadas a APIs externas de LLM.
* **Determinismo y Precisión:** Conteo de LOC, detección de funciones largas, inventario de gobernanza (`docs/adr/`, `.agents/rules/`, `CONTRIBUTING.md`) y ejecución de suites de test/linters deben ser reproducibles y testeables.
* **Criterio de Corte Estricto:** Evitar ruido de micro-optimizaciones o sobreingeniería separando la recolección métrica (CLI) del juicio arquitectónico (`prompts/staff_auditor.md`).

## Opciones Consideradas
* **Opción 1: Skill de Antigravity + CLI determinista en Python stdlib (`codebase_auditor`)**
  * *Pro:* Costo \$0 en APIs externas, 100% testeable con `unittest`/`pytest`, reutilizable en cualquier repo local mediante skill global, y creación opcional de issues en GitHub con `--dry-run` por defecto.
  * *Contra:* La detección de funciones largas en lenguajes distintos de Python usa heurística por indentación/llaves en lugar de un AST completo por lenguaje (aceptable porque el agente lee directamente los archivos señalados).
* **Opción 2: Integrar parsers AST (tree-sitter) + agente autónomo con API key propia**
  * *Pro:* Conteo AST exacto para decenas de lenguajes.
  * *Contra:* Añade dependencias nativas compiladas, complejidad de distribución y costo de API externa.

## Decisión Adoptada
Opción elegida: **"Opción 1: Skill de Antigravity + CLI determinista en Python stdlib (`codebase_auditor`)"**.
1. `scanner.py` realiza el escaneo determinista de solo lectura y produce `audit_context.json`.
2. `issue_creator.py` transforma hallazgos aprobados de `audit_report.json` en GitHub Issues usando `gh issue create`, con `--dry-run` por defecto y `--confirm` obligatorio para crear issues reales.
3. `prompts/staff_auditor.md` y `skill/codebase-auditor/SKILL.md` guían la lectura dirigida y clasificación en `HIGH`, `MEDIUM`, `LOW`.

### Consecuencias
* **Positivas:**
  * Cero dependencias externas en runtime; funciona con `python3 >= 3.11`.
  * Heurística de funciones suficientemente precisa para dirigir la lectura del agente sin falsos positivos bloqueantes.
  * Protección explícita contra creación accidental de issues (`--dry-run` por defecto).
* **Negativas / Trade-offs:**
  * La heurística de funciones largas multilenguaje puede omitir cierres atípicos en sintaxis exótica, lo cual se mitiga con el ordenamiento por LOC de archivo completo.
