"""
Regras para (1) reconhecer colunas que provavelmente contêm dados pessoais,
(2) validar CPF/CNPJ e (3) mascarar valores para exibição segura.
"""

import re
import unicodedata

# ---------------------------------------------------------------------------
# Classificação pelo NOME da coluna
# ---------------------------------------------------------------------------
# As regras rodam sobre o nome normalizado (veja _normalizar): minúsculo, sem
# acento e com as palavras separadas por "_". Não use \b aqui: para o regex o
# "_" faz parte da palavra, então \bcpf\b não encontra "cpf_aluno".
_INI = r"(?:^|_)"
_FIM = r"(?=_|$)"
_DE = r"(?:_d[aeo]s?)?_"      # "_", "_do_", "_da_", "_dos_"...

_PESSOA = (
    r"(?:alun[oa]|estudante|discente|docente|professora?|pessoa|mae|pai|"
    r"filh[oa]|conjuge|responsavel|servidora?|funcionari[oa]|colaboradora?|"
    r"trabalhadora?|benefic(?:iari[oa])?|bolsista|candidat[oa]|participante|"
    r"inscrit[oa]|titular|dependente|usuari[oa]|cliente|paciente|cidadao?|"
    r"diretora?|gestora?|coordenadora?|orientadora?|tutora?|reitora?|autora?|soci[oa]|"
    r"proprietari[oa])"
)

# "Nome de <isto>" não é nome de pessoa.
_NAO_PESSOA = (
    r"(?:escola|entidade|instituicao|ies|mantenedora|universidade|faculdade|"
    r"campus|polo|municipio|cidade|uf|estado|pais|regiao|microrregiao|"
    r"mesorregiao|distrito|curso|disciplina|turma|etapa|modalidade|nivel|grau|"
    r"area|eixo|programa|projeto|acao|edital|orgao|unidade|secretaria|"
    r"departamento|setor|cargo|funcao|rede|tipo|categoria|produto|"
    r"empresa|fantasia|razao|banco|sistema|arquivo|tabela|coluna|campo|medida|"
    r"indicador|relatorio|painel|pagina|fonte|ano|mes|dia|semana)"
)

# Contagens ("QTD_MATRICULA", "Total de beneficiários") não identificam ninguém.
# "NU_MATRICULA", no singular, é o número da matrícula de alguém e fica de fora.
# Exceção: a quantidade de salários mínimos é a renda da pessoa.
_RX_CONTAGEM = (
    _INI + r"(?:qtd?|qtde|qtdd|qnt|qntd|quantidades?|quantitativo|contagem)" + _FIM + r"(?!.*salario)"
    r"|^(?:total|numero|num|nu|n)" + _DE + r"(?:matricula|" + _PESSOA + r")(?:e?s)" + _FIM
)

# Cada regra: (categoria, gravidade, regex no nome normalizado).
# A primeira que casar vence.
REGRAS = [
    ("identificador",  "alta",  r"cpf|cnpj"),
    ("identificador",  "alta",  _INI + r"(?:rg|nis|pis(?!_cofins)|pasep|cns|cnh|passaporte)" + _FIM),
    ("identificador",  "alta",  r"titulo(?:_d[eo])?_?eleitor"),
    ("identificador",  "media", _INI + r"matriculas?" + _FIM),
    ("identificador",  "media", _INI + r"(?:id|cod|co|cd|codigo|sk)" + _DE + _PESSOA + _FIM),
    ("identificador",  "media", _INI + r"(?:id|cod)" + _PESSOA + _FIM + r"|sk_?benefic"),
    ("contato",        "alta",  r"e_?mail|telefone|celular|whatsapp|contato|" + _INI + r"fones?" + _FIM),
    ("endereco",       "alta",  r"endereco|logradouro|bairro|complemento|num_?casa|" + _INI + r"cep" + _FIM),
    ("nascimento",     "alta",  r"nascimento|nasc" + _FIM),
    ("sensivel_lgpd",  "alta",  _INI + r"(?:racas?|cid|filiacao)" + _FIM + r"|corraca|racacor"),
    ("sensivel_lgpd",  "alta",  _INI + r"cor(?:$|_(?:raca|etnia|pele)" + _FIM + "|" + _DE + _PESSOA + _FIM + ")"),
    ("sensivel_lgpd",  "alta",  r"etnia|religi|(?:orientacao|opcao)_?sexual|deficien|transtorno|"
                                r"superdota|saude|diagnost|gravidez|gravida(?!de)"),
    # "Orientação" sozinha pode ser a sexual; "orientação pedagógica" não é
    ("sensivel_lgpd",  "media", _INI + r"orientacao(?:$|" + _DE + _PESSOA + _FIM + ")"),
    ("socioeconomico", "media", _INI + r"renda|salari|benefic|valor_?receb|remunera|vulnerab"),
    ("sexo_genero",    "media", _INI + r"(?:sexo|genero)|nacionalidade"),
]

