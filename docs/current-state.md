# Estado consolidado — 08/12/2026

## Model Lab (hub de modelos) — estado em 08/12/2026

O centro do projeto é o Model Lab em `research/model_hub/` ([ADR-012](adr/012-model-hub-foundation.md), [ADR-013](adr/013-model-hub-publication.md)), publicado em https://nfl-sideline.vercel.app/models. Ele é independente do banco, do ETL Java/Python do dashboard e dos snapshots em `web-ui/public/data/*.json`. Para um leitor externo, o [README](../README.md) (em inglês) e o [estudo de caso](portfolio/model-lab-case-study.md) resumem o assunto.

- **No ar, seis modelos**, cada um com campeão registrado no MLflow local, cartão em `docs/plans/model-hub-v1/cards/` e JSON em `web-ui/public/data/models/` (dados até a semana 12 de 2026, gerados em 2026-12-08): `wp_pregame` (`logit_combo`), `ratings` (`elo`), `ep` (`logit_hinge_hl4`), `fg` (`logit_hinge`), `fourth` (`gbm_ctx_3rd`, com camada de decisão tentar × FG × punt escrita à mão) e `wp_ingame` (`logit_state`).
- **Resultado honesto:** o mercado de fechamento é melhor que `wp_pregame` e `ratings` no backtest 2018–2026; o `wp_ingame` (log loss 0,4616) bate o `wp` do nflverse sem linha (0,4837) e **perde** para o `vegas_wp` (0,4446), que usa a linha de apostas. Fonte: `wp_ingame.json`, `index.json`.
- **Avaliação prospectiva:** campeões congelados antes do corte (`research/model_hub/prospective/freeze.json`). Hoje há 16 jogos (semana 12) para `wp_pregame`, `ratings` e `ep`, com intervalos que incluem zero. `fg` (corte 04/12), `fourth` (18/12) e `wp_ingame` (25/12) ainda não têm jogos avaliados.
- **Registro e páginas genéricas:** o site monta a visão geral e `/models/<key>` a partir de `index.json`; painéis específicos são opcionais, via `web-ui/src/features/model-hub/registry.tsx`. Para adicionar um modelo, veja o [runbook](runbooks/model-hub-weekly.md).
- **Rotina semanal:** `research/model_hub/cli.py refresh` (aquisição, build, integridade, avaliação prospectiva e publicação dos JSON; `--check` para ensaio sem escrever). O comando existe e é testado, mas é manual: não há agendamento em CI, e publicar no site exige revisar o diff, commitar e fazer o deploy.
- **Testes (em 08/12/2026):** 343 testes coletados em `research/model_hub` (offline, dados sintéticos; rodam no `research-ci`) e 404 testes em 50 arquivos no `web-ui` (`npx vitest list`).
- **Pendente:** primeiros jogos prospectivos de `fg`, `fourth` e `wp_ingame` (semanas 13 a 16); acompanhar se os intervalos deixam de incluir zero (hoje nenhum deixa); automatizar o refresh em CI mantendo a revisão humana do diff; página do estudo de caso no site (em andamento em outra frente); modelos por jogador e monitoramento de deriva (lista de espera em `PLAN.md`).
- **Limites conhecidos:** `fg` subestima chutes longos desde 2020; `ep` tem viés de nível; `wp_pregame` superestima o mandante em cerca de 2,5 pontos percentuais; a checagem da camada de 4ª descida foi feita sobre dados já vistos no desenho (H-D18), então só a amostra prospectiva é limpa.

O restante desta página descreve o produto original (dashboard de confrontos, motor editorial e laboratório de métricas) e mantém a data de sua última atualização, 19/10/2026.

## Produto original (dashboard e laboratório editorial) — estado de 19/10/2026

Esta página sucede os estados operacionais descritos em [avaliação de cobertura](../editorial/coverage-clarity-v1/REPORT.md), [integração local](../editorial/local-integration-v1/REPORT.md) e [validação operacional](../editorial/operational-validation-v1/REPORT.md). Esses relatórios são registros históricos das respectivas entregas; suas pendências e contagens não são afirmações sobre o estado atual.

