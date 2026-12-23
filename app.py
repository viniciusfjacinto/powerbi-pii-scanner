"""
Interface web (Streamlit) do powerbi-pii-scanner.

Cole o link público de um painel Power BI e veja as tabelas, as colunas e
quais delas parecem conter dados pessoais. A verificação de amostra é sempre
MASCARADA — a ferramenta comprova a exposição sem expor as pessoas.

Rodar:  streamlit run app.py
"""

from collections import Counter
from html import escape
from pathlib import Path

import streamlit as st

from powerbi_pii_scanner import demo, scanner

ROTULO = {
    "identificador": "Identificador (CPF, RG, código...)",
    "nome": "Nome",
    "contato": "Contato (e-mail, telefone)",
    "endereco": "Endereço",
    "nascimento": "Data de nascimento",
    "sensivel_lgpd": "Dado sensível (raça, saúde...)",
    "socioeconomico": "Renda e benefícios",
    "sexo_genero": "Sexo, gênero, nacionalidade",
}
LINHAS = 100        # máximo de linhas em "Dados da tabela"
SELO_GRAVIDADE = {
    "alta": '<span class="selo alta">▲ Alta</span>',
    "media": '<span class="selo media">● Média</span>',
}
SELO_OCULTA = '<span class="selo oculta">Oculta, mas acessível</span>'


# ---------------------------------------------------------------------------
# Blocos visuais. Nomes de tabelas e colunas vêm do painel analisado:
# tudo o que for texto de fora passa por escape().
# ---------------------------------------------------------------------------
def html(conteudo):
    # numa linha só: uma linha em branco faria o Markdown sair do modo HTML
    st.markdown(" ".join(conteudo.split()), unsafe_allow_html=True)


def numero(n):
    return f"{n:,}".replace(",", ".")


def cod(nome):
    # <span>, e não <code>: o Streamlit troca <code> por um bloco de código inteiro
    return f'<span class="cod">{escape(nome)}</span>'


def plural(n, um, varios):
    return um if n == 1 else varios


def cabecalho(inicio):
    html(f"""
    <div class="capa {'inicio' if inicio else ''}">
      <div>
        <h1>O que o seu painel público revela?</h1>
        <p>No Power BI, “Publicar na web” abre todo o modelo de dados a quem tem o link,
           e não só os gráficos. Veja quais colunas parecem conter dados pessoais.</p>
      </div>
      <div class="cpf" aria-hidden="true">***.***.***-**</div>
    </div>""")


def resumo(ctx, suspeitas):
    """suspeitas: lista de (tabela, coluna)."""
    total = sum(not c["medida"] for t in ctx["tabelas"] for c in t["colunas"])
    n = len(suspeitas)
    if n:
        frase = plural(n, "coluna parece conter dados pessoais", "colunas parecem conter dados pessoais")
    else:
        frase = "colunas com nome de dado pessoal"
    altas = sum(c["gravidade"] == "alta" for _, c in suspeitas)
    ocultas = sum(c["oculta"] or t["oculta"] for t, c in suspeitas)
    tabelas = len({t["nome"] for t, _ in suspeitas})
    selo_demo = '<span class="selo demo">Demonstração com dados fictícios</span>' if ctx.get("demo") else ""
    html(f"""
    <div class="painel-nome"><h2>{escape(ctx["nome_painel"] or "Painel sem nome")}</h2>{selo_demo}</div>
    <div class="resumo">
      <div class="principal {'exposto' if n else 'limpo'}">
        <div class="heroi">{numero(n)}</div>
        <div class="frase">{frase}<small>de {numero(total)} no modelo de dados</small></div>
      </div>
      <div class="tile"><span>Gravidade alta</span><b>{numero(altas)}</b></div>
      <div class="tile"><span>Ocultas, mas acessíveis</span><b>{numero(ocultas)}</b></div>
      <div class="tile"><span>Tabelas afetadas</span><b>{numero(tabelas)}</b></div>
    </div>""")
    if not n:
        st.info("A busca olha só o nome das colunas. Um nome genérico, como “Documento”, "
                "ainda pode esconder dados pessoais.")


