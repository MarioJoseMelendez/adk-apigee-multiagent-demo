"""Four ADK agents on a plain FastAPI service, without Apigee or Agent Engine.

Same supervisor + three specialists as the repo, but:
  * the model is Gemini direct (GEMINI_API_KEY), not ApigeeLlm
  * sub-agents run in-process (sub_agents), A2A is not used
  * the tools are plain function tools with sample data, not MCP

Post /chat {"message": "...", "sessionId": "..."} -> {"reply": "...", "sessionId": "..."}
"""
import logging
import os
import uuid

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
APP_NAME = "render_demo"
log = logging.getLogger("agents")
logging.basicConfig(level=logging.INFO)

ORDERS = {
    7: [
        {"orderId": 1041, "status": "shipped", "total": 129.90, "items": [{"productId": 3, "quantity": 2}]},
        {"orderId": 1099, "status": "pending", "total": 45.00, "items": [{"productId": 8, "quantity": 1}]},
    ],
    12: [
        {"orderId": 1102, "status": "delivered", "total": 19.90, "items": [{"productId": 11, "quantity": 1}]},
    ],
    21: [
        {"orderId": 1105, "status": "pending", "total": 129.90, "items": [{"productId": 3, "quantity": 2}]},
        {"orderId": 1110, "status": "cancelled", "total": 45.00, "items": [{"productId": 8, "quantity": 1}]},
    ],
}

PRODUCTS = [
    {"productId": 3, "name": "Mechanical keyboard", "price": 64.95, "stock": 12},
    {"productId": 8, "name": "USB-C hub", "price": 45.00, "stock": 0},
    {"productId": 11, "name": "USB-C cable 2m", "price": 19.90, "stock": 140},
]

CUSTOMERS = {
    7: {"customerId": 7, "name": "Ana Perez", "email": "ana@example.com", "tier": "gold"},
    12: {"customerId": 12, "name": "Luis Gomez", "email": "luis@example.com", "tier": "silver"},
    21: {"customerId": 21, "name": "Marta Ruiz", "email": "marta@example.com", "tier": "gold"},
}


def listCustomers() -> dict:
    """List every customer id in the sample data.

    Use this whenever the user asks about a customer without giving an id,
    so you can offer the valid ids instead of inventing one.

    Returns:
        dict: {"customers": [{"customerId": 7, "name": "Ana Perez"}, ...]}
    """
    return {
        "customers": [
            {"customerId": c["customerId"], "name": c["name"]}
            for c in CUSTOMERS.values()
        ]
    }


def listOrdersByCustomerId(customerId: int) -> dict:
    """List the orders placed by one customer.

    Args:
        customerId: numeric customer id.
    """
    return {"orders": ORDERS.get(customerId, [])}


def searchProducts(query: str) -> dict:
    """Search the product catalog by name.

    Args:
        query: text to look for in the product name.
    """
    hits = [p for p in PRODUCTS if query.lower() in p["name"].lower()]
    return {"products": hits}


def getCustomer(customerId: int) -> dict:
    """Return one customer profile.

    Args:
        customerId: numeric customer id.
    """
    return {"customer": CUSTOMERS.get(customerId)}


order_agent = Agent(
    name="order_agent",
    model=MODEL,
    description="Order specialist: orders, line items and fulfillment status.",
    instruction=(
        "You handle customer orders. Use listOrdersByCustomerId to fetch them. "
        "There are only a few customers: if the request has no customer id, call "
        "listCustomers and show the valid ids (7, 12, 21) with their names, then "
        "ask which one. Never invent orders. Do not answer about products or profiles."
    ),
    tools=[listOrdersByCustomerId, listCustomers],
)

product_agent = Agent(
    name="product_agent",
    model=MODEL,
    description="Product specialist: catalog search, price and stock.",
    instruction="You handle the product catalog. Use searchProducts.",
    tools=[searchProducts],
)

customer_agent = Agent(
    name="customer_agent",
    model=MODEL,
    description="Customer specialist: profiles and account data.",
    instruction=(
        "You handle customer profiles. Use getCustomer. If no customer id was given, "
        "call listCustomers and show the valid ids, then ask which one."
    ),
    tools=[getCustomer, listCustomers],
)

supervisor = Agent(
    name="supervisor",
    model=MODEL,
    description="Coordinator that routes each request to the right specialist.",
    instruction=(
        "You coordinate three specialists: order_agent, product_agent, customer_agent. "
        "Sample data has customers 7, 12 and 21 and three products. "
        "Transfer to the one whose domain matches the request. "
        "If a request spans several domains, transfer and let the specialist answer what it can."
    ),
    sub_agents=[order_agent, product_agent, customer_agent],
)

app = FastAPI(title="ADK agents demo")
session_service = InMemorySessionService()
runner = Runner(agent=supervisor, app_name=APP_NAME, session_service=session_service)


class ChatRequest(BaseModel):
    message: str
    sessionId: str | None = None


@app.get("/models")
async def models():
    """List the Gemini models this key can actually use (definitive check)."""
    from google import genai

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        return JSONResponse({"ok": False, "error": "GEMINI_API_KEY is not set"}, status_code=500)
    try:
        client = genai.Client(api_key=api_key)
        names = []
        async for m in await client.aio.models.list():
            name = (getattr(m, "name", "") or "").replace("models/", "")
            if "gemini" in name:
                names.append(name)
        return {"ok": True, "configured": MODEL, "available": sorted(names)}
    except Exception as e:  # noqa: BLE001
        return JSONResponse(
            {"ok": False, "error": f"{type(e).__name__}: {e}"[:600]}, status_code=502
        )


@app.get("/selftest")
async def selftest():
    """One direct Gemini call that reports the real error (key/model diagnosis)."""
    from google import genai

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        return JSONResponse({"ok": False, "error": "GEMINI_API_KEY is not set"}, status_code=500)
    try:
        client = genai.Client(api_key=api_key)
        resp = await client.aio.models.generate_content(
            model=MODEL, contents="Reply with the single word: ok"
        )
        return {"ok": True, "model": MODEL, "reply": (resp.text or "").strip()}
    except Exception as e:  # noqa: BLE001
        return JSONResponse(
            {"ok": False, "model": MODEL, "error": f"{type(e).__name__}: {e}"[:600]},
            status_code=502,
        )


@app.get("/healthz")
async def healthz():
    return {"status": "ok", "model": MODEL, "key": bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))}


@app.post("/chat")
async def chat(request: ChatRequest):
    userId = "demo-user"
    sessionId = request.sessionId or str(uuid.uuid4())

    session = await session_service.get_session(app_name=APP_NAME, user_id=userId, session_id=sessionId)
    if session is None:
        await session_service.create_session(app_name=APP_NAME, user_id=userId, session_id=sessionId)

    message = types.Content(role="user", parts=[types.Part(text=request.message)])
    reply = ""

    try:
        async for event in runner.run_async(user_id=userId, session_id=sessionId, new_message=message):
            if event.is_final_response() and event.content and event.content.parts:
                reply = "".join(part.text or "" for part in event.content.parts)
    except Exception as e:  # noqa: BLE001
        log.exception("chat failed")
        return JSONResponse(
            {"error": f"{type(e).__name__}: {e}"[:600]},
            status_code=502,
        )

    if not reply:
        return JSONResponse(
            {"error": "the agent produced no final text (see service logs)", "sessionId": sessionId},
            status_code=502,
        )
    return {"reply": reply, "sessionId": sessionId}
