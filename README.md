# uas-c2-5g-testbed: testbed 5G reprodutível para o enlace de comando e controle (C2) de drones BVLOS

> English version (full reference, with every detail of the measurements): [`README.en.md`](README.en.md).

**Artigo (título provisório):** *Um testbed 5G reprodutível para medir a latência e a interrupção do enlace C2 de drones BVLOS*.

**Resumo (provisório).** Operações de drones além da linha de visada (BVLOS) dependem de um enlace de comando e controle (C2) com latência e disponibilidade conhecidas. Este artefato é um testbed que conecta um drone simulado (PX4 SITL + Gazebo) a uma estação de controle (GCS) **apenas** pelo plano de usuário de um núcleo 5G real (free5GC) e de uma RAN simulada (UERANSIM). O rádio é abstrato: uma fila `tc` por célula, guiada por um traço de capacidade. O testbed mede, na camada de aplicação, o atraso e a interrupção do C2 com instrumentos validados. Duas afirmações do artigo são verificadas pelo artefato: **(L)** o rádio abstrato determina o atraso do C2, com cada degrau dentro de ±10 % do previsto em 10 execuções e 2 boots; **(I)** uma troca de célula com corte de duração T_HO interrompe o C2 por aproximadamente T_HO, e a tabela de violações por tempo de sobrevivência segue a previsão escrita antes das medições.

![Arquitetura do testbed](docs/img/architecture.svg)

# Estrutura do readme.md

Este README segue o modelo do Comitê Técnico de Artefatos (CTA) do SBRC (instruções de 2026). Seções:

| Seção | Conteúdo |
|---|---|
| Selos Considerados | os quatro selos pedidos e onde está a evidência de cada um |
| Informações básicas | hardware e software necessários, arquitetura e organização do repositório |
| Dependências | versões fixadas de tudo o que é usado |
| Preocupações com segurança | riscos para o avaliador e como reduzi-los |
| Instalação | um comando, de um Ubuntu 22.04 limpo até o `ALL OK` |
| Teste mínimo | checagem rápida de que a instalação funciona |
| Experimentos | uma subseção por afirmação (L e I), com dois caminhos cada: medir de novo ou regenerar as figuras dos dados publicados |
| LICENSE | licenças do código, dos dados e dos componentes de terceiros |

Organização do repositório:

```
uas-c2-5g-testbed/
├── host/              módulos do kernel (gtp5g via DKMS, sctp, tc), modo de energia da CPU, instalador
├── compose/           override do compose, configs do UE e do gNB, assinantes, up / down / check
├── images/            drone (PX4 + Gazebo), gcs (MAVSDK, captura), cell (controlador do rádio)
├── tools/             c2probe, cellctl (rádio), análise, teste de artefato, download dos dados, figures/
├── third_party/       free5gc-compose (submódulo git, fixado em v4.3.0, nunca editado)
├── data/              manifestos SHA-256, hashes dos releases, metadados e agregados das execuções
├── docs/              roadmap, política de dados, reprodução, teste em VM, figuras
├── results/           saída bruta por execução (fora do git; publicada como GitHub Releases)
├── VERSIONS.md        versões, commits e digests fixados
├── THIRD_PARTY.md     licenças de terceiros
└── logbook.md         caderno de laboratório datado: decisões, problemas, correções, medições
```

# Selos Considerados

Os selos considerados são: **Disponíveis (SeloD), Funcionais (SeloF), Sustentáveis (SeloS) e Reprodutíveis (SeloR).**

| Selo | Evidência neste repositório |
|---|---|
| SeloD | repositório público no GitHub; dados em GitHub Releases com SHA-256 versionado no git (`data/releases.sha256`); este README com todas as seções do modelo |
| SeloF | instalador de um comando testado numa VM limpa com a configuração mínima (4 vCPU, 8 GB): instalação, `ALL OK` e voo de teste em cerca de 10 min; teste de artefato PASS em 12,7 min na mesma VM (`logbook.md`, 2026-12-18 e 2026-12-19; `data/manifests/install/`, `data/manifests/artifact/`) |
| SeloS | código separado por função (`host/`, `compose/`, `images/`, `tools/`), cada script com cabeçalho de uso; autotestes (`tools/artifact-evaluate-selftest.py`, `tools/perf-mode-selftest.sh`); cada afirmação aponta para o script e o dado que a sustentam (seção Experimentos, `docs/REPRODUCE.md`) |
| SeloR | `tools/reproduce.sh` regenera todas as figuras e tabelas do artigo a partir dos dados publicados; testado num clone limpo, com as tabelas idênticas byte a byte às do laboratório (`logbook.md`, 2026-12-19, item 6); `tools/artifact-test.sh` mede de novo as duas afirmações na máquina do avaliador |

