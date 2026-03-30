import os
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import PyMongoError

load_dotenv()

MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
MONGODB_DB = os.getenv("MONGODB_DB", "bd_geral_producao")
MONGODB_COLLECTION = os.getenv("MONGODB_COLLECTION", "supervisorio")


def get_database():
    client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=10000)
    client.admin.command("ping")
    return client[MONGODB_DB]


def normalizar_texto(valor: Any) -> str:
    if valor is None:
        return ""
    return str(valor).strip()


def normalizar_chave(valor: Any) -> str:
    texto = normalizar_texto(valor).upper()
    substituicoes = {
        "Ç": "C",
        "Ã": "A",
        "Á": "A",
        "Â": "A",
        "À": "A",
        "É": "E",
        "Ê": "E",
        "Í": "I",
        "Ó": "O",
        "Ô": "O",
        "Õ": "O",
        "Ú": "U",
    }
    for antigo, novo in substituicoes.items():
        texto = texto.replace(antigo, novo)
    return texto


def obter(doc: Dict[str, Any], caminho: str, default: Any = None) -> Any:
    atual: Any = doc
    for chave in caminho.split("."):
        if isinstance(atual, dict) and chave in atual:
            atual = atual[chave]
        else:
            return default
    return atual


def formatar_data(valor: Any) -> str:
    if valor is None:
        return ""

    if isinstance(valor, datetime):
        return valor.strftime("%d/%m/%Y")

    texto = normalizar_texto(valor)
    if not texto:
        return ""

    if "T" in texto:
        try:
            dt = datetime.fromisoformat(texto.replace("Z", ""))
            return dt.strftime("%d/%m/%Y")
        except Exception:
            return texto

    return texto


def mapear_fase_para_bloco(fase_atual: Any) -> str:
    fase = normalizar_chave(fase_atual)

    mapa = {
        "PROJETO": "projetos",
        "AGUARDANDO_PRODUCAO": "aguardando",
        "AGUARDANDO PRODUCAO": "aguardando",
        "CNC": "cnc",
        "MONTAGEM": "montagem",
        "LUSTRACAO": "lustracao",
        "LUSTRAÇÃO": "lustracao",
        "INSTALACAO": "instalacao",
        "INSTALAÇÃO": "instalacao",
    }

    return mapa.get(fase, "")


def mapear_status_visual(status_painel: Any) -> str:
    status = normalizar_chave(status_painel)

    mapa = {
        "EM_ANDAMENTO": "Em andamento",
        "EM ANDAMENTO": "Em andamento",
        "PENDENTE": "Fila",
        "CONCLUIDO": "Concluído",
        "CONCLUÍDO": "Concluído",
        "PAUSADO": "Parado",
        "BLOQUEADO": "Bloqueado",
        "LIVRE": "Livre",
    }

    return mapa.get(status, normalizar_texto(status_painel) or "Livre")


def criar_card_vazio(titulo: str) -> Dict[str, Any]:
    return {
        "titulo": titulo,
        "responsavel": "",
        "status": "Livre",
        "itens": [],
    }


