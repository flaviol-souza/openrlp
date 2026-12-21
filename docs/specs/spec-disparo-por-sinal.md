# Especificação — Troca de célula disparada pelo modelo de sinal (opção 3)

Destinatário: agente de implementação. Responsável pelas decisões: Flavio.
Base: código do repositório (hoje OpenRLP) enviado em 2026-12-15 (`tools/cellctl.py`, `tools/signal-plan.py`, `tools/c2-gaps.py`, logbook até "Paper figures as scripts").
Regra geral: **nada roda no testbed antes de o pré-registro (seção 7) estar commitado pelo responsável.** Valem as regras de sempre: não apagar `results/`, descartes viram `DESCARTADA_*`, nenhum nome de execução é reutilizado, nenhum artefato publicado é sobrescrito.

Legenda: **[3GPP ⚠]** = vem de especificação 3GPP; o número exato da cláusula e a versão (Release 19, mesma política do M1) devem ser conferidos no documento e registrados no YAML de parâmetros antes do uso. **[H]** = hipótese de modelagem, escolhida por nós e declarada como tal.

---

## 0. Por que fazer, e o que isso permite afirmar

Hoje a troca de célula acontece por uma tabela de horários (disparador *agendado*) e a interrupção tem duração fixa. A opção 3 cria uma cadeia causal explícita:

```
trajetória + células -> nível e SINR por célula -> regra 3GPP de troca (A3, histerese, tempo de disparo)
   e de falha de enlace -> eventos (troca, falha+restabelecimento, queda sem troca) -> atuador (já validado)
   -> intervalo sem mensagem D no C2 -> violações D > R + T_s por hora de voo
```

Ganhos científicos:
1. O **número e o momento** das interrupções passam a emergir da geometria, da velocidade, da altitude e dos parâmetros de troca, em vez de serem escolhidos.
2. Com várias células e SINR (relação sinal/interferência+ruído), aparece o problema típico de terminal aéreo: muitas células com nível parecido, trocas de ida e volta e falhas de enlace.
3. A métrica **violações por hora de voo** é a taxa que a derivação do M2 (SAIL → ε) precisa. Com sinal modelado, é uma estimativa condicionada ao modelo, mas é a primeira vez que a ferramenta produz esse número.

O que **não** muda e deve ser dito: a **duração** da interrupção numa troca bem-sucedida continua sendo um parâmetro (valor fixo ou distribuição com fonte). O que fica derivado do modelo é a duração em **falha de enlace**, que sai dos temporizadores configurados.

---

## 1. Diagnóstico do código atual (o que bloqueia a opção 3)

Pontos fortes a preservar:
- A interface entre disparador e atuador já existe: o **plano de células** (`t_s,serving_cell`) que `cellctl run --plan` executa. O próprio docstring prevê que "M6 will derive the same two columns from the flight plan".
- O atuador (`switch_ue`) foi validado no passo C (C-14b: 320 casos, 0 fora do limite).
- O log do sinal modelado por tick já existe (`--signal`, `--signal-log`).

Lacunas encontradas:

| # | Onde | Problema | Consequência para a opção 3 |
|---|---|---|---|
| G1 | `cellctl run` | Um único `--t-ho` para todas as trocas | Não dá para ter troca de 100 ms e falha de 1 s no mesmo voo |
| G2 | `switch_ue` | `sys.exit` se `frm == to` | Não existe "queda sem troca" (SINR ruim, restabelecimento na mesma célula) |
| G3 | `run` | Cada troca roda em uma thread própria, sem serialização | Dois eventos mais próximos que T_HO disputam os mesmos filtros `tc` (condição de corrida) |
| G4 | `run` | O evento dispara no primeiro tick com `k*dt >= t_s` | Instante quantizado em até 100 ms; a previsão precisa usar a mesma regra ou o atuador precisa agendar pelo tempo exato |
| G5 | `c2-gaps.py` | Janela fixa de ±2 s por troca | Com eventos a menos de 4 s um do outro (ida e volta), um mesmo intervalo é atribuído a duas trocas |
| G6 | `signal-plan.py` | 2 células, sem sombreamento, sem SINR, sem filtro de medição, sem tempo de disparo; instantes de troca calculados analiticamente | Serve como linha de base; não serve como disparador por sinal |
| G7 | `run` (`sig_value`, `value_at`) | Busca linear na série a cada tick | Voos longos (milhares de linhas) aumentam o atraso do tick; usar `bisect` |