# Informações básicas

Um drone simulado (PX4 SITL + Gazebo) fala com a GCS **somente** através do núcleo 5G (free5GC) e da RAN simulada (UERANSIM). O núcleo e o gNB são reais no nível de protocolo (N2, N3, N4, N6); só o rádio é abstrato.

- **O UE não tem caminho até a GCS fora do plano de usuário 5G.** Três redes Docker: `ran` (UE ↔ gNB), `privnet` (núcleo) e `dn` (UPF ↔ GCS). O `ue` está só em `ran`; a `gcs`, só em `dn`. A topologia garante isso.
- O PX4 compartilha o namespace de rede do `ue`, como um computador de bordo atrás de um modem.
- O UE abre duas sessões PDU: a **C2** (`10.61.0.0/16`) e uma de carga útil reservada (`10.60.0.0/16`).

**Hardware e sistema operacional:**

| Item | Mínimo: rodar o artefato | Recomendado: medir |
|---|---|---|
| Sistema | Ubuntu 22.04 (nativo ou VM completa), x86_64 com AVX. **WSL2 e Docker Desktop não funcionam**: o `gtp5g` é um módulo do kernel | idem |
| vCPU | 4 (em VM, modo de CPU host-passthrough) | 8, dedicadas |
| RAM | 8 GB | 16 GB |
| Disco livre em `/var/lib` | 20 GB | 40 GB |
| Disco de uma VM nova | 60 GB | 80 GB |
| Rede | acesso à internet para baixar cerca de 4,5 GB de imagens e pacotes | idem |
| Secure Boot | desligado, ou módulos DKMS assinados | idem |

O mínimo foi testado, não estimado: uma VM limpa (QEMU/KVM, 4 vCPU, 8 GB, 60 GB de disco) foi do primeiro comando ao `RESULT: PASS` em cerca de 10 minutos, incluindo o reboot do kernel. Com menos de 8 vCPUs dedicadas o testbed roda, mas a disputa de CPU entre PX4, Gazebo e núcleo muda as latências; por isso as faixas de aprovação do teste de artefato são mais largas que as do artigo (ver Experimentos). No Ubuntu Server, o LVM padrão não usa o disco inteiro: `sudo lvextend -r -l +100%FREE /dev/ubuntu-vg/ubuntu-lv`.

Para **regenerar as figuras** a partir dos dados publicados basta: bash, curl, tar, sha256sum e python3 com matplotlib e numpy, cerca de 1,9 GB de disco livre. Não precisa de Docker nem do 5G.

# Dependências

Tudo é instalado pelo instalador (seção Instalação). Versões exatas, commits e digests das imagens: [`VERSIONS.md`](VERSIONS.md).

| Componente | Versão |
|---|---|
| Ubuntu / kernel | 22.04.5 LTS / 6.8 HWE (`linux-generic-hwe-22.04`); o `gtp5g` é compilado com gcc-12, o compilador desse kernel |
| Docker Engine / Compose | 29.6.2 / v2 (plugin v5.3.1) |
| free5GC (free5gc-compose) | v4.3.0 (submódulo `third_party/free5gc-compose`) |
| gtp5g | v0.9.5 (DKMS, compilado num contêiner com gcc-12: `host/Dockerfile`) |
| UERANSIM | imagem `free5gc/ueransim:v4.3.0` |
| MongoDB | 4.4 (usado pelo free5GC; exige AVX) |
| PX4 SITL + Gazebo Harmonic | v1.18.0, imagem `px4io/px4-sitl-gazebo:v1.18.0` (digest fixado) |
| MAVSDK-Python / pymavlink / pyulog | 3.17.4 / 2.4.50 / 1.4.0 |
| Módulos do kernel | `sctp`, `gtp5g`; `ifb`, `sch_htb`, `sch_netem`, `cls_u32`, `act_mirred`, `sch_ingress` para o rádio |
| Análise e figuras (host) | python3 3.10, numpy 1.26, matplotlib 3.10 |

**Recursos de terceiros:** nenhum login ou chave. Imagens vêm do Docker Hub; dados, dos GitHub Releases deste repositório. Os pacotes apt e pip **dentro** das imagens não são fixados por versão; as listas instaladas ficam em `data/manifests/images/`.

# Preocupações com segurança

