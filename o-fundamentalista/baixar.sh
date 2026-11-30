#!/bin/sh
# Baixa os arquivos que o screener lê.
#   sh baixar.sh cvm <pasta> [ano]   balanços e cadastro da CVM (etapa semanal, ~130 MB)
#   sh baixar.sh b3  <pasta> [ano]   cotações da B3 do ano e do anterior (etapa diária, ~200 MB)
set -e
M="${1:?cvm ou b3}"
case "$M" in cvm|b3) ;; *) set -- b3 "$@"; M=b3 ;; esac   # forma antiga (só a pasta): baixa as cotações
# insiste em caso de queda: os sites da CVM e da B3 derrubam conexões de vez em quando
OPC="-sfS --http1.1 --retry 5 --retry-all-errors --retry-delay 20 -A Mozilla/5.0"
P="${2:?pasta de destino}"; A="${3:-$(date +%Y)}"; mkdir -p "$P"; cd "$P"
if [ "$M" = cvm ]; then
  C=https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC
  for y in $((A-9)) $((A-7)) $((A-5)) $((A-3)) $((A-1)) "$A"; do curl $OPC -m 600 -O "$C/DFP/DADOS/dfp_cia_aberta_$y.zip"; done
  for y in $((A-1)) "$A"; do curl $OPC -m 600 -O "$C/ITR/DADOS/itr_cia_aberta_$y.zip"; done
  curl $OPC -m 600 -O "$C/FCA/DADOS/fca_cia_aberta_$A.zip"
elif [ "$M" = b3 ]; then
  for y in $((A-1)) "$A"; do curl $OPC -m 900 -O "https://bvmf.bmfbovespa.com.br/InstDados/SerHist/COTAHIST_A$y.ZIP"; done
else
  echo "modo desconhecido: $M (use cvm ou b3)" >&2; exit 2
fi
ls -la