---

## 2. Arquitetura: dois disparadores, um atuador

```
                 ┌─────────────────────────────┐
 agendado ──────►│                             │
 (plano v1,      │   plano de eventos v2 (CSV) │──► cellctl run (atuador único, validado)
  como hoje)     │                             │       └─ log de eventos executados
 por sinal ─────►│                             │
 (compilador     └─────────────────────────────┘
  offline novo)
```

**Decisão: o disparador por sinal é um compilador offline**, não um laço dentro do `cellctl`.
- Motivo 1: a trajetória é sintética (não vem do PX4), então nada se perde rodando antes.
- Motivo 2: o plano compilado **é a previsão**, evento por evento, conhecida antes de rodar. A validação vira comparação direta entre o planejado e o medido.
- Motivo 3: a varredura científica (milhares de voos e sementes) roda em segundos no compilador; o testbed confirma um subconjunto.
- Trabalho futuro (declarar no artigo): disparador online alimentado pela posição do PX4, e um terceiro disparador/atuador com pilha de rádio real.

### 2.1 Formato do plano de eventos v2

`plan_v2.csv`, uma linha por evento, ordenado por `t_start_s`:

```
t_start_s,event,from_cell,to_cell,interruption_ms,cause
```

- `event` ∈ {`HO` (troca bem-sucedida), `RLF` (falha de enlace + restabelecimento, possivelmente em outra célula), `OUTAGE` (perda de dados sem troca: SINR abaixo do limiar sem chegar a falha declarada)}.
- `to_cell == from_cell` é permitido para `RLF` e `OUTAGE`.
- `cause`: texto curto e determinístico (ex.: `A3 c2>c1 +3.4dB ttt=160ms`, `T310 expired`), para auditoria.
- Cabeçalho em comentário com: versão do compilador, SHA-256 do YAML de parâmetros, semente, SHA-256 da série de sinal.
- **Compatibilidade:** o plano v1 (`t_s,serving_cell`) continua aceito e é traduzido para eventos `HO` com `interruption_ms = --t-ho`. O plano do passo C tem de produzir exatamente os mesmos eventos que hoje (regressão R1, seção 6).

---

## 3. Compilador do disparador por sinal (`tools/signal-model.py`, novo)

Subcomandos: `compile` (YAML → plano v2 + série de sinal + resumo), `sweep` (varredura offline, sem testbed), `selftest` (casos da seção 6, V0/V1).
Todo parâmetro vem de um YAML versionado no repositório (`tools/signal-models/*.yaml`), com uma coluna `provenance` por parâmetro (`3GPP TS x §y Vz` ou `[H]` ou fonte publicada com página). Nenhum número fica embutido no código.

### 3.1 Geometria e trajetória
- **Células:** N de 3 a 7 [H], em linha ou em grade hexagonal; distância entre estações, altura das antenas e potência iguais para todas [H].
- **Trajetória:** reta a velocidade e altitude constantes atravessando o leiaute [H]. Manter o triângulo do passo C como caso de regressão.
- **Amostragem:** a série é gerada num passo fixo `dt_model` igual ao `dt` do atuador ou submúltiplo dele (ver 4.4).

### 3.2 Propagação e sombreamento
- Perda por distância: manter a fórmula atual (`P(d) = P1 − 10 n log10 d`, d em 3-D) [H]. Opcional, como segundo conjunto de parâmetros: os modelos para terminais aéreos da **3GPP TR 36.777 [3GPP ⚠]**.
- **Sombreamento log-normal com correlação espacial** ao longo do percurso: processo AR(1) com correlação `exp(−Δd / d_corr)`, desvio σ e `d_corr` como parâmetros [H ou 3GPP TR 36.777/38.901 ⚠].
  - **Não usar** sombreamento independente por amostra: ele gera trocas de ida e volta artificiais.
  - Uma série por célula, independentes entre células [H]; correlação entre sites é extensão opcional.
