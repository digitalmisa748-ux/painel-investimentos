"""Atualiza data/dados.json com cotações (Yahoo Finance) e juros/inflação (Banco Central)
e os títulos do Tesouro Direto (Tesouro Nacional),
número de acionistas e valor patrimonial dos fundos (CVM).

Só usa a biblioteca padrão. Se uma fonte falhar, o último valor bom é mantido
com a data antiga, e a página mostra que aquele item está atrasado.
"""
import csv, io, json, sys, time, urllib.error, urllib.parse, urllib.request, zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ARQ = Path(__file__).resolve().parent.parent / "data" / "dados.json"
INTRA = ARQ.with_name("intradia.json")
HIST = ARQ.with_name("historico.json")
NOTI = ARQ.with_name("noticias.json")
BRT = timezone(timedelta(hours=-3))
FUSO = {".AX": ZoneInfo("Australia/Sydney"), ".HK": ZoneInfo("Asia/Hong_Kong")}  # bolsas que funcionam na madrugada do Brasil
MOEDA = {".AX": "AUD", ".TO": "CAD", ".HK": "HKD"}  # bolsas da Austrália, do Canadá e de Hong Kong

ATIVOS = [  # (código, nome, tipo, símbolo no Yahoo)
    ("PETR4", "Petrobras", "acao", "PETR4.SA"), ("VALE3", "Vale", "acao", "VALE3.SA"),
    ("ITUB4", "Itaú", "acao", "ITUB4.SA"), ("BBAS3", "Banco do Brasil", "acao", "BBAS3.SA"),
    ("WEGE3", "WEG", "acao", "WEGE3.SA"), ("ABEV3", "Ambev", "acao", "ABEV3.SA"),
    ("SPCX", "SpaceX", "eua", "SPCX"), ("TSLA", "Tesla", "eua", "TSLA"), ("NVDA", "Nvidia", "eua", "NVDA"),
    ("VMM", "Viridis", "raras", "VMM.AX"), ("BRE", "Brazilian Rare Earths", "raras", "BRE.AX"),
    ("SGQ", "St George", "raras", "SGQ.AX"), ("ARA", "Aclara", "raras", "ARA.TO"),
    ("BYD", "BYD", "ev", "1211.HK"), ("YADEA", "Yadea", "ev", "1585.HK"), ("SGML", "Sigma Lithium", "ev", "SGML"),
    ("AURE3", "Auren", "eolica", "AURE3.SA"), ("EGIE3", "Engie Brasil", "eolica", "EGIE3.SA"),
    ("CPLE3", "Copel", "eolica", "CPLE3.SA"), ("CPFE3", "CPFL", "eolica", "CPFE3.SA"), ("AERI3", "Aeris", "eolica", "AERI3.SA"),
    ("MXRF11", "Maxi Renda", "fii", "MXRF11.SA"), ("XPML11", "XP Malls", "fii", "XPML11.SA"),
    ("HGLG11", "Pátria Log", "fii", "HGLG11.SA"), ("KNCR11", "Kinea Rendimentos", "fii", "KNCR11.SA"),
    ("GARE11", "Guardian Real Estate", "fii", "GARE11.SA"), ("BTLG11", "BTG Logística", "fii", "BTLG11.SA"),
    ("BTC", "Bitcoin", "cripto", "BTC-USD"), ("ETH", "Ethereum", "cripto", "ETH-USD"),
    ("IBOV", "Ibovespa", "indice", "^BVSP"), ("USD", "Dólar", "indice", "BRL=X"),
    ("AUD", "Dólar australiano", "cambio", "AUDBRL=X"), ("CAD", "Dólar canadense", "cambio", "CADBRL=X"),
    ("HKD", "Dólar de Hong Kong", "cambio", "HKDBRL=X"),
]
BUSCA = {"IBOV": "Ibovespa hoje", "USD": "dólar hoje real", "BTC": "bitcoin", "ETH": "ethereum",
         "SPCX": "SpaceX ações", "TSLA": "Tesla ações", "NVDA": "Nvidia ações",
         "VMM": "Viridis terras raras", "BRE": '"Brazilian Rare Earths"', "SGQ": '"St George Mining"', "ARA": "Aclara terras raras",
         "BYD": "BYD ações", "YADEA": '"Yadea" moto elétrica', "SGML": '"Sigma Lithium"'}
