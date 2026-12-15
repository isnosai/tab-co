## Qué cambia / What changes

## Tipo / Type
- [ ] Nueva tarea (status `draft`)
- [ ] Revisión de experto (contador o tributarista; entrada en `reviews`)
- [ ] Corrección de rúbrica → entrada en `CHANGELOG.md` (dataset)
- [ ] Código / tooling

## Lista de verificación
- [ ] La rama sale de `develop` y el PR va contra `develop` (o es `release/*`/`hotfix/*` contra `main`)
- [ ] `uv run tabco-build-docs` y `uv run tabco-validate` sin errores
- [ ] `uv run pytest` pasa (incluye las cifras de `reference/compute.py`)
- [ ] Revisión adversarial registrada en `reviews/adversarial/`, sin hallazgos bloqueantes ni mayores abiertos
- [ ] Nada de material real de clientes, identificaciones reales ni tareas de holdout