- **Semente única por voo**, registrada; a mesma semente reproduz byte a byte a série e o plano.

### 3.3 Medição e SINR
- **RSRP por célula** (nível recebido) = perda + sombreamento + potência.
- **SINR da célula servidora** = S / (Σ das outras células + ruído), todas transmitindo [H: carga total; ruído com valor declarado].
- **Filtro de medição de camada 3** [3GPP ⚠, TS 38.331, filtragem de medidas]: `F_n = (1 − a) F_{n−1} + a M_n`, `a = 1/2^(k/4)`, sobre amostras a cada período de medição `T_meas` [H]. A regra A3 usa os valores filtrados. Confirmar a fórmula e a cláusula.

### 3.4 Regra de troca (evento A3)
- Condição de entrada [3GPP ⚠, TS 38.331, evento A3]: vizinha filtrada > servidora filtrada + offset + histerese, sem interrupção, durante o **tempo de disparo** (TTT). Usar apenas os valores de TTT e histerese **permitidos pela especificação** (conferir a lista).
- Entre várias vizinhas que satisfazem a condição, troca para a de maior nível filtrado.
- **Durante a interrupção de um evento, nenhuma regra é avaliada** e os contadores de TTT são zerados ao fim do evento. Isso também garante que eventos não se sobreponham (ver 4.3).

### 3.5 Falha de enlace (RLF) e queda sem troca
- **Monitoração do enlace** [3GPP ⚠, TS 38.331 temporizadores/contadores e TS 38.133 limiares Qout/Qin]: SINR da servidora < Qout em N310 avaliações seguidas inicia T310; SINR > Qin em N311 avaliações seguidas cancela T310; T310 expirado = RLF declarada.
- **Hipótese de dados [H, declarar]:** enquanto SINR < Qout, os dados do usuário são perdidos.
  - Se T310 for cancelado, o trecho com perda vira um evento `OUTAGE` com a duração observada.
  - Se T310 expirar, o evento é `RLF` com interrupção = (início do trecho abaixo de Qout) até (fim do restabelecimento). O restabelecimento tem duração `T_reest` [H, valor declarado] e vai para a célula de maior nível filtrado no instante da falha.
- **Falha da troca:** se a SINR da célula-alvo estiver abaixo de Qout no instante da execução, a troca falha e segue o caminho `RLF` [H].
- Os limiares Qout e Qin são definidos na especificação em termos de taxa de erro de bloco; aqui são aproximados por valores de SINR [H, declarar o valor e a justificativa].

### 3.6 Duração da interrupção numa troca bem-sucedida
- Parâmetro `t_ho_ms` (fixo) ou `t_ho_dist` (arquivo com amostras e fonte publicada, com página). Valores de referência só com fonte (**TS 38.133 [3GPP ⚠]** para requisito de interrupção; medições publicadas com página). Sem fonte, o valor é [H] e entra assim no artigo.

### 3.7 Saídas do `compile`
- `plan_v2.csv` (seção 2.1).
- `signal_v2.csv`: por amostra, RSRP bruto e filtrado de cada célula, SINR da servidora, célula servidora, estado (normal, TTT em contagem, T310 ativo, em interrupção).
- `summary.json`:
  - número de eventos por tipo;
  - trocas de ida e volta (definição [H]: retorno à célula anterior em menos de `T_pp`);
  - tempo total sem dados;
  - para cada modo e T_s, **violações previstas** = eventos com `interruption_ms` + 10 ms > R + T_s (os 10 ms são a banda do C-14b); *(Nota, 21/12/2026: o código usa D previsto = `interruption_ms` + 7 ms com a faixa de ±10 ms em volta de R + T_s, gerando três classes; ver `summarize` em `tools/signal-model.py`.)*
  - violações por hora de voo.

---

## 4. Atuador (`tools/cellctl.py`): mudanças mínimas

O atuador validado não pode mudar de comportamento para o plano antigo. Cada mudança abaixo vem com sua verificação.

