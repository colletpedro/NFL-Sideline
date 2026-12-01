# NOTICE

Este arquivo registra a atribuição e as licenças dos **dados** usados e distribuídos neste repositório.
Ele não licencia o código-fonte (veja "Código" abaixo).

## Dados

### nflverse (CC BY 4.0)

Play-by-play, rosters, schedules e demais dados públicos vêm do [nflverse](https://github.com/nflverse),
obtidos via `nflreadpy`. Licença geral do nflverse-data: Creative Commons Attribution 4.0 (CC BY 4.0),
texto em <https://raw.githubusercontent.com/nflverse/nflverse-data/main/LICENSE.md>
(citada em `docs/plans/qb-expected-interceptions-v1/DATA-AUDIT.md`). Os dados foram transformados; não há
endosso do nflverse. O escopo jurídico dos dados subjacentes (por exemplo, da NFL) não é certificado aqui.

### FTN Data via nflverse (CC BY-SA 4.0)

Os dados de charting da FTN chegam por meio do nflverse. Atribuição: **FTN Data via nflverse, CC BY-SA 4.0**
(<https://creativecommons.org/licenses/by-sa/4.0/>). Os dados foram transformados; não há endosso da FTN.

**Declaração de share-alike.** Os arquivos deste repositório que contêm ou derivam de dados FTN são
distribuídos sob CC BY-SA 4.0. Os caminhos conhecidos são:

- `docs/plans/qb-expected-interceptions-v1/evidence/cases/` (CSVs `*_events_and_ftn.csv` e
  `interception_in_ftn_0_all_plays.csv`)
- `docs/plans/qb-expected-interceptions-v1/figures/` (por exemplo `calibration_global_and_ftn.png` e `.svg`)
- `docs/plans/qb-expected-interceptions-v1/evidence/` (demais evidências que citam FTN, incl. `evaluation-models/`)
- `docs/plans/mlflow-tracking-v1/captures/04-modelo-xint-ftn-champion.jpg`

Diretórios que mencionam FTN em evidências, figuras ou capturas e que precisam de confirmação pelo dono
antes de serem tratados como derivados (a busca por texto `ftn` é ampla e pode incluir apenas menções):
`docs/plans/qb-interception-risk-baseline-v1/`, `qb-risk-temporal-calibration-v2/`,
`qb-structure-production-v1/`, `qb-progression-improvisation-lab-v1/`, `qb-risk-outcomes-lab-v1/`,
`qb-risk-lab-v1/` (evidence, figures, captures) e `docs/plans/broadcast-*/evidence/`.

Os stores científicos completos (`editorial/local-artifacts/`, ~1 GB) e o armazenamento local do MLflow não
são publicados.

## Código

O código do repositório **não** é licenciado por este NOTICE, e o repositório não tem arquivo LICENSE de
código. Nenhuma licença de código foi escolhida ou presumida. Enquanto isso não for decidido, valem os
direitos reservados padrão.

## Imagens e mídias de terceiros

Imagens e mídias de terceiros (logos, fotos e similares) não são licenciadas por este NOTICE e ficam fora
das licenças acima; o tratamento delas será decidido à parte.

## Perguntas abertas para o dono

1. Qual licença de código adotar (e adicionar `LICENSE`)? Hoje não há nenhuma.
2. Confirmar a lista de diretórios derivados de FTN acima (itens sob "confirmação").
3. Definir o tratamento de imagens e mídias de terceiros.
