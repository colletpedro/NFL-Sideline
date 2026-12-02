# Plano: hub de modelos no site (v1)

Decisão: [ADR-013](../../adr/013-model-hub-publication.md). Branch `codex/model-hub-site`, a partir do `main` em
`4a94132`.

## Escopo

1. **Exporter** `research/model_hub/publish.py` + `cli.py publish --out <dir>`:
   - `index.json`: semana dos dados, corte prospectivo e um resumo por modelo.
   - `wp_pregame.json`: backtest (tabela de modelos, por temporada, calibração), prospectiva (jogo a jogo, por
     semana, acumulado com IC por bootstrap) e a próxima semana (modelo × mercado com o aviso de que não é edge).
   - `ratings.json`: backtest, prospectiva, ranking de forças (Elo atualizado online com os hiperparâmetros do
     champion) e margem prevista da próxima semana.
   - `ep.json`: backtest, calibração e prospectiva por semana contra o EP do nflverse, com bootstrap por jogo.
2. **Contrato** em `docs/model-hub-contract.md`.
3. **web-ui**: rotas `/models` (visão geral) e `/models/:key` (detalhe), item "Models" no cabeçalho, gráficos com
   Recharts e testes com Vitest.
4. **Publicação** dos JSON gerados com os dados até a semana 12 de 2026.

## Fora do escopo

Modelos novos (próxima sessão), mudanças no exporter Java, nos snapshots, na ETL e no core-api.

## Verificação

- Testes Python do exporter (contrato, determinismo, bootstrap, ausência de campos proibidos e da palavra "edge"
  fora do aviso).
- `npm test`, `lint` e `build` do web-ui.
- Conferência visual em `localhost` (desktop e celular, claro e escuro).
- CI do PR e preview da Vercel.