## Implementado e verificado

- Frontend: calendário e detalhe com linguagem de mercado sem favorito, confiança ou vantagem de modelo inventados. Production permanece um build estático que lê snapshots JSON; a API editorial local ainda não está conectada à interface principal.
- Caminho Gemini: prompt/cache com claims v3 e renderização Java dos quatro textos. Gemini é necessário apenas ao comando de geração Gemini; testes, exportação de snapshots e motor local por regras não o exigem.
- Motor local descritivo: seletor `local-descriptive-rules` 2.0.0, entrada 3, claims v5, renderer `controlled-claims-v5.0.2`, `LocalGenerationService` 1.1.0, CLI e servidor HTTP de loopback. Novas tentativas compatíveis com o contrato visual usam artefato interno v4; o leitor preserva v3. O motor não prevê vencedor, não aprova análises e não publica.
- Os relatórios da última validação registram 116 testes Java e 12 Python aprovados, 75 requisições HTTP reais com CLI/API e persistência após reinício nos 21 casos conhecidos, e inspeção visual em 1440 × 1000 e 390 × 844 px. A apresentação de faixas próximas de zero foi verificada nessa inspeção. São evidências dos casos conhecidos, não avaliação editorial independente.
- Nesta organização, o gate local reconstruiu Java 21 com 116 testes, executou 43 testes frontend, lint e build, e descobriu 15 testes Python nos scripts. A diferença de 12 para 15 corresponde à inclusão dos três testes de calendário na descoberta ampla; não altera o registro histórico.
- O manifesto editorial versionado contém 69 seleções aprovadas de entregas anteriores. O trabalho local por regras não modificou o manifesto, os snapshots públicos ou aprovações.

- Entrega da interface: 118 testes Java, 48 frontend, lint/build e 21 verificações HTTP reais do proxy aprovados; geração, recuperação após reinício e apresentação desktop/mobile verificadas. Fonte: [relatório da interface](../editorial/local-interface-v1/REPORT.md).

## Limites e próximo passo

- A política BASIC/FULL para o **novo motor local** ainda precisa ser definida; as regras existentes do fluxo Gemini/publicação não a definem automaticamente.
- Registrar `asOfDate` e filtrar semanas anteriores não reconstrói todo o conhecimento disponível na data: fontes, correções, disponibilidade e contexto histórico podem ter mudado.
- Os casos conhecidos servem a regressão mecânica e operacional. Não houve avaliação editorial independente, prova de generalização ou nova publicação dessas entregas.
- A [interface local de desenvolvimento](local-editorial-ui.md) está implementada em uma entrada Vite separada, com catálogo, geração explícita e recuperação de tentativas. Proxy restrito em loopback; Production segue estática. A API continua recusando Origin e sem CORS.
- E4 de apresentação e auditoria interna incorporada à branch local `codex/visual-integration-e4`, a partir de `c238d36` da frente E4: leitura rápida com papéis/períodos, limitação antes dos pontos, acesso ao histórico, foco/tabelas e ampliação de texto a 200%. Verificados 125 testes frontend (cinco falhas esperadas preservadas), 127 Java offline, contrato/lint/build, HTTP real e falhas de transporte. **Compreensão humana e amostra independente permanecem pendentes**; próximo passo: rodada curta preparada e contrato de métricas/recortes E5 antes de E6/E7. [Relatório E4](plans/visual-v1/e4/REPORT.md) e [aceite da integração](plans/visual-v1/e4/integration-review.md). BASIC/FULL e publicação não foram implementados.

## Contrato de métricas E5a