def grafico_categorias(suspeitas):
    contagem = Counter(c["categoria"] for _, c in suspeitas).most_common()
    maior = contagem[0][1]
    linhas = "".join(
        f'<div class="barra" title="{escape(ROTULO.get(cat, cat))}: {q} {plural(q, "coluna", "colunas")}">'
        f'<span>{escape(ROTULO.get(cat, cat))}</span>'
        f'<div class="trilho"><i style="width:{q / maior * 100:.1f}%"></i><b>{q}</b></div></div>'
        for cat, q in contagem)
    html(f'<h3>Tipos de dado encontrados</h3><p class="nota">Colunas por tipo, em todo o painel</p>{linhas}')


def total_tabelas(ctx, listadas):
    total = len(ctx["tabelas"])
    afetadas = sum(t["suspeitas"] > 0 for t in ctx["tabelas"])
    fora = total - len(listadas)
    nota = f"{numero(afetadas)} com colunas suspeitas"
    if not afetadas:
        nota = "Nenhuma com colunas suspeitas"
    if fora:
        nota += f' · {numero(fora)} {plural(fora, "interna de data, fora da lista", "internas de data, fora da lista")}'
    html(f'<h3>{numero(total)} {plural(total, "tabela", "tabelas")} no painel</h3><p class="nota">{nota}</p>')


def lista_colunas(tab):
    dados = [c for c in tab["colunas"] if not c["medida"]]
    suspeitas = sorted((c for c in dados if c["categoria"]), key=lambda c: c["gravidade"] != "alta")
    outras = [c for c in dados if not c["categoria"]]
    medidas = [c for c in tab["colunas"] if c["medida"]]
    if suspeitas:
        html('<div class="colunas">' + "".join(
            f'<div class="coluna">{cod(c["nome"])}'
            f'<span class="tipo">{escape(ROTULO.get(c["categoria"], c["categoria"]))}</span>'
            f'<span class="selos">{SELO_OCULTA if c["oculta"] or tab["oculta"] else ""}'
            f'{SELO_GRAVIDADE[c["gravidade"]]}</span></div>'
            for c in suspeitas) + "</div>")
    else:
        html('<p class="nota">Nenhuma coluna desta tabela tem nome de dado pessoal.</p>')
    for titulo, grupo in (("Sem sinal de dado pessoal", outras), ("Medidas", medidas)):
        if grupo:
            html(f'<p class="demais"><b>{titulo}:</b> '
                 + " ".join(f'{cod(c["nome"])}' for c in grupo) + "</p>")


def resultado_amostra(achados):
    falhas = [a for a in achados if a.get("erro")]
    lidas = [a for a in achados if not a.get("erro")]
    if falhas:
        st.warning(
            f"**{len(falhas)} de {len(achados)} coluna(s) não puderam ser verificadas.** "
            "Isso não significa que estejam seguras: tente de novo.\n\n"
            + "\n".join(f"- `{a['coluna']}`: {a['erro']}" for a in falhas))
    if not lidas:
        return

    com_cpf = max((a for a in lidas if a.get("cpf_validos")), key=lambda a: a["cpf_validos"], default=None)
    if com_cpf:
        distintos = com_cpf.get("distintos_no_painel")
        destaque, texto = (
            (distintos, "valores distintos") if distintos is not None
            else (com_cpf["cpf_validos"], "CPFs válidos na amostra"))
        html(f"""
        <div class="prova"><b>{numero(destaque)}</b>
          <div>{texto} em {cod(com_cpf["coluna"])}, ao alcance de qualquer pessoa com o link.
          <small>Na amostra, {numero(com_cpf["cpf_validos"])} de {numero(com_cpf["preenchidos"])}
          valores preenchidos são CPFs válidos.</small></div></div>""")

    linhas = ""
    for a in lidas:
        if a.get("erro_contagem"):
            distintos = "não foi possível contar"
        elif a.get("distintos_no_painel") is not None:
            distintos = numero(a["distintos_no_painel"])
        else:
            distintos = "–"
        linhas += (
            f'<tr><td>{cod(a["coluna"])}</td>'
            f'<td class="mascara">{escape(a["exemplo_mascarado"] or "(vazio)")}</td>'
            f'<td class="num">{numero(a["preenchidos"])} de {numero(a["amostra"])}</td>'
            f'<td class="num">{numero(a["cpf_validos"]) if a.get("cpf_validos") else "–"}</td>'
            f'<td class="num">{distintos}</td></tr>')
    nota = ("Valores e contagens fictícios, só para demonstração." if st.session_state.ctx.get("demo")
            else "Os valores são mascarados antes de chegar à tela. As contagens são reais.")
    html(f"""
    <div class="rolagem"><table class="amostra"><thead><tr><th>Coluna</th><th>Exemplo mascarado</th>
      <th class="num">Preenchidos na amostra</th><th class="num">CPFs válidos</th>
      <th class="num">Distintos no painel</th></tr></thead><tbody>{linhas}</tbody></table></div>
    <p class="nota">{nota}</p>""")


