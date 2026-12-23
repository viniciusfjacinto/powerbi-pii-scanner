"""
Núcleo do scanner: a partir de um link público de painel Power BI
("Publicar na web"), descobre o servidor, o modelo, as tabelas e as colunas,
e verifica se há colunas que expõem dados pessoais.

Importante: este módulo é de uso DEFENSIVO (auditoria do seu próprio painel).
Por padrão ele NÃO imprime valores reais. Quando faz uma verificação de amostra,
os valores são sempre MASCARADOS (ex.: ***.***.***-**). O objetivo é PROVAR
que há exposição, não extrair os dados das pessoas.
"""

import base64
import datetime
import gzip
import json
import re
import urllib.parse
import urllib.request

TIMEOUT = 60

# Servidores (clusters) mais comuns do Power BI, usados como tentativa
# caso não seja possível ler o cluster direto da página do painel.
CLUSTERS_CONHECIDOS = [
    "https://wabi-brazil-south-api.analysis.windows.net",
    "https://wabi-brazil-south-d-primary-api.analysis.windows.net",
    "https://wabi-paas-1-scus-api.analysis.windows.net",
    "https://wabi-west-europe-api.analysis.windows.net",
    "https://wabi-us-east2-api.analysis.windows.net",
    "https://wabi-north-europe-api.analysis.windows.net",
]


# ---------------------------------------------------------------------------
# Comunicação com a API pública
# ---------------------------------------------------------------------------
class LinkInvalido(ValueError):
    """O link não é de um painel publicado na web. A mensagem é para o usuário."""


def extrair_chave(link: str) -> str:
    """Extrai a 'resource key' de dentro do link ?r=... (base64 -> JSON -> k)."""
    partes = urllib.parse.urlsplit(link.strip())
    pedaco = urllib.parse.parse_qs(partes.query).get("r", [""])[0].replace(" ", "+")
    if not pedaco:
        if "/reports/" in partes.path or "/reportEmbed" in partes.path:
            raise LinkInvalido(
                "Este link é de um painel privado, que exige login. A ferramenta só analisa painéis "
                "publicados com “Publicar na web”, cujo link começa com https://app.powerbi.com/view?r=")
        raise LinkInvalido("Cole o link público completo do painel. "
                           "Ele começa com https://app.powerbi.com/view?r=")
    try:
        pedaco += "=" * (-len(pedaco) % 4)
        return json.loads(base64.b64decode(pedaco))["k"]
    except (ValueError, KeyError, TypeError):
        raise LinkInvalido("O link parece incompleto. Copie de novo o link inteiro do painel.") from None


def _request(url, chave, corpo=None):
    cabecalho = {
        "X-PowerBI-ResourceKey": chave,
        "Content-Type": "application/json",
        "Accept-Encoding": "gzip",
    }
    dados = json.dumps(corpo).encode() if corpo is not None else None
    pedido = urllib.request.Request(url, data=dados, headers=cabecalho)
    bruto = urllib.request.urlopen(pedido, timeout=TIMEOUT).read()
    if bruto[:2] == b"\x1f\x8b":
        bruto = gzip.decompress(bruto)
    return json.loads(bruto)


def resolver_api(link: str, chave: str) -> str:
    """Descobre em qual servidor (cluster) o painel está hospedado."""
    try:
        pagina = urllib.request.urlopen(link, timeout=TIMEOUT).read().decode(errors="ignore")
        m = re.search(r"resolvedClusterUri\s*=\s*'([^']+)'", pagina)
        if m:
            return m.group(1).rstrip("/").replace("-redirect", "-api")
    except Exception:
        pass
    # tentativa: achar um cluster que responda à metadata
    for base in CLUSTERS_CONHECIDOS:
        try:
            _request(f"{base}/public/reports/{chave}/modelsAndExploration"
                     "?preferReadOnlySession=true", chave)
            return base
        except Exception:
            continue
    raise RuntimeError("Não foi possível descobrir o servidor do painel.")


def obter_modelo(api: str, chave: str):
    info = _request(f"{api}/public/reports/{chave}/modelsAndExploration"
                    "?preferReadOnlySession=true", chave)
    modelo = info["models"][0]
    return modelo["id"], modelo.get("displayName", "")


def obter_esquema(api: str, chave: str, modelo_id: int):
    """Devolve a lista de tabelas, cada uma com suas colunas."""
    esq = _request(f"{api}/public/reports/conceptualschema", chave,
                   {"modelIds": [modelo_id], "userPreferredLocale": "pt-BR"})
    entidades = esq["schemas"][0]["schema"]["Entities"]
    tabelas = []
    for e in entidades:
        colunas = []
        for p in e.get("Properties", []):
            colunas.append({
                "nome": p["Name"],
                "medida": "Measure" in p,
                "oculta": bool(p.get("Hidden")),
            })
        tabelas.append({
            "nome": e["Name"],
            "oculta": bool(e.get("Hidden")),
            "auxiliar": _eh_tabela_auxiliar(e["Name"]),
            "colunas": colunas,
        })
    return tabelas


def _eh_tabela_auxiliar(nome: str) -> bool:
    return (nome.startswith("LocalDateTable_")
            or nome.startswith("DateTableTemplate_")
            or nome in ("__MEDICOES", "_DT_ATUALIZACAO"))


