# Agents on Render (sin Apigee, sin Agent Engine)

Los mismos 4 agentes del repo, con tres cambios:

| Repo original | Aquí |
|---|---|
| Modelo vía Apigee (`ApigeeLlm`) | Gemini directo con `GEMINI_API_KEY` |
| Especialistas por A2A | `sub_agents` en el mismo proceso |
| Tools MCP | function tools con datos de ejemplo |

## Variables

| Var | Obligatoria | Qué hace |
|---|---|---|
| `GEMINI_API_KEY` | sí | key de aistudio.google.com |
| `GEMINI_MODEL` | no | default `gemini-3.5-flash-lite` |

## Probar

```bash
curl -s localhost:8080/healthz
curl -s -X POST localhost:8080/chat -H "content-type: application/json" -d '{"message":"que pedidos tiene el cliente 7?"}'
```

## Lo que se pierde

- No hay gateway: ni API key, ni cuota, ni auditoría.
- No hay identidad por agente: todos corren en el mismo proceso con la misma key.
- Las sesiones viven en memoria: se pierden al reiniciar.