- **Contêineres privilegiados.** Os scripts de `host/` carregam módulos do kernel e escrevem em `/sys` por meio de contêineres privilegiados. Estar no grupo `docker` equivale a ser root no host. **Recomendação ao avaliador: use uma VM descartável** (o procedimento testado está em [`docs/vm-install-test.md`](docs/vm-install-test.md)) ou uma máquina dedicada.
- **Kernel.** O instalador pode trocar o kernel pelo HWE 6.8 (pede um reboot) e registra o módulo `gtp5g` no DKMS. Numa máquina de uso diário isso altera o sistema; de novo, prefira uma VM.
- **Rede.** O WebConsole do free5GC (login padrão `admin/free5gc`) é publicado apenas em `127.0.0.1`. Nenhuma porta do testbed é exposta para fora do host.
- **Desfazer.** `./compose/down.sh --purge` remove contêineres, redes e o volume do MongoDB; `./compose/clean-images.sh --yes --pulled` remove as imagens.

# Instalação

Num Ubuntu 22.04 limpo, como usuário comum com sudo:

```bash
sudo apt-get update && sudo apt-get install -y git
git clone --recurse-submodules https://github.com/flaviol-souza/uas-c2-5g-testbed.git
cd uas-c2-5g-testbed
./host/install-ubuntu2204.sh            # --preflight-only: só verifica a máquina, não muda nada
```

O instalador:
1. verifica a máquina (Ubuntu 22.04, x86_64, sem WSL, AVX, disco);
2. instala o kernel HWE 6.8 se outro kernel estiver rodando, e **pede um reboot: depois dele, rode o mesmo comando de novo**;
3. instala `git curl python3 linux-headers-$(uname -r)` e o Docker Engine com Compose v2;
4. adiciona o usuário ao grupo `docker` e registra e carrega o `gtp5g`;
5. sobe a pilha (`compose/up.sh`, cerca de 4,5 GB de imagens na primeira vez), roda `compose/check.sh` e o voo de teste.

**Resultado esperado:** a última linha é `RESULT: PASS`, em cerca de 10 min numa VM de 4 vCPU. Cada etapa é cronometrada em `results/install_<hora>.log`. A pilha fica de pé no fim. **Depois da instalação, saia da sessão e entre de novo** (ou `newgrp docker`), porque o shell atual ainda não tem o grupo `docker`. **Não reinicie a máquina nesse ponto**: se reiniciar, rode antes `./host/load-modules.sh && ./compose/up.sh`.

# Teste mínimo

Com a pilha de pé (logo após a instalação, ou depois de `./host/load-modules.sh && ./compose/up.sh`, cerca de 3 min):

```bash
./compose/check.sh                               # menos de 1 min
docker exec gcs python3 /gcs/smoke_test.py       # cerca de 30 s
```

**Resultado esperado:**
- `check.sh` termina com `ALL OK` (código 0). Ele verifica os 17 contêineres sem reinícios, o NG Setup do gNB, as duas sessões PDU do UE, que o UE e a GCS não compartilham rede Docker, que a sessão C2 é a de `10.61.0.0/16` sem NAT, que o MAVLink só aparece dentro do túnel GTP-U, e que o `tc` existe só na interface `ran` do gNB.
- `smoke_test.py` imprime `SMOKE TEST PASSED`: heartbeat, posição, armar, decolar a 5 m, pairar, pousar e desarmar, tudo pela sessão C2 5G.

Para parar: `./compose/down.sh` (guarda os logs em `results/<execução>/`).

# Experimentos

Cada afirmação tem **dois caminhos**:
- **(A) medir de novo** na máquina do avaliador: `tools/artifact-test.sh` roda as duas afirmações juntas, com uma checagem de aprovação fixada antes de qualquer execução (`logbook.md`, 2026-12-18);
- **(B) regenerar as figuras e tabelas do artigo** a partir dos dados publicados: `tools/reproduce.sh`, sem Docker nem 5G.

Medir tudo de novo, com o protocolo completo do artigo (30 execuções em 2 boots para a afirmação I), leva várias horas e exige a configuração recomendada; por isso o caminho (A) é uma versão reduzida das mesmas medições, e o caminho (B) cobre os números exatos do artigo. Mapa figura → afirmação → release → execuções: [`docs/REPRODUCE.md`](docs/REPRODUCE.md).

Caminho (A), as duas afirmações num comando:

```bash
tools/artifact-test.sh --dry-run    # só verifica e mostra o plano; não roda nada
tools/artifact-test.sh              # cerca de 13 min (limite 30); para a pilha no fim
```

