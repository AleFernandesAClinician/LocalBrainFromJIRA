# local-jira-brain

Proyecto Python para conectarse a Jira, leer tickets antiguos y comentarios, y generar un "local brain" utilizable desde herramientas de IA como GitHub Copilot.

## Viabilidad

Si, es viable. Este proyecto genera artefactos locales:
- `issues.jsonl`: tickets crudos normalizados.
- `chunks.jsonl`: texto chunked para retrieval.
- `brain.md`: knowledge base legible.
- `brain.index` + `brain.metadata.json`: indice vectorial FAISS para RAG local.

## Requisitos

- Python 3.10+
- Credenciales de Jira Cloud (email + API token)

## Instalacion

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

Para desarrollo y tests:

```bash
pip install -e .[dev]
```

## Configuracion

1. Copia `.env.example` a `.env`
2. Completa tus variables:
   - `JIRA_BASE_URL`
   - `JIRA_EMAIL`
   - `JIRA_API_TOKEN`
   - `JIRA_PROJECT_KEY`

## Uso

### 1) Traer tickets historicos

```bash
local-jira-brain fetch --max-results 500
```

Opcionalmente con JQL custom:

```bash
local-jira-brain fetch --jql "project = ABC AND created < -180d ORDER BY created ASC"
```

### 2) Construir local brain

```bash
local-jira-brain build --in-file data/issues.jsonl --output-dir data/brain
```

### 3) Pipeline completo

```bash
local-jira-brain sync --max-results 500 --output-dir data/brain
```

Desactivar embeddings (mas liviano):

```bash
local-jira-brain sync --with-embeddings false
```

## Integracion con Copilot

Puedes usar `data/brain/brain.md` y `data/brain/chunks.jsonl` como contexto local para prompts, y `brain.index` para un flujo RAG local en scripts auxiliares.

## Tests

```bash
pytest
```

## Limitaciones actuales

- Parser de ADF de Jira simplificado.
- No incluye deduplicacion avanzada ni re-ranking.
- No implementa aun un servidor MCP; se puede agregar como siguiente paso.
