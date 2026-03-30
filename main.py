from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from database import get_painel_data

app = FastAPI(title="Supervisório de Produção API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {
        "ok": True,
        "mensagem": "API do Supervisório de Produção online",
        "rotas": [
            "/api/health",
            "/api/painel",
        ],
    }


@app.get("/api/health")
def health_check():
    return {"ok": True}


@app.get("/api/painel")
def listar_painel():
    return get_painel_data()