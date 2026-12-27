"""Atualiza data/dados.json com cotações (Yahoo Finance) e juros/inflação (Banco Central).

Só usa a biblioteca padrão. Se uma fonte falhar, o último valor bom é mantido
com a data antiga, e a página mostra que aquele item está atrasado.
"""
import json, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ARQ = Path(__file__).resolve().parent.parent / "data" / "dados.json"
BRT = timezone(timedelta(hours=-3))

ATIVOS = [  # (código, nome, tipo, símbolo no Yahoo)
    ("PETR4", "Petrobras", "acao", "PETR4.SA"), ("VALE3", "Vale", "acao", "VALE3.SA"),
    ("ITUB4", "Itaú", "acao", "ITUB4.SA"), ("BBAS3", "Banco do Brasil", "acao", "BBAS3.SA"),
    ("WEGE3", "WEG", "acao", "WEGE3.SA"), ("ABEV3", "Ambev", "acao", "ABEV3.SA"),
    ("MXRF11", "Maxi Renda", "fii", "MXRF11.SA"), ("XPML11", "XP Malls", "fii", "XPML11.SA"),
    ("HGLG11", "Pátria Log", "fii", "HGLG11.SA"), ("KNCR11", "Kinea Rendimentos", "fii", "KNCR11.SA"),
    ("GARE11", "Guardian Real Estate", "fii", "GARE11.SA"), ("BTLG11", "BTG Logística", "fii", "BTLG11.SA"),
    ("BTC", "Bitcoin", "cripto", "BTC-USD"), ("ETH", "Ethereum", "cripto", "ETH-USD"),
    ("IBOV", "Ibovespa", "indice", "^BVSP"), ("USD", "Dólar", "indice", "BRL=X"),
]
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


def historico(simbolo):
    """Lista de (data, fechamento, fechamento ajustado por proventos), do mais antigo ao mais novo."""
    fim = int(time.time())
    ini = fim - int(5.1 * 365.25 * 86400)
    q = urllib.parse.urlencode({"period1": ini, "period2": fim, "interval": "1d", "events": "div"})
    r = baixar(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(simbolo)}?{q}")["chart"]["result"][0]
    fuso = timezone(timedelta(seconds=r["meta"].get("gmtoffset", 0)))
    fech = r["indicators"]["quote"][0]["close"]
    aj = (r["indicators"].get("adjclose") or [{"adjclose": fech}])[0]["adjclose"]
    dias = {}
    for t, c, a in zip(r["timestamp"], fech, aj):
        if c is not None and a is not None:
            dias[datetime.fromtimestamp(t, fuso).date()] = (c, a)
    return [(d, *v) for d, v in sorted(dias.items())]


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


def sgs(codigo, ini=None):
    base = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
    if ini is None:
        return baixar(base + "/ultimos/1?formato=json")
    q = urllib.parse.urlencode({"formato": "json", "dataInicial": ini.strftime("%d/%m/%Y"),
                                "dataFinal": datetime.now(BRT).strftime("%d/%m/%Y")})
    return baixar(f"{base}?{q}")


def iso(br):
    return datetime.strptime(br, "%d/%m/%Y").date()


def cdi():
    """Rendimento acumulado do CDI (100%), a régua da renda fixa e das caixinhas."""
    hoje = datetime.now(BRT).date()
    linhas = [(iso(x["data"]), float(x["valor"])) for x in sgs(12, anos_antes(hoje, 5) - timedelta(days=7))]
    fim = linhas[-1][0]

    def acum(desde):
        f = 1.0
        for d, v in linhas:
            if d > desde:
                f *= 1 + v / 100
        return round((f - 1) * 100, 2)

    return {"data": fim.isoformat(), "ano": acum(fim.replace(month=1, day=1) - timedelta(days=1)),
            **{k: acum(anos_antes(fim, n)) for k, n in ANOS.items()}}


def main():
    dados = json.loads(ARQ.read_text("utf-8")) if ARQ.exists() else {}
    ativos, mercado = dados.setdefault("ativos", {}), dados.setdefault("mercado", {})
    falhas = []

    def tentar(nome, fn):
        try:
            fn()
        except Exception as e:
            falhas.append(nome)
            print(f"FALHOU {nome}: {e}", file=sys.stderr)

    def ativo(cod, nome, tipo, simb):
        ativos[cod] = {"nome": nome, "tipo": tipo, **resumir(historico(simb))}
        time.sleep(0.5)

    def simples(chave, codigo):
        x = sgs(codigo)[-1]
        mercado[chave] = {"data": iso(x["data"]).isoformat(), "valor": float(x["valor"])}

    for a in ATIVOS:
        tentar(a[0], lambda a=a: ativo(*a))
    tentar("Selic", lambda: simples("selic", 432))
    tentar("IPCA", lambda: simples("ipca", 13522))
    tentar("CDI", lambda: mercado.__setitem__("cdi", cdi()))

    total = len(ATIVOS) + 3
    if len(falhas) == total:
        sys.exit("Nenhuma fonte respondeu; dados anteriores mantidos.")
    dados["atualizado_em"] = datetime.now(BRT).isoformat(timespec="minutes")
    dados["falhas"] = falhas
    ARQ.write_text(json.dumps(dados, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"{total - len(falhas)} de {total} itens atualizados.")


if __name__ == "__main__":
    main()
