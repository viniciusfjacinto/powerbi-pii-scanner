"""
Orquestra o scan completo de um painel: link -> servidor -> modelo ->
tabelas/colunas -> colunas suspeitas de dado pessoal.
"""

from . import core, pii


def marcar_suspeitas(tabelas):
    """Classifica cada coluna e conta as suspeitas de cada tabela."""
    for t in tabelas:
        t["suspeitas"] = 0
        for c in t["colunas"]:
            cat, grav = pii.classificar_coluna(c["nome"])
            c["categoria"], c["gravidade"] = cat, grav
            if cat and not c["medida"]:
                t["suspeitas"] += 1
    return tabelas


def inspecionar(link: str):
    """Só descobre a estrutura (servidor, modelo, tabelas e colunas) e
    marca as colunas suspeitas. NÃO lê nenhum dado real."""
    chave = core.extrair_chave(link)
    api = core.resolver_api(link, chave)
    modelo_id, nome_painel = core.obter_modelo(api, chave)
    tabelas = marcar_suspeitas(core.obter_esquema(api, chave, modelo_id))

    return {
        "api": api,
        "chave": chave,
        "modelo_id": modelo_id,
        "nome_painel": nome_painel,
        "tabelas": tabelas,
    }


def ver_tabela(ctx, tabela, top=100):
    """Primeiras linhas da tabela com todas as colunas (menos medidas). As que
    têm dado pessoal, pelo nome ou pelo conteúdo, já saem daqui MASCARADAS."""
    fonte = ctx.get("fonte", core)
    tab = next(t for t in ctx["tabelas"] if t["nome"] == tabela)
    nomes = [c["nome"] for c in tab["colunas"] if not c["medida"]]
    if not nomes:
        return {"colunas": [], "linhas": []}
    categorias = {c["nome"]: c["categoria"] for c in tab["colunas"]}
    brutas = fonte.ler_tabela(ctx["api"], ctx["chave"], ctx["modelo_id"], tabela, nomes, top)

    colunas, prontas = [], []
    for i, nome in enumerate(nomes):
        valores = [linha[i] for linha in brutas]
        categoria, origem = categorias[nome], "nome"
        if not categoria:
            categoria = pii.detectar_conteudo(nome, valores)
            origem = "conteudo" if categoria else None
        colunas.append({"nome": nome, "categoria": categoria, "mascarada_por": origem})
        prontas.append([pii.mascarar(v, categoria) if categoria or v is None else str(v)
                        for v in valores])
    return {"colunas": colunas, "linhas": [list(linha) for linha in zip(*prontas)]}


def verificar_tabela(ctx, tabela, top=1000, apenas_suspeitas=True, contar=True):
    """Para as colunas suspeitas de uma tabela, lê uma amostra e devolve
    um resumo MASCARADO que comprova (ou não) a exposição."""
    fonte = ctx.get("fonte", core)      # a demonstração traz a sua própria
    tab = next(t for t in ctx["tabelas"] if t["nome"] == tabela)
    achados = []
    for c in tab["colunas"]:
        if c["medida"]:
            continue
        if apenas_suspeitas and not c["categoria"]:
            continue
        try:
            amostra = fonte.amostrar_coluna(ctx["api"], ctx["chave"],
                                            ctx["modelo_id"], tabela, c["nome"], top)
        except Exception as e:
            achados.append({"coluna": c["nome"], "erro": str(e)[:120]})
            continue
        resumo = pii.verificar_coluna(amostra, c["categoria"])
        resumo["coluna"] = c["nome"]
        resumo["categoria"] = c["categoria"]
        resumo["gravidade"] = c["gravidade"]
        if contar and c["categoria"] in ("identificador", "nome"):
            # a contagem é um extra: se falhar, não descarta a amostra já lida
            try:
                resumo["distintos_no_painel"] = fonte.contar_distinto(
                    ctx["api"], ctx["chave"], ctx["modelo_id"], tabela, c["nome"])
            except Exception as e:
                resumo["erro_contagem"] = str(e)[:120]
        achados.append(resumo)
    return achados
