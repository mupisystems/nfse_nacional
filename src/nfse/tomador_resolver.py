"""
Preenchimento opcional do tomador da nota a partir do CPF/CNPJ.

O ``TomadorResolver`` recebe qualquer implementação de ``PessoaLookup`` e
devolve um objeto ``Tomador`` (com ``Endereco``) já preenchido, pronto para
ser usado no ``DPS``. O recurso é totalmente opcional: quem não quiser
consultar dados externos continua montando o ``Tomador`` manualmente.
"""

from typing import Any, Dict, Optional

from .models import Endereco, Tomador
from .pessoa_lookup import PessoaLookup, PessoaLookupError, normalizar_documento


class TomadorResolver:
    """Monta um ``Tomador`` a partir de um documento consultado."""

    def __init__(self, lookup: PessoaLookup):
        """
        Args:
            lookup: Implementação de ``PessoaLookup`` usada para a consulta
        """
        self.lookup = lookup

    def por_cpf(self, cpf: str) -> Tomador:
        """Consulta um CPF e devolve o ``Tomador`` preenchido."""
        dados = self.lookup.consultar_cpf(cpf)
        return self._montar_tomador(normalizar_documento(cpf), dados)

    def por_cnpj(self, cnpj: str) -> Tomador:
        """Consulta um CNPJ e devolve o ``Tomador`` preenchido."""
        dados = self.lookup.consultar_cnpj(cnpj)
        return self._montar_tomador(normalizar_documento(cnpj), dados)

    def por_documento(self, documento: str) -> Tomador:
        """
        Consulta um CPF ou CNPJ decidindo o tipo pelo número de caracteres
        (11 para CPF, 14 para CNPJ).

        Raises:
            PessoaLookupError: Se o documento não tiver 11 ou 14 caracteres
        """
        limpo = normalizar_documento(documento)
        if len(limpo) == 11:
            return self.por_cpf(limpo)
        if len(limpo) == 14:
            return self.por_cnpj(limpo)
        raise PessoaLookupError(
            f"Documento inválido: esperado 11 (CPF) ou 14 (CNPJ) caracteres, recebido {len(limpo)}"
        )

    def _montar_tomador(self, documento: str, dados: Dict[str, Any]) -> Tomador:
        return Tomador(
            cpf_cnpj=documento,
            razao_social=dados.get("nome"),
            nome_fantasia=dados.get("fantasia"),
            endereco=self._montar_endereco(dados),
        )

    @staticmethod
    def _montar_endereco(dados: Dict[str, Any]) -> Optional[Endereco]:
        """
        Monta o ``Endereco`` quando há dados de endereço na consulta.

        Retorna ``None`` quando o pacote consultado não devolve endereço
        (por exemplo, o pacote 1 de CPF, que traz apenas o nome).
        """
        if not (dados.get("logradouro") or dados.get("cep")):
            return None

        return Endereco(
            logradouro=dados.get("logradouro") or "",
            numero=dados.get("numero") or "",
            bairro=dados.get("bairro") or "",
            codigo_municipio=dados.get("codigo_municipio_ibge") or "",
            uf=dados.get("uf") or "",
            cep=dados.get("cep") or "",
            complemento=dados.get("complemento"),
        )