def dados_tabela(dados):
    if not dados["linhas"]:
        html('<p class="nota">A tabela não devolveu nenhuma linha.</p>')
        return
    pelo_conteudo = [c for c in dados["colunas"] if c["mascarada_por"] == "conteudo"]
    if pelo_conteudo:
        lista = ", ".join(f'{cod(c["nome"])} ({escape(ROTULO.get(c["categoria"], c["categoria"]))})'
                          for c in pelo_conteudo)
        html(f'<div class="aviso">Mascaradas também pelo conteúdo, embora o nome não indique: {lista}</div>')
    titulos = "".join(
        f'<th>{escape(c["nome"])}{"<small>mascarada</small>" if c["categoria"] else ""}</th>'
        for c in dados["colunas"])
    linhas = "".join(
        "<tr>" + "".join(f'<td class="{"mascara" if c["categoria"] else ""}">{escape(v)}</td>'
                         for c, v in zip(dados["colunas"], linha)) + "</tr>"
        for linha in dados["linhas"])
    n = len(dados["linhas"])
    html(f"""
    <div class="rolagem alta-fixa" tabindex="0"><table class="amostra dados">
      <thead><tr>{titulos}</tr></thead><tbody>{linhas}</tbody></table></div>
    <p class="nota">{numero(n)} {plural(n, "linha", "linhas")}. Linhas idênticas aparecem uma vez só.
      A detecção é automática: confira antes de projetar ou compartilhar.</p>""")


def como_corrigir():
    html("""
    <h3>Como corrigir</h3>
    <ol class="passos">
      <li><b>Remova a publicação</b>Exclua o código de inserção. Ocultar colunas ou páginas não resolve.</li>
      <li><b>Exija login</b>Compartilhe pela organização, com controle de acesso.</li>
      <li><b>Tire os dados do modelo</b>Agregue antes de publicar e remova CPF, nome e até hashes de CPF.</li>
      <li><b>Avise o Encarregado</b>Se houve exposição, avalie a comunicação à ANPD.</li>
    </ol>""")


# ---------------------------------------------------------------------------
# Página
# ---------------------------------------------------------------------------
def abrir(ctx):
    st.session_state.ctx = ctx
    st.session_state.amostras = {}      # tabela -> achados (já mascarados)
    st.session_state.dados = {}         # tabela -> linhas (já mascaradas)


st.set_page_config(page_title="Scanner de dados pessoais em painéis Power BI", page_icon="🔎", layout="wide")
estilo = (Path(__file__).parent / "estilo.css").read_text(encoding="utf-8")
html(f"<style>{estilo}</style>")

capa = st.empty()       # preenchida no fim, quando se sabe se há resultado

