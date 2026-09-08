"""
Testes do preenchimento opcional do tomador a partir de CPF/CNPJ.
"""

from unittest.mock import Mock

import pytest
import requests

from src.nfse.models import Tomador
from src.nfse.pessoa_lookup import (
    CpfCnpjComBrLookup,
    PessoaLookup,
    PessoaLookupError,
    normalizar_documento,
)
from src.nfse.tomador_resolver import TomadorResolver


def _resposta_fake(json_data, ok=True):
    """Cria um objeto parecido com requests.Response para os testes."""
    resposta = Mock()
    resposta.json.return_value = json_data
    if ok:
        resposta.raise_for_status.return_value = None
    else:
        resposta.raise_for_status.side_effect = requests.exceptions.HTTPError("500")
    return resposta


class TestNormalizarDocumento:
    def test_remove_mascara_cpf(self):
        assert normalizar_documento("123.456.789-09") == "12345678909"

    def test_remove_mascara_cnpj(self):
        assert normalizar_documento("12.345.678/0001-90") == "12345678000190"

    def test_cnpj_alfanumerico_em_caixa_alta(self):
        assert normalizar_documento("12abc678/0001-90") == "12ABC678000190"


class TestTomadorResolver:
    def test_por_cpf_preenche_tomador(self):
        lookup = Mock(spec=PessoaLookup)
        lookup.consultar_cpf.return_value = {
            "nome": "Fulano de Tal",
            "logradouro": "Rua das Flores",
            "numero": "100",
            "complemento": "Apto 2",
            "bairro": "Centro",
            "cep": "01000-000",
            "cidade": "São Paulo",
            "uf": "SP",
            "codigo_municipio_ibge": "3550308",
        }

        resolver = TomadorResolver(lookup)
        tomador = resolver.por_cpf("123.456.789-09")

        lookup.consultar_cpf.assert_called_once_with("123.456.789-09")
        assert isinstance(tomador, Tomador)
        assert tomador.cpf_cnpj == "12345678909"
        assert tomador.razao_social == "Fulano de Tal"
        assert tomador.nome_fantasia is None
        assert tomador.endereco is not None
        assert tomador.endereco.logradouro == "Rua das Flores"
        assert tomador.endereco.codigo_municipio == "3550308"
        assert tomador.endereco.complemento == "Apto 2"

    def test_por_cnpj_preenche_tomador(self):
        lookup = Mock(spec=PessoaLookup)
        lookup.consultar_cnpj.return_value = {
            "nome": "Empresa Exemplo Ltda",
            "fantasia": "Exemplo",
            "logradouro": "Avenida Central",
            "numero": "500",
            "complemento": None,
            "bairro": "Industrial",
            "cep": "02000-000",
            "cidade": "São Paulo",
            "uf": "SP",
            "codigo_municipio_ibge": "3550308",
        }

        resolver = TomadorResolver(lookup)
        tomador = resolver.por_cnpj("12.345.678/0001-90")

        assert tomador.cpf_cnpj == "12345678000190"
        assert tomador.razao_social == "Empresa Exemplo Ltda"
        assert tomador.nome_fantasia == "Exemplo"
        assert tomador.endereco.uf == "SP"

    def test_endereco_ausente_gera_tomador_sem_endereco(self):
        lookup = Mock(spec=PessoaLookup)
        lookup.consultar_cpf.return_value = {"nome": "Somente Nome"}

        resolver = TomadorResolver(lookup)
        tomador = resolver.por_cpf("12345678909")

        assert tomador.razao_social == "Somente Nome"
        assert tomador.endereco is None

    def test_por_documento_roteia_cpf(self):
        lookup = Mock(spec=PessoaLookup)
        lookup.consultar_cpf.return_value = {"nome": "Fulano"}

        resolver = TomadorResolver(lookup)
        resolver.por_documento("123.456.789-09")

        lookup.consultar_cpf.assert_called_once()
        lookup.consultar_cnpj.assert_not_called()

    def test_por_documento_roteia_cnpj(self):
        lookup = Mock(spec=PessoaLookup)
        lookup.consultar_cnpj.return_value = {"nome": "Empresa"}

        resolver = TomadorResolver(lookup)
        resolver.por_documento("12.345.678/0001-90")

        lookup.consultar_cnpj.assert_called_once()
        lookup.consultar_cpf.assert_not_called()

    def test_por_documento_invalido(self):
        resolver = TomadorResolver(Mock(spec=PessoaLookup))
        with pytest.raises(PessoaLookupError):
            resolver.por_documento("123")


