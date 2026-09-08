"""
Consulta opcional de dados de pessoas (CPF/CNPJ) para preenchimento do tomador.

Este módulo é totalmente opcional e não interfere no fluxo padrão de emissão.
Ele define uma interface de consulta (``PessoaLookup``) e uma implementação de
referência (``CpfCnpjComBrLookup``) que utiliza a API pública da CPF.CNPJ
(https://www.cpfcnpj.com.br) para obter nome e endereço a partir de um documento.
"""

import re
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

import requests


class PessoaLookupError(Exception):
    """Erro ao consultar os dados de uma pessoa (CPF ou CNPJ)."""

    def __init__(self, mensagem: str, codigo: Optional[str] = None):
        super().__init__(mensagem)
        self.codigo = codigo


def normalizar_documento(documento: str) -> str:
    """
    Remove a formatação de um CPF ou CNPJ, mantendo apenas caracteres
    alfanuméricos (o CNPJ pode conter letras a partir de julho de 2026).

    Args:
        documento: CPF ou CNPJ com ou sem máscara

    Returns:
        Documento sem pontuação, em caixa alta
    """
    return re.sub(r"[^0-9A-Za-z]", "", documento or "").upper()


class PessoaLookup(ABC):
    """
    Interface para consulta de dados de pessoas físicas e jurídicas.

    As implementações devem devolver um dicionário normalizado com as chaves:

    - ``nome``: razão social ou nome da pessoa física
    - ``logradouro``, ``numero``, ``complemento``, ``bairro``, ``cep``
    - ``cidade``, ``uf``
    - ``codigo_municipio_ibge``: código IBGE de 7 dígitos do município

    Para CNPJ, o dicionário também pode conter:

    - ``fantasia``: nome fantasia
    - ``simples_nacional``: ``True``/``False``/``None`` (optante pelo Simples)
    - ``situacao``: situação cadastral
    - ``porte``: porte da empresa
    """

    @abstractmethod
    def consultar_cpf(self, cpf: str) -> Dict[str, Any]:
        """Consulta um CPF e devolve o dicionário normalizado."""
        raise NotImplementedError

    @abstractmethod
    def consultar_cnpj(self, cnpj: str) -> Dict[str, Any]:
        """Consulta um CNPJ e devolve o dicionário normalizado."""
        raise NotImplementedError


class CpfCnpjComBrLookup(PessoaLookup):
    """
    Implementação de referência baseada na API da CPF.CNPJ.

    A API é consultada no formato::

        GET https://api.cpfcnpj.com.br/{token}/{pacote}/{documento}

    O token é vinculado ao IP de origem e informado no caminho da URL.
    Para testes, o token público ``5ae973d7a997af13f0aaf2bf60e65803`` devolve
    dados fictícios.
    """

    BASE_URL = "https://api.cpfcnpj.com.br"

    def __init__(
        self,
        token: str,
        *,
        pacote_cpf: int = 3,
        pacote_cnpj: int = 6,
        base_url: Optional[str] = None,
        timeout: int = 30,
        session: Optional[requests.Session] = None,
    ):
        """
        Inicializa a consulta.

        Args:
            token: Token da API (obtido no painel em API > Tokens)
            pacote_cpf: Pacote de CPF (1 devolve apenas nome; 3 inclui endereço)
            pacote_cnpj: Pacote de CNPJ (5 inclui endereço; 6 inclui Simples Nacional)
            base_url: URL base alternativa (opcional)
            timeout: Tempo máximo de espera de cada requisição, em segundos
            session: Sessão ``requests`` reutilizável (opcional)
        """
        if not token:
            raise ValueError("O token da API é obrigatório")

        self.token = token
        self.pacote_cpf = pacote_cpf
        self.pacote_cnpj = pacote_cnpj
        self.base_url = (base_url or self.BASE_URL).rstrip("/")
        self.timeout = timeout
        self.session = session or requests.Session()

    def consultar_cpf(self, cpf: str) -> Dict[str, Any]:
        documento = normalizar_documento(cpf)
        dados = self._consultar(self.pacote_cpf, documento)
        return self._normalizar_cpf(dados)

    def consultar_cnpj(self, cnpj: str) -> Dict[str, Any]:
        documento = normalizar_documento(cnpj)
        dados = self._consultar(self.pacote_cnpj, documento)
        return self._normalizar_cnpj(dados)

    def _consultar(self, pacote: int, documento: str) -> Dict[str, Any]:
        """Executa a requisição HTTP e devolve a resposta bruta em JSON."""
        url = f"{self.base_url}/{self.token}/{pacote}/{documento}"

        try:
            response = self.session.get(url, timeout=self.timeout)
            response.raise_for_status()
            dados = response.json()
        except requests.exceptions.RequestException as e:
            raise PessoaLookupError(f"Erro ao consultar a API CPF/CNPJ: {e}") from e
        except ValueError as e:
            raise PessoaLookupError(f"Resposta inválida da API CPF/CNPJ: {e}") from e

        if str(dados.get("status")) != "1":
            raise PessoaLookupError(
                dados.get("erro") or "Consulta não retornou status de sucesso",
                codigo=dados.get("erroCodigo"),
            )

        return dados

    @staticmethod
    def _normalizar_cpf(dados: Dict[str, Any]) -> Dict[str, Any]:
        """Normaliza a resposta de um CPF (pacotes 1 e 3)."""
        return {
            "tipo": "cpf",
            "documento": dados.get("cpf"),
            "nome": dados.get("nome"),
            "logradouro": dados.get("endereco"),
            "numero": dados.get("numero"),
            "complemento": dados.get("complemento"),
            "bairro": dados.get("bairro"),
            "cep": dados.get("cep"),
            "cidade": dados.get("cidade"),
            "uf": dados.get("uf"),
            "codigo_municipio_ibge": dados.get("ibge"),
            "nascimento": dados.get("nascimento"),
        }

    @staticmethod
    def _normalizar_cnpj(dados: Dict[str, Any]) -> Dict[str, Any]:
        """Normaliza a resposta de um CNPJ (pacotes 5 e 6)."""
        endereco = dados.get("matrizEndereco") or {}
        ibge = ((dados.get("ibge") or {}).get("cidade") or {}).get("ibge_id")

        optante = (dados.get("simplesNacional") or {}).get("optante")
        if optante is None:
            simples_nacional = None
        else:
            simples_nacional = str(optante).strip().lower() == "sim"

        return {
            "tipo": "cnpj",
            "documento": dados.get("cnpj"),
            "nome": dados.get("razao"),
            "fantasia": dados.get("fantasia"),
            "logradouro": endereco.get("logradouro"),
            "numero": endereco.get("numero"),
            "complemento": endereco.get("complemento"),
            "bairro": endereco.get("bairro"),
            "cep": endereco.get("cep"),
            "cidade": endereco.get("cidade"),
            "uf": endereco.get("uf"),
            "codigo_municipio_ibge": ibge,
            "simples_nacional": simples_nacional,
            "situacao": (dados.get("situacao") or {}).get("nome"),
            "porte": (dados.get("porte") or {}).get("descricao"),
        }
