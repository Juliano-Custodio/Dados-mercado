"""Central do Tesouro Direto: baixa o histórico oficial de preços e taxas e grava os arquivos que a página lê.

Fonte: Tesouro Transparente, "Taxas dos Títulos Ofertados pelo Tesouro Direto" (PrecoTaxaTesouroDireto.csv),
atualizado todo dia útil. Traz, desde 2004, a taxa e o preço unitário (PU) de cada título em cada dia.

Uso:  python3 gerar_dados.py <pasta_de_saida> [arquivo.csv]
Sem o CSV, baixa da fonte. Grava em <pasta_de_saida>:
  indice.json        os tipos, na ordem da página, e os vencimentos de cada um (com o último preço e taxa)
  <tipo>.json        a série diária de cada vencimento daquele tipo
  titulos/<tipo>-<vencimento>.json   a mesma série, um arquivo por vencimento (gráficos dos guias)
  macro.json         meta da Selic (dias em que mudou) e IPCA mensal, do Banco Central

Em cada dia vale a taxa e o PU de COMPRA (o que o investidor paga para investir). Quando o Tesouro suspende
a venda de um título, a compra vem zerada: aí vale a taxa e o PU de resgate (venda), marcados em "r".
"""
import csv
import datetime as dt
import io
import json
import os
import sys
import time
import urllib.request
from collections import defaultdict

URL = ("https://www.tesourotransparente.gov.br/ckan/dataset/df56aa42-484a-4a59-8184-7676580c81e3/resource/"
       "796d2059-14e9-44e3-80c9-2d9e30b405c1/download/PrecoTaxaTesouroDireto.csv")
SAIDA = sys.argv[1]
# ordem e nomes da página: chave do arquivo, nome curto, indexador, paga juros semestrais?
TIPOS = [
    ("Tesouro Prefixado", "prefixado", "Prefixado", "Taxa fixa, sem juros no caminho", "pré"),
    ("Tesouro Prefixado com Juros Semestrais", "prefixado-juros", "Prefixado com juros semestrais", "Taxa fixa, com juros a cada seis meses", "pré"),
    ("Tesouro IPCA+", "ipca", "IPCA+", "Inflação mais uma taxa, sem juros no caminho", "IPCA"),
    ("Tesouro IPCA+ com Juros Semestrais", "ipca-juros", "IPCA+ com juros semestrais", "Inflação mais uma taxa, com juros a cada seis meses", "IPCA"),
    ("Tesouro Selic", "selic", "Selic", "Acompanha a taxa básica de juros", "Selic"),
    ("Tesouro Renda+ Aposentadoria Extra", "renda", "Renda+", "Inflação mais uma taxa, com renda mensal por 20 anos", "IPCA"),
    ("Tesouro Educa+", "educa", "Educa+", "Inflação mais uma taxa, com renda mensal por 5 anos", "IPCA"),
    ("Tesouro IGPM+ com Juros Semestrais", "igpm-juros", "IGP-M+ com juros semestrais", "Fora de venda desde 2006; só resgate", "IGP-M"),
]
if len(sys.argv) > 2:
    bruto = open(sys.argv[2], "rb").read()