O pacote candidato `metrics-core-1.0.0` foi incorporado à branch local `codex/metrics-integration-e5a`, com suas evidências originais preservadas. A revisão adotou população classificada, denominadores por fundamento, volume independente de EPA, somas por jogo/revisão e separação entre corte do evento e disponibilidade dos bytes como base de **E5b-1 offline**. O adapter offline agora calcula essas estatísticas; **não há integração ao ETL principal, banco, Java, visual ou Production**.

O verificador sintético rejeita linhas reais fora de passe/corrida com posse/defesa nulas. O adapter E5b-1 resolveu a fronteira entre conjunto bruto e candidatos, preservando auditoria e rejeição de candidatos com times inválidos. A [decisão e errata](plans/metrics/e5a-review/REVIEW.md) acompanham o [contrato candidato](../contracts/metrics/e5a-v1/README.md); o modelo congelado continua com sua limitação original. Reexecutados 26 exemplos, 23 testes e 12 hashes; o diagnóstico histórico foi preservado.

## Adapter offline E5b-1

Incorporado à branch local `codex/metrics-integration-e5b1`, sobre os commits `d86d73b` e `9dd9397`: join calendário/PBP, fase/round, dedup/conflitos, população classificada e somas/contagens exatas por jogo/time/papel/fundamento. CLI sem banco/rede/.env; artefato interno `metrics-offline-v1`, publicação atômica em destino novo, sem sobrescrita. Estados UNKNOWN/subset e jogos sem fonte permanecem explícitos.

Revisão reproduziu 162 testes ETL, 26 exemplos/23 testes E5a, 12 hashes congelados, CLI determinística byte a byte, hashes/identidade do cálculo, recusa de sobrescrita e rejeição sem saída parcial. Auditoria opcional confirmou os seis hashes anteriores e contagens das três temporadas, sem aquisição. [Aceite e transição](plans/metrics/e5b-1/integration-review.md) e [uso do adapter](plans/metrics/e5b-1/README.md).

Persistência/proveniência E5b-2 já foi implementada e verificada no PostgreSQL local descartável descrito abaixo. Completude, encerramento, disponibilidade histórica e versão do modelo EPA seguem desconhecidos onde não há prova. E4 humano, BASIC/FULL e cinco falhas legadas permanecem pendentes.

## Persistência local E5b-2

Incorporada à branch local `codex/metrics-integration-e5b2`, sobre `95e0686`, `c6865d7` e `401a7ea`. Migration aditiva `20261009180021_metrics_persistence_e5b2.sql`: onze tabelas privadas preservam fontes, conjuntos de partições, cálculo, cobertura, somas, artefatos e receipts. Writer separado valida hashes e recalcula a semântica antes da transação; archive content-addressed conserva os bytes. Role limitada com RLS e SELECT/INSERT, sem acesso público ou integração ao pipeline principal.

A revisão reproduziu **199 testes offline e 51 PostgreSQL reais**, sem falhas/skips, checks E5a e regressão byte a byte da CLI E5b-1. Prova real: 102 inserções iniciais, zero na reexecução, revisões/receipts preservados e rollback/recuperação. A instância própria da revisão na porta 55483 foi encerrada; main, banco remoto, snapshots e consumidores permanecem intactos. [Aceite e limites](plans/metrics/e5b-2/integration-review.md).

**Pendência de infraestrutura:** stack Supabase completa/advisors não executados; o aceite é limitado ao PostgreSQL nativo descartável, não aplicação remota ou certificação completa da plataforma. Essa verificação deve preceder aplicação fora do ambiente descartável. Java, ETL semanal, backfill e visual continuam nas etapas posteriores.

## Seleção temporal E5b-3 — corrigida e integrada localmente

O candidato inicial `767cf7f` apresentou duas lacunas, registradas na [revisão histórica](plans/metrics/e5b-3-review/REVIEW.md). A correção `25ba895` foi aceita e incorporada à branch local `codex/metrics-integration-e5b3`: núcleo Python puro, CLI offline, quatro janelas, seleção de revisões e agregação exata com auditoria. Algoritmo 1.0.1, resultado v2, entrada v2 com leitura v1 preservada. Acumulada/histórica classificam os eventos e não exigem fechamento de todas as semanas; janelas semanais preservam essa exigência. Comparações recusam períodos solicitados incompatíveis.

