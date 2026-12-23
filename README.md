# 🔎 powerbi-pii-scanner

Verifique se um painel **Power BI publicado com "Publicar na web"** expõe
**dados pessoais** (CPF, nome, raça, deficiência, renda...) para qualquer
pessoa com o link — sem login.

**▶️ Use online: [powerbi-pii-scanner.streamlit.app](https://powerbi-pii-scanner.streamlit.app)**
— não precisa instalar nada. Para só conhecer, clique em **Ver demonstração**
(dados fictícios).

> **Por que isso acontece?** A opção *Publicar na web / Publish to web* do
> Power BI torna **todo o conjunto de dados** por trás do painel público, e não
> só os gráficos que aparecem na tela. O modelo de dados responde a consultas
> anônimas. Colunas e páginas "escondidas" **continuam consultáveis**. Se o
> modelo tiver uma coluna de CPF, ela pode ser lida por qualquer um. A própria
> [documentação da Microsoft](https://learn.microsoft.com/pt-br/power-bi/collaborate-share/service-publish-to-web)
> faz esse alerta.

## O que a ferramenta faz

- Descobre, só a partir do link, as **tabelas** e **colunas** do painel.
- **Sinaliza** as colunas que parecem conter dado pessoal (CPF, nome, e-mail,
  endereço, data de nascimento, raça/saúde/deficiência, renda etc.).
- **Comprova** a exposição com uma amostra: valida dígitos de CPF/CNPJ e conta
  quantos registros distintos existem — mas exibe os valores sempre
  **mascarados** (`***.***.***-**`).

### O que ela NÃO faz (de propósito)

Esta ferramenta **não despeja os dados reais** das pessoas. O objetivo é
defensivo: provar que o painel vaza dados para que ele seja corrigido — não
coletar CPFs de terceiros.

A interface web pode mostrar até 100 linhas de uma tabela com todas as colunas.
As que têm dado pessoal saem mascaradas, tanto pelo nome da coluna quanto pelo
conteúdo (CPF, CNPJ, e-mail, telefone ou nome de pessoa). A detecção é
automática e pode falhar: confira antes de projetar ou compartilhar a tela.

## Uso ético ⚖️

Use **somente** em painéis que você administra ou tem autorização para
auditar. Ler dados pessoais de terceiros sem base legal viola a
**LGPD (Lei 13.709/2018)**. Esta ferramenta foi feita para **autoavaliação** e
**divulgação responsável** de vulnerabilidades.

## Instalação

Só é necessária para rodar no seu computador ou usar a linha de comando.

```bash
git clone https://github.com/viniciusfjacinto/powerbi-pii-scanner.git
cd powerbi-pii-scanner
pip install -r requirements.txt     # só precisa para a interface web
```

A biblioteca e a CLI funcionam só com Python 3.8+ (biblioteca padrão).

## Como usar

### Interface web (mais fácil)

Abra [powerbi-pii-scanner.streamlit.app](https://powerbi-pii-scanner.streamlit.app)
ou rode no seu computador:

```bash
streamlit run app.py
```

> **Online ou local?** Na versão online, o link do painel e os dados lidos passam
> pelos servidores do Streamlit antes de serem mascarados. Se você suspeita que o
> painel expõe dados pessoais, prefira rodar localmente.

Cole o link, clique em **Analisar painel**, escolha uma tabela e, se quiser,
**Verificar amostra mascarada**. O link precisa ser o público, que começa com
`https://app.powerbi.com/view?r=`. Painéis privados, que exigem login, não são
suportados.

Para apresentar a ferramenta, use **Ver demonstração**: um painel fictício, que
não expõe nenhum painel real e, rodando localmente, funciona sem internet.

### Linha de comando

```bash
# 1) listar tabelas e colunas suspeitas
python cli.py "https://app.powerbi.com/view?r=..."

# 2) confirmar (amostra mascarada) uma tabela
python cli.py "https://app.powerbi.com/view?r=..." --tabela NOME_DA_TABELA

# 3) verificar todas as tabelas suspeitas
python cli.py "https://app.powerbi.com/view?r=..." --verificar-tudo
```

## Como corrigir um painel exposto

1. **Remova a publicação pública** ("Publicar na web" → *Gerenciar códigos de
   inserção* → excluir). Esconder colunas/páginas **não resolve**.
2. Compartilhe por acesso autenticado (organização, workspace, RLS).
3. **Não leve dados pessoais para o modelo**: agregue antes de publicar.
   Remova colunas de CPF, nome, e-mail etc. — inclusive *hashes* de CPF, que
   podem ser revertidos por força bruta.
4. Suprima grupos pequenos (risco de reidentificação).
5. Se houve exposição, acione o **Encarregado (DPO)** e avalie comunicação à
   **ANPD**.

## Como funciona (técnico)

O painel público expõe os endpoints `modelsAndExploration`, `conceptualschema`
e `querydata` da API do Power BI, autenticados apenas pela *resource key* que
vem dentro do próprio link. Nenhuma credencial é usada. Veja
[`powerbi_pii_scanner/core.py`](powerbi_pii_scanner/core.py).

## Testes

```bash
python -m unittest discover -s tests
```

Só usam dados fictícios e não acessam a rede. O teste da interface web é
pulado se o Streamlit não estiver instalado.

## Licença

MIT — veja [LICENSE](LICENSE).