else:
    for tentativa in range(5):  # o site do Tesouro derruba conexões de vez em quando: insiste antes de desistir
        try:
            req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) dados-mercado", "Accept": "text/csv,*/*"})
            bruto = urllib.request.urlopen(req, timeout=300).read()
            break
        except Exception as e:
            print(f"tentativa {tentativa + 1} falhou: {e}", file=sys.stderr)
            if tentativa == 4:
                raise
            time.sleep(20 * (tentativa + 1))
num = lambda s: float(s.replace(".", "").replace(",", ".")) if s.strip() else 0.0
iso = lambda s: f"{s[6:]}-{s[3:5]}-{s[:2]}"
series = defaultdict(lambda: defaultdict(dict))
for r in csv.DictReader(io.StringIO(bruto.decode("latin-1")), delimiter=";"):
    tc, tv, pc, pv = num(r["Taxa Compra Manha"]), num(r["Taxa Venda Manha"]), num(r["PU Compra Manha"]), num(r["PU Venda Manha"])
    so_resgate = pc <= 0
    taxa, pu = (tv, pv) if so_resgate else (tc, pc)
    if pu <= 0:
        continue
    series[r["Tipo Titulo"]][iso(r["Data Vencimento"])][iso(r["Data Base"])] = (taxa, pu, int(so_resgate))
desconhecidos = set(series) - {t[0] for t in TIPOS}
if desconhecidos:
    print("AVISO: tipo de título novo na fonte, fora da página:", sorted(desconhecidos), file=sys.stderr)
ULTIMA = max(d for t in series.values() for v in t.values() for d in v)
# trava: arquivo truncado ou formato mudado não pode sobrescrever a base boa
LINHAS = sum(len(v) for t in series.values() for v in t.values())
ATIVOS = sum(1 for t in series.values() for v in t.values() if max(v) == ULTIMA)
if LINHAS < 170_000 or ATIVOS < 40 or len(series) < 8:
    sys.exit(f"PARADO: dados incompletos na fonte ({LINHAS} linhas, {ATIVOS} títulos no último dia, {len(series)} tipos). Nada foi gravado.")
dia = lambda d: dt.date.fromisoformat(d).toordinal()
os.makedirs(SAIDA, exist_ok=True)
indice = {"fonte": "Tesouro Transparente (Tesouro Nacional)", "ate": ULTIMA, "tipos": []}
for nome_fonte, chave, nome, desc, idx in TIPOS:
    titulos, resumo = {}, []
    for venc, dias in sorted(series.get(nome_fonte, {}).items()):
        ds = sorted(dias)
        base = dia(ds[0])
        # datas como dias corridos desde a primeira; taxa em % ao ano; PU em reais
        titulos[venc] = {"d0": ds[0], "d": [dia(d) - base for d in ds], "t": [round(dias[d][0], 2) for d in ds],
                         "p": [round(dias[d][1], 2) for d in ds], "r": [i for i, d in enumerate(ds) if dias[d][2]]}
        ult = dias[ds[-1]]
        resumo.append({"v": venc, "de": ds[0], "ate": ds[-1], "taxa": round(ult[0], 2), "pu": round(ult[1], 2),
                       # em venda: negociado no último dia da base e com compra aberta
                       # (o IGP-M+ não é vendido desde 2006, embora a fonte ainda traga preço de compra)
                       "st": "vencido" if ds[-1] != ULTIMA else "resgate" if ult[2] or chave == "igpm-juros" else "venda"})
    json.dump(titulos, open(f"{SAIDA}/{chave}.json", "w"), separators=(",", ":"))
    # um arquivo leve por vencimento, para os gráficos embutidos nos guias do blog (cada um baixa só o seu título)
    os.makedirs(f"{SAIDA}/titulos", exist_ok=True)
    for venc, serie_t in titulos.items():
        json.dump(serie_t, open(f"{SAIDA}/titulos/{chave}-{venc}.json", "w"), separators=(",", ":"))
    indice["tipos"].append({"k": chave, "n": nome, "desc": desc, "idx": idx, "tit": resumo})
    print(nome, len(resumo), "vencimentos;", sum(1 for x in resumo if x["st"] == "venda"), "em venda", file=sys.stderr)
json.dump(indice, open(f"{SAIDA}/indice.json", "w"), ensure_ascii=False, separators=(",", ":"))
print("dados até", ULTIMA, file=sys.stderr)

# ---------- Selic e IPCA (Banco Central, SGS), para comparar no gráfico ----------
SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{}/dados?formato=json&dataInicial={}&dataFinal={}"


def sgs(cod, janelas):
    pontos = []
    for ini, fim in janelas:  # o SGS limita séries diárias a dez anos por consulta
        req = urllib.request.Request(SGS.format(cod, ini, fim), headers={"User-Agent": "central-tesouro"})
        for tentativa in range(4):  # o SGS devolve erro 502 de vez em quando: tenta de novo antes de desistir
            try:
                dados = json.load(urllib.request.urlopen(req, timeout=120))
                break
            except Exception:
                if tentativa == 3:
                    raise
                time.sleep(8 * (tentativa + 1))
        pontos += [(iso(p["data"]), float(p["valor"])) for p in dados]
    return pontos


try:
    hoje = dt.date.today().strftime("%d/%m/%Y")
    meta = sgs(432, [("01/12/2004", "31/12/2013"), ("01/01/2014", "31/12/2023"), ("01/01/2024", hoje)])  # meta Selic, % ao ano
    mudancas = [list(p) for i, p in enumerate(meta) if i == 0 or p[1] != meta[i - 1][1]]  # só os dias em que a meta mudou
    ipca = sgs(433, [("01/12/2003", hoje)])  # IPCA do mês, %
    json.dump({"fonte": "Banco Central (SGS 432 e 433)", "selic": mudancas, "selic_ate": meta[-1][0],
               "ipca": {"m0": ipca[0][0][:7], "v": [p[1] for p in ipca]}},
              open(f"{SAIDA}/macro.json", "w"), separators=(",", ":"))
    print("macro:", len(mudancas), "mudanças da Selic;", len(ipca), "meses de IPCA até", ipca[-1][0][:7], file=sys.stderr)
except Exception as e:  # sem rede para o Banco Central: fica o arquivo anterior
    print("macro não atualizado:", e, file=sys.stderr)