Reproduzidos 350 testes ETL, 26 exemplos/23 testes E5a, 12 hashes, regressões byte a byte, dry-run E5b-2 sem banco e as três contraprovas corrigidas. Os oito hashes de fontes/testes e o pacote integrado conferiram com o candidato testado. [Aceite e limites](plans/metrics/e5b-3-review/CORRECTION-ACCEPTANCE.md). Em PIT, calendário com jogos futuros sem prova temporal suficiente ainda pode manter expectativa UNKNOWN; kickoff previsto não prova início efetivo. Não há certificação histórica real nem compatibilidade anunciada para consumidores result-v1.

Essa versão foi sucedida pela correção de identidades E5b-3/4 abaixo, mantendo o caminho histórico 1.0.1 separado. Main, produção, snapshots e aprovações permanecem preservados; rodada humana E4, BASIC/FULL e cinco falhas legadas continuam pendentes.

## E5b-4 — bloqueio inicial de identidade (registro de 11/10/2026)

Candidata `f2d9465`, branch `codex/metrics-materialization-e5b4`, implementa materializador isolado, leitura PostgreSQL explícita/read-only e leitor Java result-v2. O orquestrador reproduziu 410 testes ETL, checks/regressões E5a/E5b-1/2/3 e Java 21 clean verify com 154 testes sem falhas/skips. **Ainda não aceita nem incorporada:** E5b-2 preserva calculation_id de lote; o validador E5b-3 trata esse mesmo ID como projeção única por jogo. Uma contraprova com dois jogos observados no mesmo lote reproduziu IDENTITY_CONFLICT. [Revisão e critérios de correção](plans/metrics/e5b-4-review/REVIEW.md).

Esse bloqueio foi resolvido pela entrega de 12/10 abaixo. A prova PostgreSQL da candidata inicial cobre o caminho representável e não foi repetida pelo orquestrador naquela revisão. Os relatórios bloqueados foram preservados como história, sem declarar o caminho antigo completo.

## Identidades E5b-3/4 e ponte isolada — aceitas em 12/10/2026

Incorporada `60948ab` à branch local `codex/metrics-integration-e5b4`, preservando as revisões anteriores. Lote, cobertura, associação e revisão temporal têm projeções distintas; o calculation_id original admite vários jogos e cobertura compartilhada não duplica amostra. Materialization-v2 emite input-v3, algoritmo 1.1.0/result-v3 com originais explícitos. Inputs v1/v2 mantêm algoritmo 1.0.1/result-v2; Java suporta os dois pares conhecidos separadamente.

O orquestrador reproduziu **434 testes ETL e 170 Java**, checks E5a/E5b-1/2/3 e fluxo PostgreSQL real próprio para três cenários, incluindo o lote antes bloqueado. CLI byte a byte, seis leituras Java, read-only e preservação integral das linhas/timestamps/archive confirmados. Instância da revisão na porta 55486 encerrada e bind livre. [Aceite e provas independentes](plans/metrics/identities-e5b34-review/ACCEPTANCE.md).

**E5b-4 concluída no escopo isolado.** A coleta/persistência não certifica disponibilidade histórica, completude, encerramento ou modelo EPA onde faltam provas; UNKNOWN continua explícito. Não há ETL semanal conectado, consulta JPA/editorial, integração visual, backfill ou publicação. Supabase completo/advisors, E4 humano, BASIC/FULL, defeitos legados e avaliação com dados reais permanecem pendentes.

## ETL optativo E5b-5 — aceito em 12/10/2026