GRAVIDADE_ORDEM = {"alta": 2, "media": 1, None: 0}

_RX_NOME = _INI + r"(?:nome(?!ac|ad|nc)|nm" + _FIM + ")"   # exceto nomeação, nomeado, nomenclatura
# Prefixo "NO_" (nome) dos dados do MEC/Inep. Exige o "_" original para não
# confundir com a preposição ("No prazo").
_RX_NO = r"(?:^|[.\s\[(])no_"


def _normalizar(nome: str) -> str:
    """'CPFAluno', 'CPF do Aluno' e 'CPF_ALUNO' viram palavras separadas por '_'."""
    s = re.sub(r"[º°ª]", "", nome)                         # "Nº" não é o prefixo NO_
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"([a-z])([A-Z])", r"\1_\2", s)              # dataNasc -> data_Nasc
    s = re.sub(r"([A-Z])([A-Z][a-z]{2})", r"\1_\2", s)      # CPFAluno -> CPF_Aluno
    s = re.sub(r"(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])", "_", s)  # rg2 -> rg_2
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def classificar_coluna(nome: str):
    """Devolve (categoria, gravidade) ou (None, None) se não parecer dado pessoal."""
    n = _normalizar(nome)
    if re.search(_RX_CONTAGEM, n):
        return None, None
    tem_nome = re.search(_RX_NOME, n)
    tem_no = re.search(_RX_NO, nome.lower())
    de_pessoa = re.search(_INI + _PESSOA + _FIM + r"|dos_pais" + _FIM, n)
    if (tem_nome or tem_no) and de_pessoa and not re.search(r"cpf|cnpj", n):
        return "nome", "alta"

    for categoria, gravidade, rx in REGRAS:
        if re.search(rx, n):
            return categoria, gravidade

    # "NOME" sem dizer de quem: na dúvida, sinaliza.
    if not re.search(_INI + _NAO_PESSOA + _FIM, n):
        if tem_nome:
            return "nome", "alta"
        if tem_no:
            return "nome", "media"
    return None, None


# ---------------------------------------------------------------------------
# Validação de CPF / CNPJ (confere os dígitos verificadores)
# ---------------------------------------------------------------------------
def _digitos(valor) -> str:
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)            # senão o ".0" viraria um dígito a mais
    return re.sub(r"[^0-9]", "", str(valor))


def cpf_valido(valor) -> bool:
    """Exige os 11 dígitos. Para colunas numéricas, que perdem os zeros à
    esquerda, veja _contar_validos."""
    c = _digitos(valor)
    if len(c) != 11 or len(set(c)) == 1:
        return False
    for n in (9, 10):
        soma = sum(int(c[i]) * (n + 1 - i) for i in range(n))
        dig = (soma * 10 % 11) % 10
        if dig != int(c[n]):
            return False
    return True


def cnpj_valido(valor) -> bool:
    """Exige os 14 dígitos."""
    c = _digitos(valor)
    if len(c) != 14 or len(set(c)) == 1:
        return False

    def dv(base):
        pesos = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2][-len(base):]
        r = sum(int(a) * b for a, b in zip(base, pesos)) % 11
        return "0" if r < 2 else str(11 - r)

    return c[12] == dv(c[:12]) and c[13] == dv(c[:13])


def _contar_validos(valores, validador, tamanho) -> int:
    """Conta os documentos válidos, inclusive os que perderam zeros à esquerda.

    Cerca de 1% dos números curtos passa na validação por acaso quando se
    completam os zeros. Por isso os curtos só contam se a maioria deles for
    válida: numa coluna de CPF quase todos são; numa de IDs comuns, quase nenhum.
    """
    digitos = [d for d in map(_digitos, valores) if d]
    curtos = [d for d in digitos if len(d) < tamanho]
    completos_ok = sum(validador(d) for d in digitos if len(d) == tamanho)
    curtos_ok = sum(validador(d.zfill(tamanho)) for d in curtos)
    return completos_ok + (curtos_ok if curtos_ok * 2 > len(curtos) else 0)


