"""
Exemplo de uso do preenchimento automático do tomador a partir de CPF/CNPJ.

O recurso é opcional: quem preferir continua montando o objeto Tomador na mão.
Este exemplo usa o token público de testes da CPF.CNPJ, que devolve dados
fictícios e não consome créditos.
"""

from nfse import CpfCnpjComBrLookup, PessoaLookupError, TomadorResolver

TOKEN_TESTES = "5ae973d7a997af13f0aaf2bf60e65803"


def main():
    lookup = CpfCnpjComBrLookup(token=TOKEN_TESTES, pacote_cpf=3, pacote_cnpj=6)
    resolver = TomadorResolver(lookup)

    try:
        tomador = resolver.por_documento("11.222.333/0001-81")
    except PessoaLookupError as e:
        print(f"Não foi possível consultar o documento: {e}")
        return

    print("Tomador preenchido a partir do documento:")
    print(f"  CPF/CNPJ: {tomador.cpf_cnpj}")
    print(f"  Razão social: {tomador.razao_social}")
    print(f"  Nome fantasia: {tomador.nome_fantasia}")

    if tomador.endereco:
        endereco = tomador.endereco
        print("  Endereço:")
        print(f"    Logradouro: {endereco.logradouro}, {endereco.numero}")
        print(f"    Bairro: {endereco.bairro}")
        print(f"    Município (IBGE): {endereco.codigo_municipio}")
        print(f"    UF: {endereco.uf}")
        print(f"    CEP: {endereco.cep}")

    # O objeto tomador já pode ser passado direto para o DPS na emissão da nota.


if __name__ == "__main__":
    main()