- **A1. Interrupção por evento.** `run --plan` aceita v1 e v2. Em v2, cada evento usa sua própria `interruption_ms`.
- **A2. Evento sem troca (`OUTAGE`, e `RLF` com `to == from`).** Nova função que instala e remove o filtro de descarte **sem** repontar os filtros de dados. Reutilizar exatamente o código de instalação e remoção de `switch_ue` (mesma prioridade, mesma classe 40, mesmos instantes registrados) para a validação C-14b continuar valendo.
- **A3. Um único executor de eventos, em fila.**
  - Substituir uma thread por troca por **uma** thread trabalhadora com fila FIFO.
  - Se um evento estiver previsto para começar antes de o anterior terminar, a execução é marcada **INVALID** (código de saída 4) e o evento é registrado. O compilador garante, por 3.4, que isso não aconteça. O atuador só verifica.
- **A4. Instante exato.**
  - O executor espera até o **instante exato** de cada evento no relógio monotônico (mesma espera ativa já usada para o `deadline`), independente do tick de 100 ms.
  - Registrar `start_lag_ms` = início efetivo − instante planejado.
  - Critério [H, fixar no pré-registro]: p99 de `start_lag_ms` ≤ 5 ms; acima disso a execução é INVALID.
- **A5. Log do sinal:** aceitar `signal_v2.csv` e registrar por tick o SINR e o estado, além do nível.
- **A6. Busca na série:** trocar a busca linear por `bisect` em `sig_value` e `value_at`. O autoteste do ritmo do tick continua valendo.
- **A7. Log de eventos executados:** os campos atuais de `SWITCH_FIELDS` mais `event`, `planned_t_start_s`, `start_lag_ms`, `interruption_ms`.

---

## 5. Análise (`tools/c2-gaps.py`, `tools/c2-gap-aggregate.py`)

- **B1. Janela por evento sem sobreposição.**
  - A janela de cada evento vai de `t_start − 0,5 s` até o menor entre `t_end + 2 s` e o início do próximo evento.
  - Um intervalo é atribuído ao evento cuja janela contém a mensagem que o fecha.
  - Para o plano v1 com eventos espaçados de 10 s, o resultado tem de ser idêntico ao atual (regressão R2).
- **B2. Métrica no nível do voo** (nova, independente de eventos):
  - todos os intervalos > R + T_s ao longo do voo inteiro (fora do aquecimento), contados e convertidos em **violações por hora de voo**;
  - cada violação é atribuída a um evento (HO, RLF, OUTAGE) ou marcada **"não atribuída"**.
  - **Violações não atribuídas devem ser zero.** Se houver alguma, é artefato do testbed (fila, UERANSIM, `tc`) e precisa ser investigada antes de qualquer conclusão.
- **B3. C-14b por tipo de evento:** D ∈ [`window_ms`, `window_ms` + 10 ms] para HO, RLF e OUTAGE separadamente, com a mesma regra "instrumento validado só se nenhum caso ficar fora".
- **B4. Comparação planejado × medido, por evento:** violação prevista (do `summary.json`) contra violação medida, para cada modo e T_s. Tabela de concordância.

---

## 6. Escada de validação (mesma disciplina do passo C)

Nenhum degrau começa antes de o anterior passar. Cada critério é escrito no logbook **antes** de rodar.

**V0. Testes determinísticos do compilador (offline, sem testbed).** Cada caso tem resposta conhecida, calculada à mão ou analiticamente:
1. 2 células, sem sombreamento, sem filtro (k = 0), TTT = 0: os instantes de troca são o cruzamento da margem de histerese. Regressão contra `signal-plan.py plan` no triângulo: mesmos 8 eventos e mesmos níveis.
2. Mesmo caso com TTT > 0: cada troca atrasa exatamente TTT, arredondado para o passo de medição.
3. TTT maior que o tempo em que a condição A3 se mantém: nenhuma troca.
4. SINR forçada abaixo de Qout por um tempo menor que a detecção mais T310: um evento OUTAGE e nenhuma RLF. Por um tempo maior: uma RLF com a interrupção esperada.
5. Execução de troca com a alvo abaixo de Qout: o caminho RLF é seguido.
6. Nenhum par de eventos se sobrepõe, em todos os casos.