Incorporada a candidata `6f2ad34` à branch local `codex/metrics-integration-e5b5`, com ajuste de revisão `8391b88`: modos off (default), plan offline e local com skip-acquire/configurações explícitas de domínio e writer. Fontes congeladas, etapa privada antes do sucesso global, journal por tentativa e recuperação idempotente. Loaders/fórmulas, contratos, schema e workflow preservados. Sem atomicidade distribuída; falha posterior não apaga conteúdo privado válido.

Revisão corrigiu espaços finais no log Java e a classificação de falha inicial sem ID recebido: UNKNOWN após tentativa de start_run, NOT_STARTED antes da chamada. **498 testes ETL e 51 regressões PostgreSQL reais** aprovados; prova integrada repetida no checkout corrigido, JAR reconstruído offline e leitura temporal/Java. Zero inserções/66 reutilizações na reexecução, revisões/receipts preservados, falhas/recuperação e ausência/vazio confirmados. Todas as instâncias próprias encerradas. [Aceite, limites e evidências](plans/metrics/e5b-5-review/ACCEPTANCE.md).

O backfill limitado foi auditado na E5b-6 abaixo, sem aquisição ou aplicação remota implícita. Novo caminho semanal/Production permanece desativado; integração editorial/visual e publicação continuam pendentes.

## Backfill e auditoria real E5b-6 — aceitos em 13/10/2026

Incorporada `c5bfa75` à branch local `codex/metrics-integration-e5b6`, sem alterações dos componentes aceitos. O orquestrador reproduziu **498 testes ETL, nove do auditor, checks/hashes e a carga real em PostgreSQL próprio**: quatro Parquets/14.995.734 bytes; 2025 REG 272/272 jogos e POST 13/13; 2026 REG 32/272, PBP W1–2. Reconciliação exata de **557 coberturas e 3.804 grupos**; reexecução com zero inserções/4.978 reutilizações e registros/receipts/journals preservados. Três leituras Java passaram; instância da revisão na porta 49667 encerrada. [Aceite e prova independente](plans/metrics/e5b-6-review/ACCEPTANCE.md).

**Limite:** completude, modelo EPA, disponibilidade/ingestão histórica e encerramento continuam UNKNOWN. Os pedidos PIT ficaram sem agregados. Observação integral dos jogos 2025 não certifica completude; 2026 é um conjunto arquivado W1–2, não atualização corrente. Comparação certificada, integração editorial e publicação não foram liberadas.

Próxima preparação: política de proveniência/completude e contrato de consumo explícito de observações auditáveis/subsets/UNKNOWN, antes de anunciar comparações certificadas. Coleta prospectiva/estados de jogo e atualização de 2026 exigem entrega própria. Supabase completo/advisors, E4 humano, BASIC/FULL, defeitos legados e rollout público permanecem pendentes.

## Contrato de consumo E5c-1 — aceito em 13/10/2026

Integrado localmente em `codex/metrics-integration-e5c1`, sobre a candidata `4c3ea453312e8696a38cc2fd0206d7e0a8edb350`, com correção `0451778905076b96d6d48f8ad7c29b4c982fb6a3`. O contrato interno `metrics-auditable-observation-v1` separa integridade, cobertura, completude, compatibilidade e conhecimento temporal. Observações arquivadas reconciliadas podem ser exibidas com UNKNOWN; volume/frequência admitem comparação amostral explícita, enquanto EPA/SR exigem os requisitos de período/completude/cobertura/modelo. Elegibilidade pregame não valida tese editorial.

A revisão corrigiu três testemunhas finitas: conflito básico de compatibilidade, cortes diferentes e alvo presente entre os membros. Passaram **17 testes** (12 originais e cinco de revisão), schema, 34 observações, 17 cenários/476 decisões originais e 12 inválidos. Contraprovas antigas aceitam permissões indevidas; a correção as recusa e preserva números/linhagem. Schema e fixtures originais permanecem idênticos. [Aceite, comandos e limites](../contracts/metrics/consumption-e5c1-v1/REVIEW.md).