- **Recursos:** a configuração mínima basta (4 vCPU, 8 GB RAM); cerca de 1 GB de disco para as saídas.
- **Saída:** `results/artifact_<UTC>/summary.txt` e `fig_artifact.svg`; a última linha é `ARTIFACT TEST: PASS` ou `FAIL`. Uma execução inválida é guardada como `DESCARTADA_<execução>` e repetida uma vez.
- **Configuração:** nenhum arquivo precisa ser alterado.

## Reivindicações #1 (L): o rádio abstrato determina o atraso do C2

Um degrau de capacidade na célula (1 Mb/s → 100 kb/s → 1 Mb/s) muda o atraso do C2 pelo valor previsto pela serialização e pela fila; a previsão vem de `tools/overhead.md`.

**(A) Medir de novo:** parte (L) do `tools/artifact-test.sh` acima (`tools/m3-step.sh`), cerca de 3 min.
- **Aprova quando:** cada degrau fica dentro de ±10 % do atraso adicional previsto.
- **Resultado esperado** (VM de 4 vCPU, 2026-12-19): erros de +1,2 %, +0,9 % e +0,3 %, todos dentro da faixa.

**(B) Regenerar a figura e a tabela do artigo:**

```bash
tools/reproduce.sh --only L         # cerca de 120 MB de dados, cerca de 1 min
```

- **Saída:** `results/figures/fig_step_delay.pdf` e `tab_step_delay.{csv,tex}`, a partir de 5 repetições em cada um de 2 boots: `m3_rep_2026-12-04_1..5` (release `data-m3`) e `m3_rep_2026-12-19_1..5` (release `data-m3b`), ambas com o controle RLS compartilhado.
- **Resultado esperado:**
  - **todo degrau das 10 execuções dentro de ±10 %** do atraso adicional previsto (extremos de −6,1 % e +3,5 %);
  - erro médio por degrau: boot 1 −0,43 %, +0,25 % e −0,39 %; boot 2 −1,04 %, +0,68 % e −2,05 %; os 10 juntos −0,74 %, +0,47 % e −1,22 %.
- **Outliers** (`tab_outliers.{csv,tex}`, `tab_outliers_runs.csv`): todo ponto com RTT acima da mediana do degrau + 1 ms é classificado a partir da captura da `ran` e listado um por linha.
  - Nas 10 execuções, **no máximo 0,24 % das amostras ficam sem explicação** em cada execução (o critério do roadmap é < 1 %); no total, 0,076 %.
  - A causa principal é o heartbeat do UE na fila de dados (135 pontos por boot com o controle RLS compartilhado). **Ela desaparece com o modo bypass** (0 pontos), o padrão atual.
  - O boot 1 não tem registro de carga por processo, então os seus não explicados não são reclassificados.
- **Limitação, pré-registrada e não alcançada:** o critério de erro médio dentro de ±2 % **falhou no boot 2** no degrau 3 (−2,05 %). Nos degraus de 1 Mb/s (3,1 ms), o erro acompanha a mediana da sonda de referência, medida separadamente antes do degrau, que variou de 0,39 a 0,66 ms nesse boot; a correlação é −0,9. Essa é a causa provável, identificada depois do veredito. O degrau de 100 kb/s (31 ms) ficou com erro médio de +0,25 % e +0,68 % (`logbook.md`, 2026-12-19, item 8).

## Reivindicações #2 (I): uma troca de célula com corte de T_HO interrompe o C2 por cerca de T_HO

A interrupção D é a maior lacuna entre duas mensagens recebidas, em qualquer sentido, em ±2 s de uma troca de célula, medida por dois fluxos unidirecionais de 200 Hz. Uma troca **viola** (R, T_s) se D > R + T_s, com R = 40 ms (modo stick) e tempo de sobrevivência T_s ∈ {0, 100, 300, 1000} ms (3GPP TS 22.125 e TS 22.261).

**(A) Medir de novo:** parte (I) do `tools/artifact-test.sh` acima (`tools/m4a-gap-run.sh`, modo stick, T_HO = 0, 100 e 300 ms, 8 trocas cada), cerca de 10 min, incluindo subir a pilha no perfil stick.
- **Aprova quando:** a tabela de violações sai igual à do artigo (8 trocas por linha) e cada D fica em [janela de corte, janela + 20 ms] (D ≤ 20 ms para T_HO = 0). A faixa é mais larga que os +10 ms do artigo para passar também na configuração mínima; a checagem de +10 ms é impressa como informação.
- **Resultado esperado** (VM de 4 vCPU, 2026-12-19): D de 6,0–9,2 ms, 104,2–110,7 ms e 304,5–310,5 ms para T_HO = 0, 100 e 300 ms, e as violações 0/8, 8/8 e 8/8 em T_s = 0.

