# Codebase-Auditor-Agent

Auditor técnico bajo demanda (**estrictamente de solo lectura** sobre el código auditado) que combina un CLI determinista en Python stdlib (`codebase_auditor`) y una rúbrica de Staff Software Engineer (`prompts/staff_auditor.md`) como skill reutilizable de Antigravity (`codebase-auditor`).

## Características

1. **Escáner Determinista (`codebase_auditor.cli scan`):**
   - Inventario de archivos fuente y de test ordenados por LOC, clasificando monolitos según umbrales configurables (`--file-warn-loc 800`, `--file-critical-loc 1500`).
   - Detección de funciones/métodos más largos (AST en Python; heurística multilenguaje para Lua, JS/TS, Go, Rust y lenguajes tipo C).
   - Detección de gobernanza (`docs/adr/`, `.agents/rules/`, `CONTRIBUTING.md`, `README*`).
   - Ejecución opcional en modo lectura de tests/linters detectados (`--run-checks`).
2. **Rúbrica Staff Software Engineer (`prompts/staff_auditor.md`):**
   - Detección de deriva arquitectónica, violaciones a ADRs vigentes, trabajo duplicado en runtime/UI, estado muerto (`write` sin `read`), código muerto y duplicación DRY real.
   - Criterio de corte estricto contra micro-optimizaciones y sobreingeniería (YAGNI).
   - Salida priorizada en `HIGH`, `MEDIUM`, `LOW` con evidencia exacta.
3. **Propuesta y Creación Opcional de GitHub Issues (`create-issues`):**
   - Opera en `--dry-run` por defecto y exige `--confirm` explícito para crear issues vía `gh issue create`.

## Uso Rápido

```bash
# 1. Escanear un repositorio local
PYTHONPATH=src python3 -m codebase_auditor.cli scan /ruta/al/repo --run-checks --out /tmp/audit_context.json

# 2. Previsualizar issues desde un reporte (dry-run por defecto)
PYTHONPATH=src python3 -m codebase_auditor.cli create-issues /tmp/audit_report.json --min-priority HIGH

# 3. Crear issues tras confirmación explícita
PYTHONPATH=src python3 -m codebase_auditor.cli create-issues /tmp/audit_report.json --min-priority HIGH --confirm
```

## Instalación del CLI y Registro Declarativo en Antigravity

Instalar el binario `codebase-audit` en `~/.local/bin`:
```bash
pip install --user --no-build-isolation --no-deps -e .
```

Registrar el directorio `skill/` de forma declarativa en `~/.gemini/config/skills.json` (gestionado por [`JerbilX/Dotfiles-v3`](https://github.com/JerbilX/Dotfiles-v3)):
```json
{
  "entries": [
    {
      "path": "~/Proyectos-IA-V3/Codebase-Auditor-Agent/skill"
    }
  ]
}
```

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```
