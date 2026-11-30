"""Confere os arquivos gerados antes de gravar. Sai com erro (e o fluxo para sem gravar) se algo estiver fora.

Uso:  python3 conferir.py tesouro|fundamentalista [--series] [--data]
  --series  confere também o tamanho das séries históricas (rotina semanal)
  --data    só imprime a data dos dados, para a mensagem do commit
"""
import json
import os
import sys

qual, so_data = sys.argv[1], "--data" in sys.argv
erros = []
if qual == "tesouro":
    i = json.load(open("tesouro-direto/indice.json", encoding="utf-8"))
    data = i["ate"]
    if len(i["tipos"]) != 8:
        erros.append(f"{len(i['tipos'])} tipos de título (esperado: 8)")
    em_venda = sum(1 for t in i["tipos"] for x in t["tit"] if x["st"] == "venda")
    if em_venda < 40:
        erros.append(f"só {em_venda} títulos em venda")
    for t in i["tipos"]:
        tam = os.path.getsize(f"tesouro-direto/{t['k']}.json")
        if tam < 100_000:
            erros.append(f"{t['k']}.json com {tam // 1000} KB")
    resumo = f"Tesouro Direto: dados de {data}, {em_venda} títulos em venda"
else:
    d = json.load(open("o-fundamentalista/dados.json", encoding="utf-8"))
    data, linhas = d["cotacao"], d["linhas"]
    if len(linhas) <= 250:
        erros.append(f"só {len(linhas)} ações")
    vm = {l["t"]: l["vm"] for l in linhas}
    for t in ("PETR4", "VALE3", "ITUB4", "WEGE3"):
        if vm.get(t, 0) < 50e9:
            erros.append(f"{t} ausente ou com valor de mercado abaixo de R$ 50 bilhões")
    f = json.load(open("o-fundamentalista/fundamentos.json", encoding="utf-8"))
    if len(f["cias"]) <= 250:
        erros.append(f"só {len(f['cias'])} companhias nos balanços")
    # as séries históricas não podem encolher: é o sinal de que faltou parte do banco
    for nome in [f"series/{n}.json" for n in range(10)] + ["grupos.json"]:
        tam = os.path.getsize(f"o-fundamentalista/base/{nome}")
        if tam < 200_000:
            erros.append(f"base/{nome} com {tam // 1000} KB (mínimo: 200)")
    resumo = f"O Fundamentalista: cotações de {data}, {len(linhas)} ações de {len({l['n'] for l in linhas})} companhias"
if so_data:
    print(data)
    sys.exit(0)
if erros:
    sys.exit("CONFERÊNCIA FALHOU, nada será gravado:\n  - " + "\n  - ".join(erros))
print("Conferido.", resumo)
