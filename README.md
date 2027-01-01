# Painel de investimentos

Painel pessoal de ações, fundos imobiliários e cripto. Atualiza sozinho de hora em hora durante o pregão e todo dia às 19h17 (horário de Brasília). O GitHub pode atrasar essas execuções.

## Ligar pela primeira vez

1. Em **Settings > Pages**, no campo **Source**, escolha **GitHub Actions**.
2. Em **Actions > Atualizar painel**, clique em **Run workflow**.

O endereço do painel aparece em **Settings > Pages** quando a primeira execução termina.

## Como funciona

- `scripts/atualizar.py` busca preços no Yahoo Finance e Selic, IPCA e CDI no Banco Central.
- `data/dados.json` guarda os números de cada atualização.
- `data/intradia.json` guarda o movimento do último dia (a cada 5 minutos) e dos últimos 5 dias (a cada 30 minutos).
- `data/historico.json` guarda cinco anos de preços, dia a dia, para os gráficos longos e a busca por data.
- `data/noticias.json` guarda até quatro manchetes recentes por ativo, do Google Notícias. O robô não julga a importância delas.
- Os avisos da aba Mercado são calculados na página, em `LIM` e `avisos()`, no `index.html`.
- `data/eua.json` guarda o código do BDR e os textos de análise das ações americanas.
- `data/raras.json` guarda os textos da aba Terras raras (etapa do projeto, previsão, a favor, contra, o que observar e fontes). Os preços vêm das bolsas da Austrália (`.AX`) e do Canadá (`.TO`) e são convertidos para reais com `AUD` e `CAD`.
- `data/eletricos.json` guarda os textos da aba Elétricos. Tesla e WEG reaproveitam os textos de `eua.json` e `analise.json`. BYD e Yadea vêm da bolsa de Hong Kong (`.HK`), convertidas com `HKD`; a Sigma Lithium, da Nasdaq.
- `data/eolica.json` guarda os textos da aba Energia eólica e a lista de parques da região de Morro do Chapéu e Jacobina (`regiao`). As cinco empresas são negociadas na B3.
- `data/eventos.json` guarda os grandes movimentos dos últimos cinco anos de cada ação, com motivo e fonte. O painel calcula a variação e marca os dias nos gráficos de 12 meses a 5 anos.
- `data/analise.json` guarda os indicadores de balanço e os textos de análise, que não mudam todo dia.
- Para acompanhar outro ativo, acrescente uma linha em `ATIVOS`, no script. Ações e fundos também precisam de uma entrada em `data/analise.json` para aparecer nas tabelas.

Se uma fonte falhar, o painel mantém o último valor e avisa no topo. O GitHub pausa a rotina de repositórios públicos sem atividade por 60 dias; as próprias atualizações diárias contam como atividade.

Material de estudo, não é recomendação de compra ou venda.

A aba Comparar mostra até oito ativos no mesmo gráfico, todos partindo do zero, em reais e com dividendos reinvestidos (`comparar()`, no `index.html`).

A aba Tesouro usa o arquivo oficial de preços e taxas do Tesouro Transparente (Tesouro Nacional). Os títulos ficam na lista `TESOURO`, em `scripts/atualizar.py`; troque os que vencerem.

A aba Simular é uma carteira de mentira, com compras, vendas e trocas em qualquer data. As aplicações ficam só no navegador de quem usa (`localStorage`) e nunca vão para este repositório.

O número de acionistas das empresas, os cotistas e o valor patrimonial dos fundos vêm dos dados abertos da CVM, lidos uma vez por dia por `cvm()`, em `scripts/atualizar.py`.

A previsão da aba Tesouro usa as medianas do Boletim Focus (Banco Central), lidas por `focus()`, e a função `projeta()` no `index.html`. Desconta imposto de renda e a taxa da B3.
