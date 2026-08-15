"""
app/api/main.py

Ponto de entrada da API. Rode com:

    uvicorn app.api.main:app --reload
"""

from __future__ import annotations

from fastapi import FastAPI

from app.api.routers import usuarios

app = FastAPI(title="Sistema de Cadastro - Ludos Pro", version="1.0.0")
app.include_router(usuarios.router)


@app.get("/health", tags=["health"])
async def healthcheck() -> dict[str, str]:
    return {"status": "ok"}