# ---------------------------------------------------------------------------
# Detecção pelo CONTEÚDO (colunas cujo nome não levantou suspeita)
# ---------------------------------------------------------------------------
_RX_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
_RX_TELEFONE = re.compile(r"\(\d{2}\)\s*\d{4,5}[-\s]?\d{4}|"
                          r"(?<!\d)(?!(?:19|20)\d\d-(?:19|20)\d\d)(?:\d{2}\s)?\d{4,5}-\d{4}(?!\d)")  # 2025-2026 é período
_RX_CPF = re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")
_RX_CNPJ = re.compile(r"(?<!\d)\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}(?!\d)")
_RX_NOME_PROPRIO = re.compile(r"[^\W\d_][^\W\d_'’.]*(?:[\s-]+[^\W\d_][^\W\d_'’.]*){1,7}")


def detectar_conteudo(nome, valores):
    """Categoria sugerida pelos valores, ou None. Na dúvida, prefere mascarar:
    basta um CPF, CNPJ, e-mail ou telefone para cobrir a coluna inteira."""
    textos = [str(int(v)) if isinstance(v, float) and v.is_integer() else str(v).strip()
              for v in valores if v not in (None, "")]
    if not textos:
        return None
    if any(_RX_EMAIL.search(t) for t in textos):
        return "contato"
    if (any(cpf_valido(m) for t in textos for m in _RX_CPF.findall(t))
            or any(cnpj_valido(m) for t in textos for m in _RX_CNPJ.findall(t))):
        return "identificador"
    # CPF guardado como número, sem os zeros à esquerda
    numeros = [t for t in textos if t.isdigit() and len(t) >= 6]
    if len(numeros) * 2 > len(textos) and _contar_validos(numeros, cpf_valido, 11) * 2 > len(numeros):
        return "identificador"
    if any(_RX_TELEFONE.search(t) for t in textos):
        return "contato"

    # nome de pessoa: maioria com duas ou mais palavras, só letras
    if sum(bool(_RX_NOME_PROPRIO.fullmatch(t)) for t in textos) * 2 > len(textos):
        # "coluna1" e "campo_2" não dizem nada sobre o conteúdo
        n = re.sub(r"coluna|campo|tabela", "", _normalizar(nome))
        variados = len(set(textos)) * 2 > len(textos)
        if re.search(_INI + _PESSOA + _FIM, n) or (
                variados and not re.search(_INI + _NAO_PESSOA + _FIM, n)):
            return "nome"
    return None


# ---------------------------------------------------------------------------
# Mascaramento
# ---------------------------------------------------------------------------
MASCARA = "***"


def mascarar(valor, categoria) -> str:
    """Mascara por padrão: só nome, contato e endereço mostram algo do valor
    (a inicial das palavras). Qualquer outra categoria, inclusive uma nova ou
    desconhecida, sai totalmente coberta."""
    if valor is None:
        return "(vazio)"
    if categoria == "identificador":
        tamanho = len(_digitos(valor))
        if tamanho == 11:
            return "***.***.***-**"
        if tamanho == 14:
            return "**.***.***/****-**"
        return MASCARA
    if categoria == "nascimento":
        return "**/**/****"
    if categoria in ("nome", "contato", "endereco"):
        return " ".join((p[0] if p[0].isalpha() else "") + MASCARA
                        for p in str(valor).split()) or MASCARA
    return MASCARA


def verificar_coluna(valores, categoria):
    """Recebe a amostra crua (interna) e devolve um resumo SEGURO:
    quantos preenchidos, quantos CPFs/CNPJs válidos e um exemplo mascarado."""
    preenchidos = [v for v in valores if v not in (None, "")]
    resumo = {
        "amostra": len(valores),
        "preenchidos": len(preenchidos),
        "exemplo_mascarado": None,
        "cpf_validos": None,
        "cnpj_validos": None,
    }
    if not preenchidos:
        return resumo
    resumo["exemplo_mascarado"] = mascarar(preenchidos[0], categoria)
    if categoria == "identificador":
        resumo["cpf_validos"] = _contar_validos(preenchidos, cpf_valido, 11)
        resumo["cnpj_validos"] = _contar_validos(preenchidos, cnpj_valido, 14)
    return resumo