class TestCpfCnpjComBrLookup:
    def test_token_obrigatorio(self):
        with pytest.raises(ValueError):
            CpfCnpjComBrLookup("")

    def test_consultar_cpf_normaliza_pacote_3(self):
        session = Mock()
        session.get.return_value = _resposta_fake(
            {
                "status": 1,
                "cpf": "12345678909",
                "nome": "Fulano de Tal",
                "endereco": "Rua das Flores",
                "numero": "100",
                "complemento": "Apto 2",
                "bairro": "Centro",
                "cep": "01000-000",
                "cidade": "São Paulo",
                "uf": "SP",
                "ibge": "3550308",
            }
        )

        lookup = CpfCnpjComBrLookup("token-teste", session=session)
        dados = lookup.consultar_cpf("123.456.789-09")

        url_chamada = session.get.call_args[0][0]
        assert url_chamada == "https://api.cpfcnpj.com.br/token-teste/3/12345678909"
        assert dados["nome"] == "Fulano de Tal"
        assert dados["logradouro"] == "Rua das Flores"
        assert dados["codigo_municipio_ibge"] == "3550308"

    def test_consultar_cnpj_normaliza_pacote_6(self):
        session = Mock()
        session.get.return_value = _resposta_fake(
            {
                "status": 1,
                "cnpj": "12345678000190",
                "tipo": "MATRIZ",
                "razao": "Empresa Exemplo Ltda",
                "fantasia": "Exemplo",
                "matrizEndereco": {
                    "cep": "02000-000",
                    "logradouro": "Avenida Central",
                    "numero": "500",
                    "complemento": "Sala 3",
                    "bairro": "Industrial",
                    "cidade": "São Paulo",
                    "uf": "SP",
                },
                "ibge": {"cidade": {"ibge_id": "3550308"}},
                "simplesNacional": {"optante": "Sim"},
                "situacao": {"nome": "ATIVA"},
                "porte": {"descricao": "ME"},
            }
        )

        lookup = CpfCnpjComBrLookup("token-teste", session=session)
        dados = lookup.consultar_cnpj("12.345.678/0001-90")

        assert dados["nome"] == "Empresa Exemplo Ltda"
        assert dados["fantasia"] == "Exemplo"
        assert dados["logradouro"] == "Avenida Central"
        assert dados["codigo_municipio_ibge"] == "3550308"
        assert dados["simples_nacional"] is True
        assert dados["situacao"] == "ATIVA"
        assert dados["porte"] == "ME"

    def test_simples_nacional_nao_optante(self):
        session = Mock()
        session.get.return_value = _resposta_fake(
            {
                "status": 1,
                "cnpj": "12345678000190",
                "razao": "Empresa",
                "matrizEndereco": {"logradouro": "Rua X"},
                "ibge": {"cidade": {"ibge_id": "3550308"}},
                "simplesNacional": {"optante": "Nao"},
            }
        )

        lookup = CpfCnpjComBrLookup("token-teste", session=session)
        dados = lookup.consultar_cnpj("12345678000190")

        assert dados["simples_nacional"] is False

    def test_status_zero_gera_excecao(self):
        session = Mock()
        session.get.return_value = _resposta_fake(
            {"status": 0, "erro": "Documento não encontrado", "erroCodigo": "12"}
        )

        lookup = CpfCnpjComBrLookup("token-teste", session=session)
        with pytest.raises(PessoaLookupError) as exc:
            lookup.consultar_cpf("00000000000")

        assert exc.value.codigo == "12"
        assert "não encontrado" in str(exc.value)

    def test_erro_http_gera_excecao(self):
        session = Mock()
        session.get.return_value = _resposta_fake({}, ok=False)

        lookup = CpfCnpjComBrLookup("token-teste", session=session)
        with pytest.raises(PessoaLookupError):
            lookup.consultar_cpf("12345678909")

    def test_integra_com_tomador_resolver(self):
        session = Mock()
        session.get.return_value = _resposta_fake(
            {
                "status": 1,
                "cnpj": "12345678000190",
                "razao": "Empresa Exemplo Ltda",
                "fantasia": "Exemplo",
                "matrizEndereco": {
                    "cep": "02000-000",
                    "logradouro": "Avenida Central",
                    "numero": "500",
                    "bairro": "Industrial",
                    "cidade": "São Paulo",
                    "uf": "SP",
                },
                "ibge": {"cidade": {"ibge_id": "3550308"}},
            }
        )

        resolver = TomadorResolver(CpfCnpjComBrLookup("token-teste", session=session))
        tomador = resolver.por_documento("12.345.678/0001-90")

        assert tomador.razao_social == "Empresa Exemplo Ltda"
        assert tomador.endereco.codigo_municipio == "3550308"
        assert tomador.endereco.cep == "02000-000"
