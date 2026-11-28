"""
Cliente do modelo de linguagem LOCAL (Ollama, http://localhost:11434).

- Recusa qualquer endereço que não seja da própria máquina: a arquitetura do
  trabalho não permite enviar dados a servidores externos.
- Registra cada requisição em logs/payloads.jsonl, para a verificação do
  critério H2 (nenhum valor original de dado pessoal no conteúdo enviado).
- Usa apenas a biblioteca padrão (urllib), sem dependências extras.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

URL_PADRAO = os.environ.get("OLLAMA_URL", "http://localhost:11434")
MODELO_PADRAO = os.environ.get("MODELO_LLM", "qwen2.5-coder:3b")
HOSTS_LOCAIS = {"localhost", "127.0.0.1", "::1"}
PASTA_LOGS = Path(os.environ.get("PASTA_LOGS", Path(__file__).resolve().parent.parent / "logs"))


class ErroLLM(RuntimeError):
    pass


def _garantir_local(url: str):
    host = urlparse(url).hostname
    if host not in HOSTS_LOCAIS:
        raise ErroLLM(f"Endereço do LLM recusado ({host}). Apenas modelos locais são permitidos.")


def registrar_payload(payload: dict, origem: str = "app"):
    PASTA_LOGS.mkdir(parents=True, exist_ok=True)
    with open(PASTA_LOGS / "payloads.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"momento": datetime.now().isoformat(timespec="seconds"),
                            "origem": origem, "payload": payload}, ensure_ascii=False) + "\n")


def _requisicao(url: str, dados: dict | None = None, timeout: float = 300):
    _garantir_local(url)
    corpo = None if dados is None else json.dumps(dados).encode("utf-8")
    req = urllib.request.Request(url, data=corpo, method="POST" if dados is not None else "GET",
                                 headers={"Content-Type": "application/json"})
    # ignora variáveis de proxy do sistema: a conexão é sempre direta e local
    abridor = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with abridor.open(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detalhe = e.read().decode("utf-8", "ignore")
        raise ErroLLM(f"O Ollama respondeu com erro {e.code}: {detalhe}") from e
    except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
        raise ErroLLM("Não foi possível conectar ao Ollama em " + url +
                      ". Verifique se ele está aberto (ícone na bandeja do Windows).") from e


def listar_modelos(url: str = URL_PADRAO) -> list[str]:
    resposta = _requisicao(url.rstrip("/") + "/api/tags", timeout=5)
    return sorted(m["name"] for m in resposta.get("models", []))


class ClienteOllama:
    def __init__(self, modelo: str = MODELO_PADRAO, url: str = URL_PADRAO,
                 temperatura: float = 0.0, origem_log: str = "app"):
        _garantir_local(url)
        self.modelo, self.url, self.temperatura, self.origem_log = modelo, url.rstrip("/"), temperatura, origem_log

    def conversar(self, mensagens: list[dict]) -> str:
        payload = {"model": self.modelo, "messages": mensagens, "stream": False,
                   "options": {"temperature": self.temperatura}}
        if self.modelo.lower().startswith("qwen3"):
            payload["think"] = False      # desliga o "modo de raciocínio" do Qwen3
        registrar_payload(payload, self.origem_log)
        inicio = time.perf_counter()
        resposta = _requisicao(self.url + "/api/chat", payload)
        self.ultima_latencia = time.perf_counter() - inicio
        return resposta.get("message", {}).get("content", "")