with st.form("analise", border=False):
    c_link, c_analisar, c_demo = st.columns([6, 2, 2], vertical_alignment="bottom")
    link = c_link.text_input("Link do painel", placeholder="https://app.powerbi.com/view?r=...").strip()
    analisar = c_analisar.form_submit_button("Analisar painel", type="primary", use_container_width=True)
    ver_demo = c_demo.form_submit_button("Ver demonstração", use_container_width=True)
html('<p class="nota">Use apenas em painéis que você administra ou tem autorização para auditar.</p>')

if ver_demo:
    abrir(demo.contexto())
elif analisar:
    st.session_state.pop("ctx", None)
    if "r=" not in link:
        st.error("Cole o link público completo do painel. Ele começa com https://app.powerbi.com/view?r=")
    else:
        with st.spinner("Lendo a estrutura do painel (sem baixar dados)..."):
            try:
                abrir(scanner.inspecionar(link))
            except Exception as e:
                st.error(f"Não foi possível analisar o painel: {e}")

ctx = st.session_state.get("ctx")
with capa:
    cabecalho(inicio=not ctx)
if ctx:
    suspeitas = [(t, c) for t in ctx["tabelas"] for c in t["colunas"] if c["categoria"] and not c["medida"]]
    resumo(ctx, suspeitas)

    # tabelas internas de data só aparecem se pedidas ou se tiverem algo suspeito
    auxiliares = any(t["auxiliar"] and not t["suspeitas"] for t in ctx["tabelas"])
    if suspeitas:
        c_tipos, c_tabela = st.columns([2, 3], gap="medium")
        with c_tipos.container(key="cartao_tipos"):
            grafico_categorias(suspeitas)
    else:
        c_tabela = st.container()

    with c_tabela.container(key="cartao_tabela"):
        mostrar_aux = auxiliares and st.session_state.get("mostrar_aux", False)
        tabelas = sorted((t for t in ctx["tabelas"] if mostrar_aux or not t["auxiliar"] or t["suspeitas"]),
                         key=lambda t: -t["suspeitas"])
        por_nome = {t["nome"]: t for t in tabelas}
        total_tabelas(ctx, tabelas)
        sel = st.selectbox(
            "Escolha a tabela", list(por_nome),
            format_func=lambda n: (f"{n} ({por_nome[n]['suspeitas']} "
                                   f"{plural(por_nome[n]['suspeitas'], 'suspeita', 'suspeitas')})"
                                   if por_nome[n]["suspeitas"] else n))
        if sel:
            lista_colunas(por_nome[sel])
        if auxiliares:
            st.checkbox("Mostrar tabelas internas de data", key="mostrar_aux")

    if sel and por_nome[sel]["suspeitas"]:
        with st.container(key="cartao_amostra"):
            amostras = st.session_state.setdefault("amostras", {})
            html(f'<h3>A exposição é real?</h3><p class="nota">Lê uma amostra de '
                 f'{cod(sel)} e mostra o resultado sempre mascarado.</p>')
            if st.button("Verificar amostra mascarada", type="primary"):
                with st.spinner("Lendo amostra e mascarando..."):
                    amostras[sel] = scanner.verificar_tabela(ctx, sel)
            if sel in amostras:
                resultado_amostra(amostras[sel])

    if sel and any(not c["medida"] for c in por_nome[sel]["colunas"]):
        with st.container(key="cartao_dados"):
            dados = st.session_state.setdefault("dados", {})
            html(f'<h3>Dados da tabela</h3><p class="nota">Mostra até {LINHAS} linhas de {cod(sel)} '
                 'com todas as colunas. As que têm dados pessoais saem mascaradas.</p>')
            if st.button("Ver dados da tabela"):
                dados.pop(sel, None)
                with st.spinner("Lendo linhas e mascarando..."):
                    try:
                        dados[sel] = scanner.ver_tabela(ctx, sel, LINHAS)
                    except Exception as e:
                        st.error(f"Não foi possível ler a tabela: {e}")
            if sel in dados:
                dados_tabela(dados[sel])

    if suspeitas:
        with st.container(key="cartao_corrigir"):
            como_corrigir()