CNPJ = {"PETR4": "33.000.167/0001-01", "VALE3": "33.592.510/0001-54", "ITUB4": "60.872.504/0001-23",
        "BBAS3": "00.000.000/0001-91", "WEGE3": "84.429.695/0001-11", "ABEV3": "07.526.557/0001-00"}
TESOURO = [("Selic", 2029), ("Selic", 2031), ("Prefixado", 2029), ("Prefixado", 2032),
           ("IPCA+", 2029), ("IPCA+", 2035), ("IPCA+", 2045)]
URL_TESOURO = ("https://www.tesourotransparente.gov.br/ckan/dataset/df56aa42-484a-4a59-8184-7676580c81e3/resource/"
               "796d2059-14e9-44e3-80c9-2d9e30b405c1/download/precotaxatesourodireto.csv")
ANOS = {"r1": 1, "r3": 3, "r5": 5}


def baixar(url, tentativas=3):
    erro = None
    for i in range(tentativas):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception as e:  # rede, bloqueio ou resposta inválida
            erro = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"{url.split('?')[0]}: {erro}")


def historico(simbolo, extra=()):
    """Lista de (data, fechamento, fechamento ajustado por proventos), do mais antigo ao mais novo."""
    fim = int(time.time())
    ini = fim - int(5.1 * 365.25 * 86400)
    q = urllib.parse.urlencode({"period1": ini, "period2": fim, "interval": "1d", "events": "div"})
    r = baixar(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(simbolo)}?{q}")["chart"]["result"][0]
    fuso = timezone(timedelta(seconds=r["meta"].get("gmtoffset", 0)))
    fech = r["indicators"]["quote"][0]["close"]
    qtd = r["indicators"]["quote"][0].get("volume") or [None] * len(fech)
    dias, neg = {}, {}
    for t, c, v in zip(r["timestamp"], fech, qtd):
        if c:
            dias[datetime.fromtimestamp(t, fuso).date()] = c
            neg[datetime.fromtimestamp(t, fuso).date()] = v
    # de madrugada a série diária ainda não traz o último pregão: completa com a de 5 minutos
    for t, c in extra:
        if not dias or t.date() > max(dias):
            novo = t.date()
            dias[novo] = [x[1] for x in extra if x[0].date() == novo][-1]
    prov = {}
    for x in (r.get("events") or {}).get("dividends", {}).values():
        d = datetime.fromtimestamp(x["date"], fuso).date()
        prov[d] = prov.get(d, 0) + x["amount"]
    h = ajustar(corrigir(sorted(dias.items()), simbolo), prov, simbolo)
    return h, volume(h, neg, simbolo)


def volume(h, neg, simbolo):
    """Dinheiro negociado no último dia completo, comparado com a mediana dos 21 dias anteriores."""
    if simbolo.startswith("^") or simbolo.endswith("=X"):
        return None
    agora = datetime.now(fuso_de(simbolo))
    limite = agora.date() if tem_pregao(simbolo) and agora.hour >= (18 if simbolo.endswith((".SA", ".AX", ".HK")) else 19) else agora.date() - timedelta(days=1)
    # em ações e fundos a fonte dá a quantidade de papéis; em cripto, já dá o valor em dólar
    v = [(d, neg[d] * (c if tem_pregao(simbolo) else 1)) for d, c, _ in h if neg.get(d) and d <= limite]
    if len(v) < 22:
        return None
    normal = sorted(x[1] for x in v[-22:-1])[10]
    return {"data": v[-1][0].isoformat(), "valor": round(v[-1][1]), "normal": round(normal)}


