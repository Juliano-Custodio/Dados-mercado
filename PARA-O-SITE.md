# Para o site: como ler os dados deste repositório

**Por quê.** Hoje a página de O Fundamentalista no site lê uma cópia dos dados feita no dia da publicação
(`/dados/o-fundamentalista/`). Os dados novos saem todo dia, mas não chegam ao site: em 30/11 o site mostrava
cotações de 23/11. A partir de agora os dados ficam num repositório público que se atualiza sozinho:
`https://github.com/Juliano-Custodio/dados-mercado`.

**O pedido, em uma frase:** fazer `/dados/...` do site apontar para esse repositório, com cache de uma hora,
e apagar as cópias que estão dentro do site.

## 1. No `next.config`

```js
async rewrites() {
  return [{
    source: "/dados/:caminho*",
    destination: "https://raw.githubusercontent.com/Juliano-Custodio/dados-mercado/main/:caminho*",
  }];
},
async headers() {
  return [{
    source: "/dados/:caminho*",
    headers: [{ key: "Cache-Control", value: "public, s-maxage=3600, stale-while-revalidate=86400" }],
  }];
},
```

Se preferir uma rota (`app/dados/[...caminho]/route.ts`) com `fetch(url, { next: { revalidate: 3600 } })`,
serve do mesmo jeito. O importante: o visitante recebe do nosso domínio, e o site consulta o GitHub no máximo
uma vez por hora.

## 2. Apagar do site as cópias em `public/dados/o-fundamentalista/`

Com a cópia lá, o arquivo local tem prioridade sobre o `rewrite` e a página continua velha.

## 3. Caminhos

| Ferramenta | A página pede | Vem de (no repositório) |
|---|---|---|
| O Fundamentalista | `/dados/o-fundamentalista/dados.json`, `/dados/o-fundamentalista/base/grupos.json`, `/dados/o-fundamentalista/base/series/0.json` a `9.json` | `o-fundamentalista/` (mesmos nomes de hoje) |
| Central do Tesouro Direto (nova) | `/dados/tesouro-direto/indice.json`, `macro.json` e um arquivo por tipo (`prefixado.json`, `ipca-juros.json`...) | `tesouro-direto/` |

A página do Tesouro (arquivo `tesouro.html`, entregue à parte) pede `dados/indice.json` e
`dados/<tipo>.json` em caminho relativo. Ao colocar no site, trocar o prefixo `dados/` por
`/dados/tesouro-direto/`, como foi feito no Fundamentalista.

## 4. Como conferir que funcionou

- Abrir `https://julianocustodio.life/dados/o-fundamentalista/dados.json`: o campo `"cotacao"` deve ser o
  último pregão (num dia útil, o de ontem).
- Na página, a faixa "Dados oficiais" mostra a mesma data.
- No Tesouro, a faixa "Dados oficiais" mostra "preços e taxas até" o último dia útil.

## 5. O que não muda

As páginas (HTML) continuam sendo entregues como hoje. Só os dados mudam de lugar.