**Somente contrato e exemplos sintéticos:** não há projeção real, consumidor, seleção PIT nova ou coleta prospectiva. Próximo passo: projetar escolhas nominais aceitas em documentos auditáveis e bundle de linhagem, antes de adaptar a apresentação no laboratório local. Coleta prospectiva tem entrega própria; os bloqueios de proveniência da E5b-6 continuam. Nenhuma alteração de ETL/SQL/Java/frontend/snapshots, banco, aquisição, modelos, publicação, merge em main, push ou deploy.

## Projeção offline E5c-2 — aceita em 15/10/2026

Integrada sem correção de código em `codex/metrics-integration-e5c2`, sobre a candidata `3cfccdb656cbc5caf21dcfb82c1d8cb3a064a0c7`. A CLI `metrics_observations generate/validate/inspect` consome materialization-v2/input-v3 e escolha nominal explícita. Emite bundle autocontido compartilhando linhagem; a leitura revalida originais e refaz a projeção. Não há seleção latest, comparação ou PIT novo.

Reproduzidos **397 testes Python**, **17 E5c-1**, schema e validação semântica de **54 documentos**, prova real em saída nova e três adulterações com IDs/hashes externos recalculados, todas recusadas. A prova gerou o mesmo bundle da candidata: **48 observações**, 72 reconciliações por membro (48 grupos distintos, com períodos sobrepostos), BAL/DAL 2026 W1–2, NE POST2025 e a lacuna BAL W3. [Aceite e reprodução](plans/metrics/e5c-2-review/ACCEPTANCE.md).

Completude, expectativa, modelo EPA e conhecimento temporal reais permanecem UNKNOWN; arquivo vazio sem vínculo por jogo continua lacuna/null. unknownFilterFlagsN é contexto do jogo, explicitado em fieldScopes/limitações. O extrato versionado não substitui o bundle completo. Próxima entrega: **E5c-3, adaptador explícito para o laboratório local**, antes da apresentação. Coleta prospectiva, E4 humano, BASIC/FULL e demais pendências continuam separadas. Sem alteração dos componentes aceitos anteriores, banco, aquisição, modelos, processo semanal, publicação, merge em main, push ou deploy.

## Laboratório E5c-3 — integração sintética aceita em 18/10/2026

Integrado sem correção de código em `codex/metrics-integration-e5c3`, sobre a candidata `b39120b15254b6fa56da17483cbce603a1633637`. Adaptador Python chama o reader E5c-2 e reduz documentos; o Vite congela catálogo/respostas na inicialização, com rotas GET locais restritas e seleção de uma observação por vez. Valores exatos, denominadores, períodos, UNKNOWN e escopo de jogo das flags acompanham os dados. Sem comparação ou conclusão pregame.

Reproduzidos **110 testes Python**, **133 frontend**, lint/build, **120 documentos sintéticos e 12 recusas em HTTP real**, congelamento após alteração em disco, revalidação no reinício e 409 à sessão antiga. Build público normal/variáveis VITE_* hostis idênticos. Servidores próprios encerrados e porta 18083 liberada. Capturas candidatas desktop/mobile inspecionadas; a sessão Chrome da candidata não foi repetida pelo orquestrador. Cinco expected-failure legados preservados. [Aceite, provas e limites](plans/metrics/e5c-3-review/ACCEPTANCE.md).

**Gate com dados reais pendente:** bundles/materializações antigos não foram localizados; o extrato real não é fonte válida. Próximo passo é reconstruir e aceitar os bundles a partir dos originais preservados, guardá-los em diretório durável, configurar pins e repetir HTTP/browser com dados reais. Depois, reduzir a carga de leitura da apresentação mínima e avaliar compreensão humana. Não houve aquisição, banco, modelo, processo semanal, merge em main, push, publicação ou deploy.

## Recuperação real E5c-3R — aceita em 19/10/2026