**V1. Propriedades do compilador (offline).**
- **Reprodutibilidade:** mesma semente e mesmo YAML geram o mesmo SHA-256 do plano e da série.
- **Comportamento médio**, em pelo menos 200 sementes: a taxa de troca não aumenta quando a histerese ou o TTT aumentam; as trocas de ida e volta diminuem com histerese maior.
  - Isto é verificado **em média**, não semente a semente, porque com sombreamento não é garantido por realização. Relatar a curva; não transformar em asserção por semente.

**V2. Atuador no testbed (verificação funcional, não é dado do experimento).** Um plano v2 sintético com eventos conhecidos, por exemplo:
- HO de 100 ms;
- OUTAGE de 300 ms;
- RLF de 1000 ms para outra célula;
- RLF de 1000 ms para a mesma célula;
- dois eventos separados pelo mínimo permitido.

Critérios:
- C-14b por tipo de evento;
- `start_lag_ms` dentro do limite;
- zero violações não atribuídas;
- o RLS (o canal de controle do emulador de rádio) nunca é descartado, verificado por captura como no passo 3.

**Regressões:**
- **R1:** o plano do passo C, lido como v1, gera os mesmos 8 eventos (mesmos instantes, mesmas células).
- **R2:** a análise B1 aplicada aos dados do passo C reproduz a tabela de violações e o C-14b publicados.

**V3. Experimento E (seção 7), só depois de V0–V2.**

---

## 7. Experimento E — rascunho de pré-registro (a fixar pelo responsável)

**Pergunta.** Com troca de célula disparada pelo sinal modelado, como as violações do C2 por hora de voo dependem da histerese, do tempo de disparo, da velocidade e da altitude? E o testbed reproduz, evento por evento, o que o compilador prevê?

**Duas partes, com papéis diferentes:**
1. **Varredura offline (resultado de modelo).**
   - Fatores, todos [H] a fixar:
     - histerese, em 3 níveis da lista permitida;
     - TTT, em 3 níveis da lista permitida;
     - velocidade, ex.: 10, 20, 30 m/s;
     - altitude, ex.: 30 e 120 m;
     - leiaute, ex.: 5 células em linha.
   - Pelo menos 500 sementes por configuração.
   - Saídas:
     - trocas por km;
     - trocas de ida e volta por km;
     - RLF e OUTAGE por hora de voo;
     - violações previstas por hora de voo, por modo (stick, waypoints) e T_s, com intervalo de confiança exato de Poisson.
   - **Isto é resultado do modelo, e assim deve ser escrito.**
2. **Confirmação no testbed.**
   - Escolher **antes** 3 configurações da varredura:
     - uma sem eventos longos;
     - uma com trocas de ida e volta;
     - uma com RLF.
   - 5 voos (sementes) cada, em 2 boots, com os planos compilados e seus hashes commitados antes de rodar.
   - **Previsão por evento:** o plano diz, para cada evento, se ele viola R + T_s em cada modo e T_s.
   - **Critério de concordância:** 100% dos eventos com classificação medida igual à prevista, excluídos os eventos cuja interrupção prevista caia a menos de 10 ms do limite. Esses são listados à parte, porque estão dentro da resolução do instrumento.

**Métricas secundárias, sem veredito:** D por tipo de evento; `start_lag_ms`; violações não atribuídas (esperado 0); latência de ida fora dos eventos.

**Ligação com o M2 (só no texto, com a ressalva):** a taxa de violações do stick por hora de voo é uma estimativa, condicionada ao modelo de sinal, da taxa de interrupções longas usada na derivação SAIL → ε.

**Observação opcional:** se o fluxo MAVLink do PX4 estiver ativo, registrar no log do PX4 os eventos de perda de enlace de dados (failsafe) e alinhá-los com os eventos. Isso não entra nos critérios.

---

## 8. O que não afirmar (vai para as limitações)

- O sinal é modelado: geometria, propagação, sombreamento e ruído são [H]. As taxas por hora de voo valem para o modelo, não para uma rede real.
- A interrupção numa troca bem-sucedida é um parâmetro, não um resultado.
- A troca no emulador é **reapontamento de filas + descarte**; não executa o procedimento de troca do 3GPP no núcleo nem no UERANSIM.
- A regra de dados "SINR < Qout ⇒ perda" é uma simplificação.
- Trajetória sintética, não a posição do PX4.