# ---------------------------------------------------------------------------
# Consultas de dados (sempre usadas para MASCARAR / CONTAR, nunca para expor)
# ---------------------------------------------------------------------------
def _coluna(alias, nome):
    return {"Column": {"Expression": {"SourceRef": {"Source": alias}}, "Property": nome}}


def _executar(api, chave, modelo_id, select, tabela, top):
    cmd = {"SemanticQueryDataShapeCommand": {
        "Query": {"Version": 2,
                  "From": [{"Name": "t", "Entity": tabela, "Type": 0}],
                  "Select": select},
        "Binding": {"Primary": {"Groupings": [{"Projections": list(range(len(select)))}]},
                    "DataReduction": {"DataVolume": 4,
                                      "Primary": {"Top": {"Count": top}}},
                    "Version": 1}}}
    corpo = {"version": "1.0.0", "modelId": modelo_id,
             "queries": [{"Query": {"Commands": [cmd]}, "QueryId": ""}],
             "cancelQueries": []}
    r = _request(f"{api}/public/reports/querydata?synchronous=true", chave, corpo)
    return r["results"][0]["result"]["data"]


def _ler_linhas(ds):
    """Decodifica o formato DSR do Power BI em uma lista de linhas (listas).

    Cada linha pode vir de três formas, às vezes misturadas:
      - inline: o valor aparece sob a chave da projeção (ex.: {"G0": "Parda"});
      - dicionário: um índice em C que aponta para ValueDicts[DN];
      - compressão: bit em Ø (nulo) ou em R (repete o valor da linha acima).
    """
    vd = ds.get("ValueDicts", {})
    linhas = ds.get("PH", [{}])[0].get("DM0", [])
    fmt, saida, anterior = None, [], None
    for ln in linhas:
        if "S" in ln:
            fmt = ln["S"]
        nulo = ln.get("Ø", 0)
        repete = ln.get("R", 0)
        c = iter(ln.get("C", []))
        linha = []
        for i, s in enumerate(fmt):
            if nulo >> i & 1:
                linha.append(None)
            elif repete >> i & 1:
                linha.append(anterior[i] if anterior else None)
            elif s["N"] in ln:                       # valor inline (ex.: G0)
                linha.append(ln[s["N"]])
            else:                                     # valor em C (talvez via dicionário)
                try:
                    x = next(c)
                except StopIteration:
                    x = None
                if "DN" in s and isinstance(x, int):
                    x = vd[s["DN"]][x]
                linha.append(x)
        saida.append(linha)
        anterior = linha
    return saida


def amostrar_coluna(api, chave, modelo_id, tabela, coluna, top=1000):
    """Lê uma amostra de UMA coluna. Uso interno: os valores só saem
    daqui mascarados (veja pii.verificar_coluna)."""
    sel = [{**_coluna("t", coluna), "Name": "v"}]
    data = _executar(api, chave, modelo_id, sel, tabela, top)
    return [linha[0] for linha in _ler_linhas(data["dsr"]["DS"][0])]


_TIPOS_DATA = (6, 7)       # tipos Date e DateTime no formato DSR


def _valor(v, tipo):
    """Datas chegam em milissegundos desde 1970; o resto passa como veio."""
    if tipo in _TIPOS_DATA and isinstance(v, (int, float)):
        d = datetime.datetime(1970, 1, 1) + datetime.timedelta(milliseconds=v)
        return d.strftime("%d/%m/%Y" if d.time() == datetime.time() else "%d/%m/%Y %H:%M")
    return v


def ler_tabela(api, chave, modelo_id, tabela, colunas, top=100):
    """Lê as primeiras linhas com as colunas pedidas, na ordem pedida. Linhas
    idênticas vêm agrupadas. Uso interno: os valores são CRUS e só podem sair
    pelo scanner.ver_tabela, que mascara.

    Cada valor é ligado à sua coluna pelo descritor da resposta. Se ele não
    permitir essa ligação, é erro: trocar colunas de lugar poderia mostrar um
    CPF sob o nome de uma coluna que não é mascarada."""
    sel = [{**_coluna("t", c), "Name": f"c{i}"} for i, c in enumerate(colunas)]
    data = _executar(api, chave, modelo_id, sel, tabela, top)
    ds = data["dsr"]["DS"][0]
    brutas = ds.get("PH", [{}])[0].get("DM0", [])
    if not brutas:
        return []
    campos = {d.get("Name"): d.get("Value") for d in data.get("descriptor", {}).get("Select", [])}
    formato = brutas[0].get("S", [])
    posicao = {s["N"]: i for i, s in enumerate(formato)}
    try:
        ordem = [posicao[campos[s["Name"]]] for s in sel]
    except KeyError:
        ordem = []
    if len(set(ordem)) != len(colunas) or any("S" in ln for ln in brutas[1:]):
        raise RuntimeError("Resposta em formato inesperado: não foi possível "
                           "associar os valores às colunas com segurança.")
    return [[_valor(linha[i], formato[i].get("T")) for i in ordem] for linha in _ler_linhas(ds)]


def contar_distinto(api, chave, modelo_id, tabela, coluna):
    """Conta quantos valores DISTINTOS a coluna tem (ex.: nº de CPFs únicos).
    Devolve um número, nunca os valores em si."""
    sel = [{"Aggregation": {"Expression": _coluna("t", coluna), "Function": 2}, "Name": "n"}]
    data = _executar(api, chave, modelo_id, sel, tabela, 1)
    linhas = _ler_linhas(data["dsr"]["DS"][0])
    return linhas[0][0] if linhas else None