Na branch isolada `codex/metrics-real-recovery-e5c3r`, sobre `ce06a629`, os quatro
Parquets originais 2025/2026 tiveram seus hashes conferidos e foram reconstruídos
pelo pipeline/writer aceitos em PostgreSQL 17.6 próprio, usando imagem Docker já
local e sem tocar no stack histórico. Auditor independente reconciliou REG2025
272/32.813, POST2025 13/1.689 e REG2026 W1–2 32/3.830; 557 associações e 3.804 grupos.
Receipts e persistência são atuais, sem retroatividade.

Materialização-v2/input-v3 e bundle completos estão em duas cópias locais duráveis
fora de `/tmp`/web-ui (162 arquivos / 249.063.080 bytes cada). A segunda cópia foi
lida com a primeira localização indisponível e restaurada em destino novo sem
banco. Archive bruto conserva receipts vinculados ao path original; portabilidade
é pelo materializado/bundle autocontido, sem reescrever receipts.

Novo bundle `sha256:2fae3be2b1ab7e5799287469ec29b9a98ff652a365ccafcb11b46c55d98ace8a`,
configurado como REAL_ARCHIVE: 48 documentos reais e 72 reconciliações por membro,
HTTP exato → DTO, Chrome desktop/mobile/teclado/reload/reinício e contraprovas
passaram. 303 pytest, 17 testes E5c-1, 26 exemplos E5a, schema de 48 documentos e
133 testes frontend/lint/build aprovados. Processos próprios encerrados. Código
aceito e checkout original preservados; sem publicação/push/merge/deploy.

Aceita na branch local `codex/metrics-integration-e5c3r` após revisão independente.
Corrigido o preflight de restore.py (`23a48e8`): destinos/config/relatório devem
ser disjuntos também do backup, sem symlinks ou `..`; nove testes novos passaram.
O orquestrador revalidou as duas cópias (162 arquivos/249.063.080 bytes cada),
restaurou uma terceira sem banco e repetiu auditoria exata das 557 associações/
3.804 grupos, HTTP real de 48 documentos/11 recusas, Chrome desktop/mobile nos
48 recortes e ciclo reinício/409 sobre cópia descartável. Reproduzidos 303 pytest
existentes, nove novos, 17 E5c-1, 26 exemplos E5a, schema dos 48 reais e 133 frontend,
lint/build. PIDs próprios encerrados e porta liberada; não houve nova carga SQL.
**Gate real local E5c-3 fechado.** Próxima frente: apresentação visual com menos
texto/detalhes técnicos antes dos números e avaliação de compreensão usando os
recortes reais. [Aceite e evidências independentes](plans/metrics/e5c-3r-review/ACCEPTANCE.md).
Completude, modelo EPA, expectativa, conhecimento/ingestão histórica e encerramento
continuam UNKNOWN; compreensão humana e comparação/pregame não foram demonstradas.
[Relatório, caminhos, identidades, provas e reprodução](plans/metrics/e5c-3r/REPORT.md).

## Política de arquivos

- **Fontes e testes:** `core-api/src`, `web-ui/src` e `scripts/` são versionados. Os scripts de avaliação e seus testes usam as fixtures abaixo sem depender de saídas ignoradas.
- **Documentação operacional:** `Spec.md`, `README.md`, `AGENTS.md`, `docs/` e relatórios de avaliação selecionados são versionados. `Handoff.md` permanece arquivo local histórico de 08/09/2026, não normativo.
- **Fixtures necessárias:** os contextos congelados de `editorial/evaluations/2026-09-26`, os 21 contextos de `editorial/coverage-clarity-v1/batch-01`, os resultados históricos v4 em `editorial/local-rules-runs` e os calendários Parquet de 2025/2026 usados por `scripts/test_local_calendar.py` são incluídos. Os Parquets são pequenos (aproximadamente 64 KiB juntos) e preservam exatamente a fonte usada no teste.
- **Evidências versionadas:** manifestos, protocolos, resultados e métricas selecionados das avaliações, a verificação HTTP, e uma imagem de cada largura inspecionada. Seus hashes e relatórios documentam a linhagem. O checkout permite executar os testes e inspecionar essas evidências.
- **Apenas local:** JARs de baseline, cópias completas de fontes históricas, respostas HTTP e tentativas operacionais reproduzíveis, `target/`, `node_modules/`, ambientes virtuais, caches, logs, HTMLs de inspeção gerados e capturas redundantes. Permanecem preservados nesta máquina. Um hash desses arquivos registra a evidência arquivada, mas **não** torna o arquivo reproduzível por um checkout novo. Um `freeze.json` histórico que inclui caminhos locais ou versões antigas de código serve à auditoria daquela execução, não como gate da revisão atual.