---

## 9. Ordem de trabalho e critérios de pronto (até 3 semanas)

| Semana | Entrega | Pronto quando |
|---|---|---|
| 1 | Compilador: 3.1–3.4 (sem RLF), YAML com proveniência, plano v2, V0 casos 1–3, R1 | V0 1–3 passam; R1 idêntica; valores [3GPP ⚠] conferidos e com cláusula no YAML |
| 1–2 | Atuador A1–A7 e análise B1–B4 | R2 idêntica; testes offline das funções de análise com dados sintéticos de resposta conhecida (como o `c2-gaps-selftest.py`) |
| 2 | Compilador 3.5–3.7 (RLF, OUTAGE), V0 casos 4–6, V1 | V0 completo; V1 com as curvas médias relatadas |
| 2 | V2 no testbed | C-14b por tipo, lag dentro do limite, 0 não atribuídas |
| 3 | Pré-registro do Experimento E commitado; varredura offline; confirmação no testbed; figura e tabela no `make_all.py` | Concordância avaliada pela regra fixada; figuras geradas por um comando |

**Fora de escopo agora:** disparador online a partir do PX4; pilha de rádio real (OpenAirInterface ou srsRAN); opção 2 (descartar ou segurar), que fica para depois se houver tempo.

---

## Emendas (2026-12-15, após `docs/3gpp-check.md`; decididas pelo responsável)

O texto acima é a versão recebida e não foi editado. As emendas abaixo prevalecem sobre ele. As cláusulas e os valores conferidos estão em `docs/3gpp-check.md`.

**Decisões que motivam as emendas:**
1. O A3 gera um relatório de medição, e a troca vem depois. Novo parâmetro `t_decision` [H]: atraso entre o relatório e o início da troca. A varredura usa pelo menos dois valores, com 0 como limite inferior. Esse atraso não interrompe dados, mas aumenta a chance de a servidora piorar antes da troca, que é o caminho da troca tardia que vira falha de enlace. A condição de saída A3-2 também é implementada e cancela o tempo de disparo em andamento.
2. O limite da TS 38.133 é a referência para a interrupção, e 100 e 300 ms ficam como casos de estresse. No pré-registro, T_HO ∈ {limite calculado da 38.133 com os termos [H] listados (≈ 62 ms no exemplo), 100, 300}.
   - O limite é um **requisito máximo**, não um valor típico.
   - 100 e 300 ms representam uma rede fora do requisito ou degradada.
   - **Frase para o artigo:** com D ≈ T_HO + 7 ms, mesmo uma troca no limite da norma (~69 ms) passa do R = 40 ms do stick quando T_s = 0, e fica abaixo quando T_s = 100. **O T_s decide até para uma rede que cumpre a norma.** Como 62 ms é um teto, a formulação é "não se pode excluir a violação".
3. O sombreamento padrão segue a TR 36.777 (novo sorteio a cada 25 m, A.2.4). O AR(1) vira variante de sensibilidade. Se a conclusão (violações por hora de voo, tendências com histerese e TTT) mudar entre os dois, isso é resultado e vai para o artigo. O sorteio a cada 25 m cria degraus no sinal que podem inflar as trocas de ida e volta, e o teste de sensibilidade responde a isso.
4. LOS fixo por voo, com um sorteio por enlace (célula), conforme a probabilidade por altura da Tabela B-1 (fórmula conferida em `docs/3gpp-check.md`).
5. Os eventos aéreos do Release 18 (H1/H2, A3H1/A3H2, `numberOfTriggeringCells`) ficam como trabalho futuro. No artigo: "the trigger is structured to accept the Rel-18 altitude-dependent events".
6. `docs/3gpp/` fica no `.gitignore`. Versionam-se `docs/3gpp/MANIFEST.md` (arquivo, versão, data, SHA-256, URL) e `docs/3gpp-check.md`.

**Emendas ao texto:**