def corrigir(h, nome=""):
    """Conserta dias com o preço fora de escala (a fonte às vezes divide por 100) e descarta outros absurdos."""
    bons = []
    for i, (d, c) in enumerate(h):
        viz = sorted(x[1] for x in h[max(0, i - 15):i + 16])
        meio = viz[len(viz) // 2]
        if not 1 / 3 < c / meio < 3:
            novo = next((c * f for f in (100, 0.01) if 0.7 < c * f / meio < 1.4), None)
            print(f"CORRIGIDO {nome} {d}: {c} -> {novo or 'descartado'}")
            if novo is None:
                continue
            c = novo
        bons.append((d, c))
    return bons


def ajustar(h, prov, nome=""):
    """Acrescenta o preço ajustado por proventos, para o retorno incluir dividendos reinvestidos."""
    fator, saida, datas = 1.0, [], sorted(prov, reverse=True)
    for i in range(len(h) - 1, -1, -1):
        d, c = h[i]
        # proventos com data ex depois deste pregão reduzem o preço ajustado dele
        while datas and datas[0] > d:
            v = prov[datas.pop(0)]
            if i == len(h) - 1:
                continue
            if v / c < 0.25:
                fator *= 1 - v / c
            else:
                print(f"IGNORADO provento de {v} em {nome}, preço {c}")
        saida.append((d, c, c * fator))
    return saida[::-1]


def fuso_de(simbolo):
    """Austrália e Hong Kong funcionam na madrugada do Brasil: usa a hora de lá para não partir o pregão em dois dias."""
    return FUSO.get(simbolo[-3:], BRT)


def pontos(simbolo):
    """Preços a cada 5 minutos dos últimos 5 dias, no horário de Brasília (o local nas ações da Austrália e de Hong Kong)."""
    q = urllib.parse.urlencode({"range": "5d", "interval": "5m"})
    r = baixar(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(simbolo)}?{q}")["chart"]["result"][0]
    pts = [(datetime.fromtimestamp(t, fuso_de(simbolo)), c) for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c]
    return corrigir(pts, simbolo + " intradia")


def tem_pregao(simbolo):
    """Bolsas abrem e fecham; cripto e dólar negociam sem pregão."""
    return not simbolo.endswith(("-USD", "=X"))


def intradia(simbolo, h, pts):
    """Preço a cada 5 minutos no último dia negociado e a cada 30 minutos nos últimos 5 dias."""
    dia = pts[-1][0].date()
    hoje = [x for x in pts if x[0].date() == dia]
    if tem_pregao(simbolo):  # fechamento oficial do pregão anterior
        ant = next((x[1] for x in reversed(h) if x[0] < dia), None)
    else:  # negocia 24 horas: último preço antes da meia-noite
        ant = next((x[1] for x in reversed(pts) if x[0].date() < dia), None)
    blocos = {}
    for t, c in pts:
        blocos[(t.date(), t.hour, t.minute // 30)] = (t, c)
    fmt = lambda xs: [[t.strftime("%Y-%m-%dT%H:%M"), round(c, 4)] for t, c in xs]
    return {"anterior": round(ant, 4) if ant else None, "hoje": fmt(hoje), "d5": fmt(blocos.values())}


def anos_antes(d, n):
    try:
        return d.replace(year=d.year - n)
    except ValueError:
        return d.replace(year=d.year - n, day=28)


def ifr(precos, n=14):
    """Índice de força relativa pelo método de Wilder."""
    if len(precos) <= n:
        return None
    dif = [b - a for a, b in zip(precos, precos[1:])]
    g = sum(max(x, 0) for x in dif[:n]) / n
    p = sum(max(-x, 0) for x in dif[:n]) / n
    for x in dif[n:]:
        g, p = (g * (n - 1) + max(x, 0)) / n, (p * (n - 1) + max(-x, 0)) / n
    if p == 0:
        return 100.0 if g else 50.0
    return 100 - 100 / (1 + g / p)


def resumir(h):
    d, preco, aj = h[-1]
    fechs = [x[1] for x in h]

    def ret(alvo):  # retorno com proventos desde o último pregão até a data alvo
        antes = [x for x in h if x[0] <= alvo]
        return round((aj / antes[-1][2] - 1) * 100, 2) if antes else None

    ano = [x[1] for x in h if x[0] > anos_antes(d, 1)]
    ini = anos_antes(d, 1)
    recente = [x for x in h if x[0] >= ini]
    passo = max(1, len(recente) // 130)
    serie = recente[::-1][::passo][::-1]
    m200 = sum(fechs[-200:]) / 200 if len(fechs) >= 200 else None
    forca = ifr(fechs)
    return {
        "data": d.isoformat(), "preco": round(preco, 4),
        "dia": round((preco / fechs[-2] - 1) * 100, 2) if len(fechs) > 1 else None,
        "ano": ret(d.replace(month=1, day=1) - timedelta(days=1)),
        **{k: ret(anos_antes(d, n)) for k, n in ANOS.items()},
        "min52": round(min(ano), 4), "max52": round(max(ano), 4),
        "m200": round(m200, 4) if m200 else None, "ifr": round(forca, 1) if forca is not None else None,
        "serie": [[x[0].isoformat(), round(x[1], 4)] for x in serie],
    }


def longo(h):
    """Cinco anos dia a dia, em formato curto: início, dias desde o início, preços e fator de proventos."""
    d0, fatores = h[0][0], []
    for i, (_, c, aj) in enumerate(h):
        f = round(aj / c, 6)
        if not fatores or fatores[-1][1] != f:
            fatores.append([i, f])  # vale deste pregão até o próximo item da lista
    return {"ini": d0.isoformat(), "dias": [(x[0] - d0).days for x in h],
            "precos": [round(x[1], 4 if x[1] < 10 else 2) for x in h], "fatores": fatores}


def noticias(cod, nome):
    """Até quatro manchetes dos últimos três dias no Google Notícias: título, veículo, link e hora."""
    q = urllib.parse.urlencode({"q": BUSCA.get(cod, f"{nome} {cod}") + " when:3d", "hl": "pt-BR", "gl": "BR", "ceid": "BR:pt-419"})
    req = urllib.request.Request(f"https://news.google.com/rss/search?{q}", headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        raiz = ET.fromstring(r.read(3_000_000))
    limite, itens, vistos = datetime.now(BRT) - timedelta(days=3), [], set()
    for x in raiz.iter("item"):
        t, link, f = (x.findtext("title") or "").strip(), x.findtext("link") or "", (x.findtext("source") or "").strip()
        quando = parsedate_to_datetime(x.findtext("pubDate")).astimezone(BRT)
        if f and t.endswith(" - " + f):
            t = t[: -len(f) - 3]
        if not t or not link.startswith("https://") or quando < limite or t.lower() in vistos:
            continue
        vistos.add(t.lower())
        itens.append({"t": t[:180], "f": f, "l": link, "d": quando.strftime("%Y-%m-%dT%H:%M")})
    # o Google já ordena por relevância: fica com as quatro primeiras, da mais nova para a mais antiga
    return sorted(itens[:4], key=lambda i: i["d"], reverse=True)


def sgs(codigo, ini=None):
    base = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
    if ini is None:
        return baixar(base + "/ultimos/1?formato=json")
    q = urllib.parse.urlencode({"formato": "json", "dataInicial": ini.strftime("%d/%m/%Y"),
                                "dataFinal": datetime.now(BRT).strftime("%d/%m/%Y")})
    return baixar(f"{base}?{q}")


def iso(br):
    return datetime.strptime(br, "%d/%m/%Y").date()


def cdi(hist):
    """Rendimento acumulado do CDI (100%), a régua da renda fixa e das caixinhas."""
    hoje = datetime.now(BRT).date()
    linhas = [(iso(x["data"]), float(x["valor"])) for x in sgs(12, anos_antes(hoje, 5) - timedelta(days=45))]
    fim = linhas[-1][0]

    def acum(desde):
        f = 1.0
        for d, v in linhas:
            if d > desde:
                f *= 1 + v / 100
        return round((f - 1) * 100, 2)

    ac, indice = 1.0, []
    for d, v in linhas:
        ac *= 1 + v / 100
        indice.append((d, ac))
    hist["CDI"] = {"ini": linhas[0][0].isoformat(), "dias": [(d - linhas[0][0]).days for d, _ in indice],
                   "precos": [round(x, 5) for _, x in indice], "fatores": [[0, 1]]}
    return {"data": fim.isoformat(), "ano": acum(fim.replace(month=1, day=1) - timedelta(days=1)),
            **{k: acum(anos_antes(fim, n)) for k, n in ANOS.items()}}


def tesouro(dados, hist):
    """Preço e taxa dos títulos do Tesouro Direto. O arquivo oficial é grande e sai um dia depois, então só baixa se faltar dia."""
    hoje = datetime.now(BRT).date()
    util = hoje - timedelta(days=1)
    while util.weekday() > 4:
        util -= timedelta(days=1)
    if dados.get("tesouro", {}).get("data", "") >= util.isoformat():
        return
    req = urllib.request.Request(URL_TESOURO, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        ler_tesouro(io.TextIOWrapper(r, "latin-1"), dados, hist, anos_antes(hoje, 5) - timedelta(days=45))


def ler_tesouro(linhas, dados, hist, desde):
    num = lambda x: float(x.replace(".", "").replace(",", "."))
    series, venc = {t: {} for t in TESOURO}, {}
    for l in csv.reader(linhas, delimiter=";"):
        if len(l) < 7 or not l[0].startswith("Tesouro ") or "/" not in l[1]:
            continue
        t = (l[0][8:], int(l[1][-4:]))
        if t in series and iso(l[2]) >= desde and num(l[6]) > 0:
            series[t][iso(l[2])] = (num(l[3]), num(l[5]), num(l[6]))  # taxa e preço de quem compra, preço de quem vende
            venc[t] = iso(l[1])
    titulos = []
    for (tipo, ano), dias in series.items():
        if not dias:
            continue
        h = [(d, x[2], x[2]) for d, x in sorted(dias.items())]
        d = h[-1][0]

        def ret(alvo):
            antes = [x for x in h if x[0] <= alvo]
            return round((h[-1][1] / antes[-1][1] - 1) * 100, 2) if antes else None

        cod = f"TD-{tipo}-{ano}"
        titulos.append({"cod": cod, "tipo": tipo, "nome": f"{tipo} {ano}", "vence": venc[tipo, ano].isoformat(), "data": d.isoformat(),
                        "taxa": dias[d][0], "compra": dias[d][1], "ano": ret(d.replace(month=1, day=1) - timedelta(days=1)),
                        **{k: ret(anos_antes(d, n)) for k, n in ANOS.items()}})
        hist[cod] = longo(h)
    if not titulos:
        raise RuntimeError("nenhum título encontrado no arquivo do Tesouro")
    dados["tesouro"] = {"data": max(t["data"] for t in titulos), "titulos": titulos}


def zip_cvm(caminho, trecho):
    """Linhas de um CSV dentro de um arquivo .zip da CVM. Lista vazia se o arquivo do ano ainda não existe."""
    req = urllib.request.Request("https://dados.cvm.gov.br/dados/" + caminho, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            z = zipfile.ZipFile(io.BytesIO(r.read(60_000_000)))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return []
        raise
    nome = next(n for n in z.namelist() if trecho in n)
    return list(csv.DictReader(io.TextIOWrapper(z.open(nome), "latin-1"), delimiter=";", quoting=csv.QUOTE_NONE))


def cvm(dados):
    """Acionistas de cada empresa (Formulário de Referência) e cotistas e valor patrimonial dos fundos (informe mensal)."""
    hoje = datetime.now(BRT).date()
    ant = dados.get("cvm", {})
    if ant.get("lido") == hoje.isoformat():
        return
    novo = {"lido": hoje.isoformat(), "acionistas": dict(ant.get("acionistas", {})), "fundos": dict(ant.get("fundos", {}))}
    for ano in (hoje.year - 1, hoje.year):
        fre = {}
        for l in zip_cvm(f"CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_{ano}.zip", f"distribuicao_capital_{ano}"):
            if int(l["Versao"]) >= int(fre.get(l["CNPJ_Companhia"], {"Versao": 0})["Versao"]):
                fre[l["CNPJ_Companhia"]] = l
        for cod, cnpj in CNPJ.items():
            n = sum(int(fre[cnpj][k] or 0) for k in ("Quantidade_Acionistas_PF", "Quantidade_Acionistas_PJ",
                                                     "Quantidade_Acionistas_Investidores_Institucionais")) if cnpj in fre else 0
            if n:
                novo["acionistas"][cod] = {"n": n, "ano": ano}
        cods = {c[:4]: c for c, _, tipo, _ in ATIVOS if tipo == "fii"}
        base = f"FII/DOC/INF_MENSAL/DADOS/inf_mensal_fii_{ano}.zip"
        quem = {l["CNPJ_Fundo_Classe"]: cods[l["Codigo_ISIN"][2:6]] for l in zip_cvm(base, "_geral_") if l["Codigo_ISIN"][2:6] in cods}
        for l in sorted(zip_cvm(base, "_complemento_"), key=lambda l: (l["Data_Referencia"], int(l["Versao"]))) if quem else []:
            cod = quem.get(l["CNPJ_Fundo_Classe"])
            vp = float(l["Valor_Patrimonial_Cotas"] or 0) if cod else 0
            if vp > 0:
                novo["fundos"][cod] = {"ref": l["Data_Referencia"][:7], "vp": round(vp, 4), "cotistas": int(float(l["Total_Numero_Cotistas"] or 0)) or None}
    if not novo["acionistas"] or not novo["fundos"]:
        raise RuntimeError("dados da CVM vieram vazios")
    dados["cvm"] = novo


def focus():
    """Mediana das previsões do mercado para inflação e Selic de cada ano (Boletim Focus, Banco Central)."""
    desde = (datetime.now(BRT).date() - timedelta(days=25)).isoformat()
    q = urllib.parse.urlencode({
        "$filter": f"(Indicador eq 'IPCA' or Indicador eq 'Selic') and baseCalculo eq 0 and Data ge '{desde}'",
        "$orderby": "Data desc", "$top": "400", "$format": "json",
        "$select": "Indicador,Data,DataReferencia,Mediana"}, quote_via=urllib.parse.quote, safe="$")
    linhas = baixar("https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/ExpectativasMercadoAnuais?" + q)["value"]
    saida = {"data": max(l["Data"] for l in linhas), "ipca": {}, "selic": {}}
    for l in linhas:  # da mais nova para a mais antiga: vale a primeira de cada ano
        saida[l["Indicador"].lower()].setdefault(str(l["DataReferencia"]), round(float(l["Mediana"]), 2))
    if not saida["ipca"] or not saida["selic"]:
        raise RuntimeError("previsões incompletas")
    return saida


def main():
    dados = json.loads(ARQ.read_text("utf-8")) if ARQ.exists() else {}
    ativos, mercado = dados.setdefault("ativos", {}), dados.setdefault("mercado", {})
    intra = json.loads(INTRA.read_text("utf-8")) if INTRA.exists() else {}
    hist = json.loads(HIST.read_text("utf-8")) if HIST.exists() else {}
    falhas = []

    def tentar(nome, fn):
        try:
            fn()
        except Exception as e:
            falhas.append(nome)
            print(f"FALHOU {nome}: {e}", file=sys.stderr)

    def ativo(cod, nome, tipo, simb):
        pts = []
        tentar(f"{nome} (gráfico do dia)", lambda: pts.extend(pontos(simb)))
        time.sleep(0.3)
        h, vol = historico(simb, pts if tem_pregao(simb) else ())
        ativos[cod] = {"nome": nome, "tipo": tipo, **resumir(h), "volume": vol}
        if simb[-3:] in MOEDA:
            ativos[cod]["moeda"] = MOEDA[simb[-3:]]
        hist[cod] = longo(h)
        if pts:
            intra[cod] = intradia(simb, h, pts)
        time.sleep(0.3)

    def simples(chave, codigo):
        x = sgs(codigo)[-1]
        mercado[chave] = {"data": iso(x["data"]).isoformat(), "valor": float(x["valor"])}

    for a in ATIVOS:
        tentar(a[0], lambda a=a: ativo(*a))
    manchetes, sem = {}, 0
    com_noticia = [a for a in ATIVOS if a[2] != "cambio"]
    for cod, nome, *_ in com_noticia:
        try:
            manchetes[cod] = noticias(cod, nome)
        except Exception as e:
            sem += 1
            print(f"FALHOU notícias de {nome}: {e}", file=sys.stderr)
        time.sleep(0.3)
    if sem == len(com_noticia):
        falhas.append("Notícias")
    tentar("Selic", lambda: simples("selic", 432))
    tentar("IPCA", lambda: simples("ipca", 13522))
    tentar("CDI", lambda: mercado.__setitem__("cdi", cdi(hist)))
    tentar("Tesouro Direto", lambda: tesouro(dados, hist))
    tentar("CVM", lambda: cvm(dados))
    tentar("Previsões do Focus", lambda: mercado.__setitem__("focus", focus()))

    total = 2 * len(ATIVOS) + 7
    if len(falhas) == total:
        sys.exit("Nenhuma fonte respondeu; dados anteriores mantidos.")
    dados["atualizado_em"] = datetime.now(BRT).isoformat(timespec="minutes")
    dados["falhas"] = falhas
    ARQ.write_text(json.dumps(dados, ensure_ascii=False, separators=(",", ":")), "utf-8")
    INTRA.write_text(json.dumps(intra, ensure_ascii=False, separators=(",", ":")), "utf-8")
    HIST.write_text(json.dumps(hist, separators=(",", ":")), "utf-8")
    if manchetes:
        NOTI.write_text(json.dumps(manchetes, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"{total - len(falhas)} de {total} itens atualizados.")


if __name__ == "__main__":
    main()
