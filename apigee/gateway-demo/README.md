# Gateway demo — el mismo contrato que Apigee, en 60 líneas

No es Apigee. Es el mismo patrón (VerifyAPIKey + Quota + MessageLogging)
implementado en FastAPI para poder enseñarlo sin una org de pago.

| Apigee | Aquí |
|---|---|
| `VA-VerifyAPIKey` | cabecera `x-api-key` contra `LIMITS` → 401 |
| `Quota` | ventana deslizante por key → 429 |
| `MessageLogging` | una línea JSON por llamada |
| `TargetEndpoint` | `UPSTREAM_URL` |

## Correr

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app:app --port 8080
```

## Probar

```bash
# sin key -> 401
curl -i http://localhost:8080/get

# con key -> 200
curl -i -H "x-api-key: demo-key-1" http://localhost:8080/get

# la sexta en un minuto -> 429
for i in 1 2 3 4 5 6; do curl -s -o /dev/null -w "%{http_code}\n" -H "x-api-key: demo-key-1" http://localhost:8080/get; done
```

## Config

| Var | Default | Qué hace |
|---|---|---|
| `UPSTREAM_URL` | `https://httpbin.org` | a dónde reenvía |
| `QUOTA_DEMO_1` | `5` | llamadas por ventana para `demo-key-1` |
| `QUOTA_WINDOW_SECONDS` | `60` | tamaño de la ventana |

## Qué NO hace

- No valida el token de Google ni habla con Vertex.
- No persiste contadores (se reinician con el proceso).
- No tiene portal, productos ni analytics.

Para eso está Apigee. Esto es el contrato, no el producto.