- **E1 (3.4)** A3 = relatório de medição. Entrada A3-1 e saída A3-2 de TS 38.331 §5.5.4.4, com Ofn = Ocn = Ofp = Ocp = 0 [H] e Off = a3-Offset. Após o relatório, a troca começa `t_decision` depois (parâmetro [H]). A avaliação usa só as amostras filtradas (passo X).
- **E2 (3.3)** Filtro L3 em dB, a cada X = 200 ms (38.133 Tab. 9.2.5.2-1 com Kp = 1, CSSFintra = 1, SMTC ≤ 40 ms [H]). O k vem da lista de `FilterCoefficient` (padrão 4). TTT efetivo = ceil(TTT/X)·X: registrar no resumo e usar na previsão (V0, caso 2).
- **E3 (3.5)** Indicações de fora e de dentro de sincronismo a cada `TIndication_interval` (≥ 10 ms, 38.133 §8.1.6), avaliadas sobre a SINR média em janelas de 200 ms (fora) e 100 ms (dentro) (Tab. 8.1.2.2-1). N310, N311 e T310 vêm das listas de §6.3.2. Qout e Qin em SINR são [H], com varredura de sensibilidade de ±2 dB em torno do valor escolhido e a fonte do valor registrada (ou [H] sem fonte).
- **E4 (3.6)** T_HO de referência = limite de 38.133 §6.1.1.2.2, calculado com os termos [H] listados no YAML. 100 e 300 ms = casos de estresse (rede fora do requisito).
- **E5 (3.2)** Sombreamento padrão = novo sorteio log-normal a cada 25 m por enlace (TR 36.777 A.2.4). Variante de sensibilidade = AR(1), com d_cor da TR 38.901 Tab. 7.5-6 (valor terrestre, [H] para terminal aéreo). LOS/NLOS sorteado uma vez por enlace e por voo (A.2.3), com a probabilidade da Tab. B-1. Perda e σ das Tab. B-2 e B-3, conferidas no PDF.
- **E6 (7)** Os fatores do Experimento E usam só valores das listas conferidas. `t_decision` e a variante de sombreamento entram como fatores secundários.
- **E7** Repositório: `docs/3gpp/` no `.gitignore`. Versionar `docs/3gpp/MANIFEST.md` e `docs/3gpp-check.md`.

## Emendas E8-E10 (2026-12-15, after phase 1 review)

**E8 (3.4).** TTT restarts at every measurement evaluation that does not satisfy A3-1 (TS 38.331 §5.5.4.1). A3-2 only withdraws a pending report during `t_decision` [H].

**E9 (3.3–3.6).** Mobility defaults come from TR 36.777 Table A.2.1-1: TTT 160 ms, A3 offset 2 dB, k = 1, Qout/Qin −8/−6 dB, T310 1 s, N310/N311 1/1, preparation 50 ms = `t_decision`, RSRP error 1.22 dB, and minimum stay 1 s. The L3 filter receives one 200 ms L1 aggregate and updates every 200 ms in this model; the 10 ms `MeasurementInterval` is used to form that aggregate. The coefficient is therefore `a = 1/2^(k/4)` with the reference input interval X = 200 ms, not a 10 ms coefficient. A3 is evaluated at every filtered 200 ms update. The 1.22 dB error uses the flight seed and is covered by the reproducibility test; V0 uses zero error.

**E10 (3.6/7).** `T_HO` is 40 ms as the principal value (TR 36.777 Table A.2.1-1, `HOExecutionDelay`); 62 ms is conservative sensitivity (TS 38.133 §6.1.1.2.2, with the listed [H] terms); 100 and 300 ms are stress cases. Before running, events with `|T_HO + 7 ms − (R + T_s)| < 10 ms` are excluded from the concordance count and listed separately. This is the instrument-resolution band. With the 3GPP execution value, D ≈ 47 ms: stick with T_s = 0 is at the limit within resolution, while T_s = 100 ms is below the limit; this is a model prediction, not a result.

**Offline geometry sensitivity.** The main scenario remains UMa-AV at 3.5 GHz. The offline sweep also uses lateral offsets 0 m and 150 m from the line of sites before any conclusion. RMa-AV is secondary and offline only. V0–V2 do not use either aerial scenario.