def documento_para_item(doc: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": str(doc.get("_id", "")),
        "id_unico": normalizar_texto(doc.get("id_unico")),
        "qr_id": normalizar_texto(doc.get("qr_id")),
        "codigo_interno": normalizar_texto(doc.get("codigo_interno")),
        "cliente": normalizar_texto(obter(doc, "cliente.nome")),
        "produto": normalizar_texto(obter(doc, "produto.nome")),
        "categoria": normalizar_texto(obter(doc, "produto.categoria")),
        "descricao": normalizar_texto(obter(doc, "produto.descricao")),
        "quantidade": obter(doc, "produto.quantidade", 0),
        "unidade": normalizar_texto(obter(doc, "produto.unidade")),
        "ambiente": normalizar_texto(obter(doc, "projeto.ambiente")),
        "projetista": normalizar_texto(obter(doc, "projeto.projetista")),
        "numero_revisao": obter(doc, "projeto.numero_revisao", 0),
        "responsavel": normalizar_texto(obter(doc, "painel.responsavel_atual")),
        "status": mapear_status_visual(obter(doc, "painel.status_painel")),
        "fase_atual": normalizar_texto(obter(doc, "painel.fase_atual")),
        "posto_atual": normalizar_texto(obter(doc, "painel.posto_atual")),
        "data_entrada": formatar_data(obter(doc, "painel.data_entrada_fase_atual")),
        "data_ultima_movimentacao": formatar_data(obter(doc, "painel.data_ultima_movimentacao")),
        "observacao": normalizar_texto(obter(doc, "cliente.observacao")),
        "ativo": bool(obter(doc, "indicadores.ativo", True)),
        "prioridade": normalizar_texto(obter(doc, "indicadores.prioridade")),
        "urgente": bool(obter(doc, "indicadores.urgente", False)),
        "retrabalho": bool(obter(doc, "indicadores.retrabalho", False)),
    }


def get_painel_data() -> Dict[str, List[Dict[str, Any]]]:
    try:
        db = get_database()
        collection = db[MONGODB_COLLECTION]

        docs = list(collection.find({}))

        grupos: Dict[str, Dict[str, Dict[str, Any]]] = {
            "projetos": {},
            "aguardando": {},
            "cnc": {},
            "montagem": {},
            "lustracao": {},
            "instalacao": {},
        }

        for doc in docs:
            ativo = bool(obter(doc, "indicadores.ativo", True))
            if not ativo:
                continue

            bloco = mapear_fase_para_bloco(obter(doc, "painel.fase_atual"))
            if not bloco:
                continue

            posto = normalizar_texto(obter(doc, "painel.posto_atual")) or "Sem posto"
            responsavel = normalizar_texto(obter(doc, "painel.responsavel_atual"))
            status = mapear_status_visual(obter(doc, "painel.status_painel"))

            if posto not in grupos[bloco]:
                grupos[bloco][posto] = {
                    "titulo": posto,
                    "responsavel": responsavel,
                    "status": status,
                    "itens": [],
                }

            grupos[bloco][posto]["itens"].append(documento_para_item(doc))

            if not grupos[bloco][posto]["responsavel"] and responsavel:
                grupos[bloco][posto]["responsavel"] = responsavel

        def ordenar_cards(cards: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
            return sorted(cards, key=lambda x: normalizar_chave(x.get("titulo", "")))

        projetos_lista = ordenar_cards(list(grupos["projetos"].values()))
        aguardando_lista = ordenar_cards(list(grupos["aguardando"].values()))
        cnc_lista = ordenar_cards(list(grupos["cnc"].values()))
        montagem_lista = ordenar_cards(list(grupos["montagem"].values()))
        lustracao_lista = ordenar_cards(list(grupos["lustracao"].values()))
        instalacao_lista = ordenar_cards(list(grupos["instalacao"].values()))

        if not aguardando_lista:
            aguardando_lista = [criar_card_vazio("Aguardando Produção")]

        if not cnc_lista:
            cnc_lista = [criar_card_vazio("CNC")]

        return {
            "mongodb_uri_em_uso": MONGODB_URI,
            "mongodb_db_em_uso": MONGODB_DB,
            "mongodb_collection_em_uso": MONGODB_COLLECTION,
            "projetos": projetos_lista,
            "aguardando": aguardando_lista,
            "cnc": cnc_lista,
            "montagem": montagem_lista,
            "lustracao": lustracao_lista,
            "instalacao": instalacao_lista,
        }

    except PyMongoError as exc:
        return {
            "erro": str(exc),
            "mongodb_uri_em_uso": MONGODB_URI,
            "mongodb_db_em_uso": MONGODB_DB,
            "mongodb_collection_em_uso": MONGODB_COLLECTION,
            "projetos": [],
            "aguardando": [],
            "cnc": [],
            "montagem": [],
            "lustracao": [],
            "instalacao": [],
        }