**(B) Regenerar as figuras e a tabela do artigo:**

```bash
tools/reproduce.sh --only I         # cerca de 160 MB de dados, menos de 1 min
```

- **Saída:** `results/figures/tab_violations.{csv,tex}`, `fig_violations.pdf`, `fig_residual.pdf` (+ `fig_residual.csv`) e `fig_signal_vs_gap.pdf`, a partir das 30 execuções do passo C em 2 boots (release `data-stepC`). A análise das lacunas é recalculada a partir dos fluxos brutos.
- **Resultado esperado:** as 24 células da tabela de violações iguais à previsão escrita antes das execuções:

| Modo | T_HO | T_s 0 | T_s 100 | T_s 300 | T_s 1000 |
|---|---|---|---|---|---|
| stick (R 40 ms) | 0 ms | 0/40 | 0/40 | 0/40 | 0/40 |
| stick | 100 ms | 40/40 | 0/40 | 0/40 | 0/40 |
| stick | 300 ms | 40/40 | 40/40 | 0/40 | 0/40 |
| waypoints (R 1000 ms) | 0, 100, 300 ms | 0/40 | 0/40 | 0/40 | 0/40 |

Todas as figuras de uma vez: `tools/reproduce.sh` (cerca de 280 MB de dados, cerca de 1 min, 1,9 GB de disco). Cada pacote baixado é conferido contra o SHA-256 versionado no git e contra o do release, e cada execução contra o seu manifesto em `data/manifests/`; nada é sobrescrito.

**Limitações conhecidas** (detalhes em [`README.en.md`](README.en.md#known-limitations)): o rádio é abstrato (o UERANSIM não tem escalonador); o passo C cobre uma configuração, sem congestionamento e com sinal modelado; o modo stick não é conforme (a norma exige vídeo); 40 trocas por célula caracterizam a interrupção mas não demonstram uma probabilidade de falha pequena.

## Demonstração com QGroundControl (opcional, não é medição)

O QGroundControl, no host, pilota o drone **através do 5G**. A telemetria e os comandos passam pelo plano de usuário 5G até a GCS; um relay em `gcs`, depois da UPF, liga a GCS ao QGC, como uma estação de solo real.

```bash
tools/demo-up.sh --telemetry waypoints-pilot --cells 2   # 1 Hz com estado de voo e atitude; 2 células; decola no ITA
python3 tools/demo/c2-monitor.py                         # monitor ao vivo ao lado do QGC; botões "Plan", "Long switch" e "Mode"
tools/demo-switch.sh plan                                # (ou o botão) 8 trocas de 300 ms, plano sintético da etapa C
tools/demo-switch.sh long                                # (ou o botão) 1 troca longa (COM_DL_LOSS_T + 2 s): reação do PX4
tools/demo-down.sh                                       # depois: ./compose/up.sh && ./compose/check.sh antes de medir
```

Perfis: `px4-default` (tela fluida, não conforme), `waypoints-pilot` (1 Hz, para o piloto) e `waypoints` (o perfil medido, com 3 mensagens: o QGC não mostra o estado de voo). O monitor é **só um recurso visual**: nenhuma afirmação vem dele. Ele mostra o sinal modelado da célula servidora, o buraco do C2 comparado com R, o estado do PX4 e as trocas. Também redesenha qualquer execução gravada sem tela: `--save fig.pdf`. Enquanto a demo está ligada, toda ferramenta de medição se recusa a rodar. Passos, critérios de aceite e o teste do monitor: [`docs/demo.md`](docs/demo.md).

# LICENSE

- **Código:** MIT, ver [`LICENSE`](LICENSE).
- **Dados** (`data/` e os releases `data-*`): CC BY 4.0, ver [`LICENSE-DATA`](LICENSE-DATA).
- **Componentes de terceiros** mantêm suas licenças: free5GC (Apache-2.0), gtp5g (GPL-2.0), UERANSIM (GPL-3.0, com licença comercial exigida para uso comercial), MongoDB 4.4 (SSPL), PX4 (BSD-3-Clause), Gazebo (Apache-2.0), MAVSDK-Python (BSD-3-Clause), pymavlink (LGPL-3.0), pyulog (BSD-3-Clause), tshark (GPL-2.0+), tcpdump (BSD-3-Clause). Nenhum deles é redistribuído por este repositório. Tabela verificada, com a origem de cada licença: [`THIRD_PARTY.md`](THIRD_PARTY.md).