Os snapshots públicos em `web-ui/public/data` e o manifesto de aprovações não foram alterados por esta organização. Exportação, revisão editorial e publicação seguem etapas separadas no [runbook](runbooks/deploy-recovery.md).

## Inventário anterior à organização

O [inventário inicial com SHA-256](initial-inventory-2026-10-05.json) foi registrado antes de editar ou fazer staging: branch `main`, HEAD `a3868af056442e073c3f180f2d4681d83bb1ed31`, 1143 caminhos alterados ou novos, nenhum staged. Ele inclui o hash de `Handoff.md` sem versionar o conteúdo. SHA-256 do próprio inventário: `616bbae33a0402dce48ad22d2160adad8ad19b640897787bb3b4e9a884c0df88`.

Antes do `clean verify`, os JARs locais de baseline já estavam arquivados: integração `30c4880142f393d5314022ad5bb5ee43495757957388b1a7f805d053af2dda1c`, validação operacional `e742e8040b838356aac90a0fdbb1b0fd54df3b3ea9b763625a892bd95e6b0f7b` (SHA-256). Esses binários não integram o checkout; os hashes atestam somente as cópias locais preservadas.

## Preparação visual E0/E1

A interface local foi consolidada no commit `3a06bbb`. O [contrato visual interno v1](../contracts/visual-analysis/v1/README.md), schema, vocabulário, 20 fixtures sintéticas válidas e 15 inválidas continuam congelados. E2 projeta documentos reais por tentativa e expõe GET `/insights`; o frontend visual E3 está integrado somente ao laboratório local. O seletor, renderer e snapshot mantêm suas versões.

Cinco defeitos legados de sinal/tempo foram reproduzidos em testes expected-failure e continuam abertos. O pacote registra critérios, limites e ordens de trabalho de backend/frontend, sem abrir novas sessões ou publicar. Verificações desta preparação: [relatório estruturado](plans/visual-v1/verification.json).

## Projeção visual E2

`visual-projector-1.0.0` consome claims v5 validadas e contexto congelado para produzir observações semanais, seis encontros, achados, restrições tipadas e relações. A API HTTP local 1.2.0 oferece o documento apenas para a tentativa consultada; `visualIdentity` é o SHA-256 dos bytes persistidos de `insights.json`. POST e GET textual permanecem. O [relatório E2](../editorial/evaluations/2026-10-06-visual-e2/README.md) contém 17 documentos reais de contextos conhecidos e a lacuna de fase pós-temporada do contrato congelado. Production e snapshots públicos não foram tocados.

## Integração visual E2/E3

Branch local `codex/visual-integration-e2-e3`: cartões e séries semanais precedem o texto, que fica expansível. Legado v3 preserva leitura textual; fixtures sintéticas têm modo separado. O frontend consome os 17 documentos E2 e mantém o build público independente.

Verificados: 127 testes Java, 116 frontend (incluem cinco falhas esperadas legadas), 12 Python do contrato, lint/build e freeze E1. O roteiro HTTP executou 73 requisições de integração e 72 GETs após reinício, com identidades e bytes preservados. Browser: BAL–DAL e CHI–BAL reais, desktop/mobile, histórico/recarga, teclado e texto opcional. Nenhuma publicação ou avaliação editorial independente. [Relatório e reprodução](plans/visual-v1/integration-report.md).
