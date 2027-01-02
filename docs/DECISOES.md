# Decisões

Registro do que foi decidido em 2026-10-05 (D1 a D12), depois das medições resumidas no fim deste documento, em
2026-11-11 (D13 e D14), em 2026-12-24 e 25 (D15 a D19), na revisão de 2026-12-28 (D20 a D25) e em 2027-01-02 (D26 a
D29). As propostas até a D19 foram aceitas como estão; onde o que foi feito saiu diferente do decidido (D1, D9, D10), a
seção da decisão diz como ficou.

## Resumo

| # | Decisão | Escolha |
|---|---|---|
| D1 | Repositório | Público, anônimo, com a convenção de nomes e idiomas do README (público de fato desde 2026-11-11) |
| D2 | Formato do pacote | SQLite com FTS4, lido pelo SQLite do sistema; um arquivo por estado mais uma base nacional |
| D3 | Compactação | zstd nível 19; o banco é descompactado uma vez, na instalação |
| D4 | O que entra na etapa A | Lugares, ruas, rodovias por município e pontos de interesse do OpenStreetMap, mais os polígonos de bairro |
| D5 | Regra de juntar ruas | Mesmo município, mesmo nome, trechos que se tocam ou com as pontas a menos de 60 m |
| D6 | "Que rua é esta?" | Entra na etapa A, com o traçado de cada trecho simplificado a 10 m |
| D7 | Tipos de ponto de interesse | Todos os que têm nome, mais os de viagem sem nome, mais aeroporto, cachoeira, pico, mirante e autódromo |
| D8 | Regras de busca | Tabelas dentro do pacote: abreviações, formas, números por extenso, categorias, "cidade de" dispensável |
| D9 | Endereço com número (etapa B) | Depois da etapa A, pelo CNEFE do IBGE; feito como a escada de números de cada rua, sem quadra e lote (abaixo) |
| D10 | Postos da ANP (etapa C) | Depois da etapa A; feito com o ponto que a API da ANP traz, não pelo CNEFE (abaixo) |
| D11 | Ciclo | A cada 29 dias, dois disparos diários, geração extra por data, 3 gerações guardadas |
| D12 | Nome | Sabiá (`sabia`) é o nome definitivo |
| D13 | Coordenadas (2026-11-11) | WGS84; latitude primeiro no banco e no `bbox` do catálogo, mantida (não migra para a ordem do GeoJSON) |
| D14 | Reprodutibilidade (2026-11-11) | Só a geração corrente; dependências travadas com hash e actions fixadas pelo SHA |
| D15 | CEP (2026-12-24) | Tabela própria, `postal_code`, do CNEFE e do OpenStreetMap; o resultado diz se o CEP é da rua, do bairro ou da cidade |
| D16 | Escolas do INEP (2026-12-25) | Só as ativas, com ponto, que se prova serem outra que as do pacote: repetir uma escola é pior que não ter uma |
| D17 | Km das rodovias estaduais (2026-12-25) | São Paulo e Goiás, só o km que uma segunda fonte confirma: 16.792 dos 17.046 km e 187 dos 21.415 |
| D18 | Cidade e número (2026-12-25) | A cidade digitada vem antes da rua que tem o número na escada |
| D19 | Quadra e lote (2026-12-25) | No DF, as quadras, os conjuntos e os blocos do CNEFE entram como ruas; na busca, a quadra e o lote que não estão no pacote saem da conta |
| D20 | A trava das buscas e o mapa que muda (2026-12-28) | Até 2% das buscas de conferência podem falhar, como aviso; município, CEP e km de rodovia, nunca |
| D21 | O bairro do Censo (2026-12-28) | Sem área de bairro no mapa, vale o bairro que os endereços do Censo em volta dizem; onde os dois discordam, o registro se acha pelos dois |
| D22 | O número dentro do nome (2026-12-28) | "Rua Vinte e Cinco de Março", "Praça João XXIII" e "Rua Primeiro de Maio" se acham também em algarismo |
| D23 | O estado no fim da busca (2026-12-28) | "Campina Grande - PB" é a cidade: o estado do pacote, depois de um lugar, não é palavra a procurar |
| D24 | A rua perto do bairro citado (2026-12-28) | Sem nada com o bairro digitado, a rua a até 1 km dele: "avenida t 63 setor bueno" |
| D25 | A rua com nome de letra (2026-12-28) | Sem nada, o número depois de uma letra solta é o da casa: "rua b, 100" |
| D26 | O ponto da quadra em Goiás (2027-01-02) | A busca com quadra e lote vai para o ponto da quadra na rua, e não para o meio dela |
| D27 | O endereço escrito como nos cadastros (2027-01-02) | "s/n", "Qd12 Lt5", "Q. 12, L. 5", "12-A", "2º andar" e "fundos" se leem |
| D28 | O endereço inteiro (2027-01-02) | Sem nada, só a rua, com o número, na cidade: o complemento e o bairro que o pacote não conhece saem da conta |
| D29 | Perto primeiro (2027-01-02) | Sem a cidade no texto, a rua a até 30 km de quem procura vem antes da de mesmo nome, mais longe, que tem o número ou o bairro |

## D1: repositório público

Decidido como "público desde o começo", mas o repositório ficou **privado até 2026-11-11**: o `catalogo.json` e os
pacotes das releases respondiam 404 a quem não tinha acesso, e o app consumidor não conseguia baixá-los. Em 2026-11-11
o histórico (45 commits) foi conferido (sem segredos, e-mails pessoais ou caminhos de máquina) e o repositório
**passou a ser público**; desde então o `catalogo.json` (pelo `raw.githubusercontent.com` também) e os pacotes
respondem sem autenticação.

## D2: SQLite com FTS4, lido pelo SQLite do sistema

O SQLite que vem no Android é compilado com FTS3 e FTS4, **sem FTS5 e sem R-Tree**. Um banco de teste de Goiás
(121 mil registros, FTS4 sem conteúdo duplicado, tokenizador simples, prefixos de 2 e 3 letras) abriu no SQLite 3.22
do Android 10 e respondeu igual ao do computador, de 0 a 5 ms por consulta. FTS5 e R-Tree deram "no such module".

Consequências:

- O FTS4 não ordena por relevância: a ordenação fica no código de quem consome (as regras são as de D8).
- "Mais perto" não usa R-Tree: cada registro tem o número do quadrado do zoom 13 (~5 km, `cell`), e a busca olha os 9
  quadrados em volta, com um índice comum.
- O texto do índice vem sem acento e em minúsculas, feito pelo gerador: quem consome não depende de como o SQLite do
  aparelho trata acento.

## D3: zstd 19

Um terço do tamanho do banco, ou menos, e rápido de descompactar com pouca memória. O banco é descompactado uma vez, na
instalação, e lido no lugar.

## D4: o que entra

| Classe (`cls`) | O que entra |
|---|---|
| `place` | Pontos `place=` com nome (cidade, vila, povoado, bairro, localidade) e as áreas de bairro sem ponto |
| `street` | Vias com nome, com os trechos da mesma rua juntados (D5) |
| `road` | Uma por rodovia (`ref`) em cada município: "BR-153 em Anápolis" |
| `poi` | Pontos de interesse (D7) |

Os municípios vêm do IBGE, não do OpenStreetMap: muita sede de município está marcada como vila no OpenStreetMap, e
somando cidades e vilas grandes dá menos que os 5.570 municípios.

**Bairros por polígono.** As relações do OpenStreetMap trazem pouco em nomes (+1,7% de registros em Goiás), mas muito
em bairros: 750 bairros de Goiás só existem desenhados como área. Com o polígono, o bairro de cada rua sai de "a rua
está dentro do bairro". Fora das áreas, o bairro é o do Censo (D21); o ponto de bairro mais próximo, a até 500 m, é a
reserva da reserva.

## D5: juntar os trechos de uma rua

No mesmo município e com o mesmo nome, os trechos que se tocam (mesmo nó) ou cujas pontas ficam a menos de 60 m viram
um registro. Medido em Goiás:

| Regra | Registros | Av. Anhanguera, Goiânia | Av. Goiás, Goiânia | Rua local juntada com mais de 3 km |
|---|---:|---:|---:|---:|
| Meio dos trechos a menos de 440 m | 78.112 | 8 | 1 | 140 |
| Trechos que se tocam | 83.654 | 11 | 4 | 148 |
| **Se tocam, ou as pontas a menos de 60 m** | **74.795** | **5** | **1** | 161 |

"Se tocam" sozinho separa demais (rotatória, pista dupla, um pedaço sem nome no meio). As "Rua 10" de setores
diferentes ficam separadas. Juntar errado aparece como uma rua local com mais de 3 km de ponta a ponta: esses casos
vão para o relatório de cada geração.

## D6: "que rua é esta?"

O traçado de cada trecho de rua, simplificado a 10 m, acertou a rua de 99% de 4.000 pontos de teste em Goiás com
8 MB a mais; um ponto a cada 50 m acertou 95% com 47 MB, e um ponto por trecho, 60%.

## D7: pontos de interesse

Entram os pontos e áreas com `amenity`, `shop`, `tourism`, `leisure`, `craft`, `office`, `healthcare`, `emergency`
ou `historic` que têm nome, e os de viagem mesmo sem nome (posto, hospital, polícia, farmácia, borracharia, oficina,
pedágio e parecidos). Numa comparação de 50 buscas em Goiás com um geocodificador online feito do mesmo
OpenStreetMap, faltaram tipos que agora entram: aeroporto (`aeroway`), cachoeira, pico, mirante e autódromo.

## D8: regras de busca dentro do pacote

As 50 buscas de Goiás acertaram o primeiro resultado em 37; os erros pediram regras que vão em tabelas dentro do
pacote, para melhorar sem trocar o código de quem consome:

- **Abreviações:** "av" → avenida, "r" → rua, "cap" → capitão, "dr" → doutor.
- **Formas:** "rodoviária" e "rodoviário".
- **Números por extenso:** "14" e "quatorze" casam (o gerador grava as duas formas no índice).
- **Categorias:** "posto" vira filtro de `amenity=fuel`, e a busca passa a ser por distância.
- **"cidade de" dispensável** no começo ("cidade de goiás").
- **Município na busca** (regra de quem consome): a palavra que é o nome inteiro de um município puxa os registros
  dele, para "rua 90 goiania" não trazer primeiro a de Aparecida de Goiânia.

## D9 e D10: etapas B e C

Ficam para depois da etapa A.

- **B, endereço com número:** o OpenStreetMap tem 1,6 milhão de endereços com número no país, contra 111 milhões no
  CNEFE do IBGE (Censo 2022). Goiás, por face de quadra (primeiro e último número, o resto calculado), dá 13 MB com
  6 m de erro na mediana; 65% dos endereços de Goiás são de quadra e lote, que precisam entrar junto. A licença: uso e
  redistribuição permitidos com o crédito "IBGE, CNEFE, Censo Demográfico 2022", pela Política de Dados Abertos do
  IBGE.
- **C, postos da ANP:** o OpenStreetMap tem perto de 43% dos 2.071 postos de Goiás registrados na ANP. O cadastro da
  ANP não tem coordenada; a posição sai do endereço, pelo CNEFE.

**Como ficou** (as duas etapas estão em todas as UFs desde a geração 2026-11-10-c17dff60):

- **B:** não por face de quadra nem por quadra e lote. O pacote guarda, para cada rua do mapa com endereços do CNEFE,
  a **escada de números**: por lado (par, ímpar), um degrau (número e ponto do endereço) a cada 20 números e o último, e
  um pedaço novo onde dois números seguidos ficam a mais de 300 m; o resto se interpola entre os degraus. Tabela
  `house_number` ([FORMATO.md](FORMATO.md)); medição e escolhas em [ENDERECOS.md](ENDERECOS.md); código em
  `gerador/sabia/cnefe.py`. **Quadra e lote não entraram**: o endereço "SN" com quadra e lote (quase dois terços dos de
  Goiás) não tem número na escada, e a busca trata "quadra" e "lote" só como palavras que levam número no nome.
- **B, a rua de cada endereço (2026-12-25):** até a geração 2026-12-08-ce43353d, os endereços de mesmo nome faziam uma
  escada só, e cada pedaço ia para a rua do mapa de mesmo nome com o ponto central mais perto, a até 2 km: metade dos
  pedaços ficava sem rua, e o ponto central não diz por onde a rua passa. Agora cada endereço vai para a rua do mesmo
  nome e tipo que passa ao lado (60 m), sem ela para a do mesmo nome e tipo a até 300 m (150 m se o nome é número ou
  letra) e sem ela para a parecida ao lado (o que cai numa pista de uma via é da via); e a escada se quebra onde a
  cidade tem, no mesmo nome, um número entre os dois. Procurando endereços que estão na escada, acha mais números e erra
  menos nos nove estados medidos (com 10% dos endereços fora da montagem, o erro sobe até 1 ponto em cinco deles); o
  formato não muda. Juntar os pedaços vizinhos sem essa quebra dava mais números e errava mais, e ficou de fora
  ([ENDERECOS.md](ENDERECOS.md)).
- **C:** a API de revendedores da ANP já traz o ponto de cada posto (98% deles; Goiás: 2.019 de 2.069),
  enquanto o endereço pelo CNEFE achava lugar para só 26%. O posto entra no ponto que a ANP dá (o declarado à
  fiscalização ou pelo próprio posto); o que só a ANP tem fica marcado com `anp` na tabela `item_source`, porque essa
  posição não foi conferida no mapa. Código em `gerador/sabia/anp.py`.

## D11: ciclo

Uma geração a cada 29 dias, com o extrato do Brasil mais recente; dois disparos agendados por dia (um disparo pulado
pelo GitHub não avisa ninguém), geração extra por data marcada e as 3 gerações mais recentes no ar. O extrato é o do
Brasil inteiro publicado pelo openstreetmap.fr, o mesmo usado por tiles de rota feitos do OpenStreetMap: com o mesmo
extrato, uma rota nunca aponta para uma rua que a busca não conhece.

**Fonte fora do ar (2026-12-24).** De 2026-11-04 a 2026-11-10, 12 gerações caíram por fontes que passaram a não
responder ao Actions, e as que ainda respondem podem fazer o mesmo. As pequenas (localidades do IBGE, GeoNames, Wikidata,
ANP) ganharam a **última cópia boa**: sem a fonte, a geração usa a da última geração publicada, com aviso no log, nas
notas da release e numa issue, por até 90 dias desde o download (três gerações); depois, falha de verdade. As grandes
(OpenStreetMap, CNEFE, Overture, CNES) ficam de fora: sem elas a geração falha, e a issue "Geração falhando" avisa.
Os arquivos (~18 MB) ficam numa release fixa, `fontes-ultima`, e não no git, que cresceria ~220 MB por ano; no
repositório vai só o índice, com o sha256 e a data. Não pede permissão nem segredo a mais: o workflow já escreve
releases. Código em `gerador/sabia/last_good.py`.

**Quem vigia o agendamento (2026-12-24).** O aviso de publicação parada rodava dentro do próprio `gerar`: se ele fosse
desligado (o GitHub faz isso depois de 60 dias sem atividade no repositório), tivesse um erro no arquivo ou não
disparasse, o aviso calava junto. Um segundo workflow, o `vigia`, confere uma vez por dia o que está no repositório (a
idade da geração publicada, das cópias versionadas e das fontes) e cuida dessas issues; no `gerar` ficou só o aviso que
depende do resultado dele. Código em `gerador/sabia/alert.py` e `gerador/scripts/watch.py`.

**Números que a geração escreve (2027-01-02).** O resumo do começo do README e as tabelas de cobertura e de tamanhos eram
escritos à mão e continuaram com os números de 2026-12-08 depois da geração de 2027-01-02, que trouxe 952 mil CEPs e
levou as ruas com número de 65% para 77%. Agora saem do `catalogo.json`, no commit que o publica, como a tabela de downloads. Um
documento sem as marcas vira aviso e não segura a publicação: nessa hora a release já está no ar. O que foi medido à mão
continua à mão, com a data. Código em `gerador/sabia/publishing.py` (`BLOCKS`).

**Geração que passa do tempo (2026-12-26).** O job que passa do `timeout-minutes` termina como `cancelled`, e não como
`failure`, e o aviso o tratava como cancelado à mão: ficava calado. Numa execução agendada, `cancelled` do `interval` ou
do `generate` passou a contar como falha, também quando alguém cancela uma agendada de propósito. Disparo à mão não avisa.

## D13: coordenadas (2026-11-11)

As coordenadas são WGS84 e vêm sempre com a latitude primeiro: `lat, lng` no banco (inteiros, graus × 100.000) e
`[lat_min, lon_min, lat_max, lon_max]` no `bbox` do `catalogo.json`. É o contrário do GeoJSON e do PMTiles, mas é a
ordem dos catálogos dos outros geradores do mesmo molde, e o app consumidor já a lê: migrar mexeria em todos sem
ganho. A ordem fica e passa a estar escrita em [FORMATO.md](FORMATO.md#coordenadas) e no
[CONSUMO.md](CONSUMO.md); o formato do catálogo não muda.

## D14: reprodutibilidade (2026-11-11)

Só a geração corrente precisa ser reproduzível: as entradas de cada geração (o extrato "latest" do OpenStreetMap e as
fontes baixadas na hora, sem versão fixa) não são arquivadas, e isso está declarado no README. Arquivar as entradas de
cada `build_id` fica para quando houver necessidade de conferir uma geração antiga. Obrigatório desde já: as
dependências do Python travadas, transitivas incluídas, com hash (`gerador/requirements.in` → `requirements.txt`,
instaladas com `--require-hashes`) e as actions fixadas pelo SHA do commit; os testes de
`gerador/tests/test_workflows.py` conferem as duas regras. Registrar o sha256 das entradas no `catalogo.json` mudaria
o formato do catálogo e ficou para depois.

## D15: o CEP (2026-12-24)

O CEP entra como busca própria, com tabelas próprias ([CEP.md](CEP.md)). O que foi escolhido, e por quê:

- **Tabela à parte, e não o CEP no índice de texto.** Um CEP não é um nome: precisa do ponto, do raio e do tipo dele.
  Nem um registro em `item`: 950 mil a mais, que um leitor de antes mostraria nas buscas por nome. A tabela nova, ele
  ignora, e `format_version` continua 1.
- **Uma linha por CEP, com um raio.** Os três tipos (rua, bairro, cidade) existem para não fingir ponto exato onde não
  há. Na dúvida entre dois lugares, o raio cobre os dois.
- **CNEFE e OpenStreetMap.** O CNEFE cobre o país, mas é de 2022; o mapa tem 2% a mais, os novos, e corrige a cidade que
  os Correios recodificaram. A lista dos Correios (DNE) é paga e não pode ser redistribuída.
- **O CEP que falta responde pelos vizinhos,** dizendo que é aproximado: 9 em cada 10 ficam a até ~1,3 km.
- **O bairro é o da fonte,** não o do polígono: é o que os Correios escrevem.
- **O CNEFE continua lido uma vez só,** na passada dos números das casas, com os CEPs em arquivos temporários: a memória
  não sobe.

## D16: as escolas do INEP (2026-12-25)

O Catálogo de Escolas do INEP (Censo Escolar 2025) tem 180.540 escolas ativas, 145.734 delas com ponto. Metade já
estava no pacote, quase sempre com outro nome. A regra: **repetir uma escola é pior que não ter uma**, e por isso só
entra a que o nome ou o código dela provam que é outra (`gerador/sabia/schools.py`). Medido nos 27 estados, contra os
pacotes de 2026-12-08:

| Escolas ativas com ponto | Quantas |
|---|---|
| Entram | 57.028 |
| Já estavam no pacote (5.097 delas ganham o nome oficial no índice da busca) | 70.700 |
| Dão o nome a um registro que só dizia "Escola Municipal", "Creche" | 277 |
| Fora: a até 100 m de uma escola do mapa com outro nome | 9.619 |
| Fora: com o nome de uma que já está no município, longe dela | 3.547 |
| Fora: ponto errado (em outro município, a mais de 5 km do endereço ou junto com o de outras duas) | 2.975 |
| Fora: com uma palavra do nome em comum com uma escola a até 500 m | 652 |
| Fora: sem nome próprio ("CRECHE MUNICIPAL") | 271 |
| Fora: repetidas no próprio cadastro | 235 |
| Fora: turma em prédio de outra escola | 231 |
| Fora: em presídio ou unidade de internação | 199 |

- **Por que 100 m.** Contando as vizinhas que nenhum nome nem código explica (GO, DF, AC, SP e PR), entre 100 e 150 m há
  971, o que o acaso daria (~980, com os pontos deslocados); a até 100 m há 4.895, contra ~1.700 do acaso. Ou seja: até
  100 m, duas em cada três são a mesma escola com outro nome; depois disso, são outras. Fica de fora, sabendo, uma
  escola de verdade para cada duas repetidas que não entram.
- **O ponto do cadastro é bom.** Nas 17.274 escolas de mesmo nome nos dois (SP, GO, PR, MG e BA), ele fica a 25 m do
  ponto do mapa na mediana e a até 102 m em 90%; em 3%, a mais de 2 km. Onde os dois discordam por mais de 500 m, o do
  INEP é o certo em 7 a 8 de cada 10, mas são poucos: o ponto do mapa não muda.
- **As 34.801 ativas sem ponto no cadastro ficam de fora.** Pelo endereço, só 2.967 são achadas no número da casa, e 5%
  dessas a mais de 2 km; as outras só têm o CEP, a rua ou a localidade.
- **De onde vem.** O site do INEP entrega o Catálogo num painel, sem arquivo. O pacote geobr, do Ipea, publica no GitHub
  um parquet com os pontos, que o Actions alcança. O INEP não declara licença; os dados do Poder Executivo federal são
  de livre utilização ([Decreto 8.777/2016](https://www2.camara.leg.br/legin/fed/decret/2016/decreto-8777-11-maio-2016-783082-normaatualizada-pe.html),
  art. 4º). O arquivo é anual: o endereço em `config.py` muda quando sair o do Censo Escolar seguinte.
- **Quanto custa.** Goiás passa de 2.138 a 4.191 escolas, com +0,20 MB compactado (+1,7%). No país, que tem 90.339
  hoje, ~5,4 MB (+1,4%), por proporção: a geração inteira com elas ainda não foi rodada.

## D17: os quilômetros das rodovias estaduais (2026-12-25)

"SP-330 km 50" só funcionava nas federais. São Paulo e Goiás entram com a mesma cara dos marcos do SNV (`poi`
`highway=milestone`), para quem lê os pacotes não precisar de nada novo. A regra: **um km errado manda a pessoa para o
lugar errado, e "não sei" é melhor**. Só entra o km que uma segunda fonte, além da malha do estado, confirma
(`gerador/sabia/state_roads.py`):

| Estado | Km cheios na malha | Entram | Ficam de fora | A segunda fonte |
|---|---|---|---|---|
| São Paulo | 17.046, em 193 rodovias | 16.792, em 189 | 254 | As placas do DER-SP e os marcos da Artesp |
| Goiás | 21.415, em 238 rodovias | 187, em 6 | 21.228 | Os endereços do CNEFE que dizem o km |

- **O acerto em São Paulo.** Contra 1.066 radares do DER-SP, que a conta não usa, o marco fica a 75 m na mediana, a até
  1 km em 97% e a mais de 3 km em 2,5%. Contra os 98 postos da ANP com o km no endereço, a até 1 km em 91%. Os marcos
  federais ficam a 286 m na mediana e a até 1 km em 71%.
- **Por que tão pouco em Goiás.** Dos 3.182 endereços do Censo que dizem o km de uma rodovia estadual e ficam nela, só
  30% concordam com a malha a até 3 km, e 64% discordam por mais de 5: conta-se da cidade mais perto, e "GO-222 km 2" é
  um lugar em Anápolis e outro em Inhumas. Sobram a GO-060 (km 31 a 55, 93 a 96 e 105 a 120), a GO-154 (167 a 196), a
  GO-164 (489 a 514 e 620 a 628), a GO-426 (0 a 30), a GO-530 (26 a 33) e a GO-568 (0 a 37). Neles, cada endereço tirado
  da conta é achado pelos outros a até 1 km em 71% dos casos, a até 3 km em 95% e a mais de 5 km em 4%; os 4 postos da
  ANP, a até 1 km.
- **A regra de Goiás onde se sabe a resposta.** Em São Paulo, sem olhar as placas, ela aprova 3.198 km: 92% ficam a até
  1 km do lugar das placas, e 100% a até 3 km. Sem a regra, 8% dos endereços do Censo ficam a mais de 5 km da placa do km
  que dizem.
- **Os outros estados.** Pela mesma regra passariam 920 km no RS, 870 em MG, 339 no PR, 52 em MS e 37 no ES. O RS fica
  de fora pela licença: a malha do DAER é de
  [uso não comercial](https://iede.rs.gov.br/portal/sharing/rest/content/items/f7ce7d2771e54eec9bcb12dd913d0b2d?f=json),
  e os pacotes são ODbL. A dos outros quatro ainda não foi conferida. Os acidentes do RENAEST não servem de segunda
  fonte: no PR eles não têm ponto; no ES, no RS e em Goiás, nunca o km e o ponto juntos; em MS e em MG, só 35% e 58%
  ficam a até 1 km do km que dizem.
- **De onde vem.** A [malha](https://dadosabertos.sp.gov.br/dataset/sistema-rodoviario-estadual) e as
  [placas](https://dadosabertos.sp.gov.br/dataset/sinalizacao-vertical) do DER-SP são CC BY 4.0, e os marcos da
  [Artesp](https://dadosabertos.artesp.sp.gov.br/dataset/programacao-de-obras), Creative Commons Atribuição. A malha da
  GOINFRA não declara licença; os dados do Executivo de Goiás são de livre utilização
  ([Decreto 10.176/2022](https://legisla.casacivil.go.gov.br/api/v2/pesquisa/legislacoes/106381/pdf), art. 5º). O DER-SP
  responde mal de fora do Brasil, e a conta lê 27 MB de placas: a geração usa uma cópia dos marcos prontos (0,2 MB),
  refeita com `scripts/update_copies.py --state-roads`.
- **O km que não está no pacote não vira outro.** As palavras casam soltas e a última pela metade: nos 254 km de São
  Paulo sem marco, 33 buscas traziam um marco que não era o pedido, sem dizer nada ("SP-323 km 2", o km 323 da SP-225;
  "SP-251 km 6", o km 60 dela). Numa busca de km, a busca de referência agora só deixa o marco da rodovia e do km
  pedidos ([`CONSUMO.md`](CONSUMO.md), passo 8), e quem a porta tem de fazer o mesmo: sem o marco, não acha nada. Com a
  regra, 253 das 254 não acham nada; a outra ("SP-250 km 250") traz um posto policial que tem "SP-330/5 - km 250" no
  nome, à vista. Em 1.500 km que existem, o pedido segue em primeiro nos 1.500, e os outros marcos, que apareciam na
  lista em 173 deles, saem: "sp 330 km 5" não sugere mais o km 50 antes de o 0 ser digitado.
- **"Quilômetro" por extenso.** `word_form` ganhou `km` e `quilometro` como a mesma palavra: "br 060 quilômetro 120"
  acha o que "br 060 km 120" acha, sem mudar quem lê os pacotes.
- **Quanto custa.** São Paulo, +3,0 MB compactado (+3,3%), medido pondo os marcos no banco de 2026-12-08; Goiás, +1 kB.

## D18: a cidade digitada vem antes do número (2026-12-25)

- **O que acontecia.** "rua central 102 anapolis" trazia a Rua Central de Goiânia, porque ela tem o 102 e a de Anápolis
  não tem números. E em "avenida itapemirim 30 itapemirim" o nome da cidade, repetido, deixava de contar para a rua.
- **A regra.** Na ordem, o município citado passa à frente da rua com o número na escada; e, com o nome da cidade
  repetido, só a última vez diz a cidade ([`CONSUMO.md`](CONSUMO.md), passo 9). Quem não digita a cidade não vê
  diferença: a rua com o número continua primeiro.
- **Medido** em endereços do Censo de ES e GO. Nos 500 comuns de cada estado, nada mudou (certos na cidade: 395 e 366).
  Nos 125 em que a rua tem o nome da cidade, a cidade certa foi de 69 a 83 no ES e de 29 a 35 em GO; a até 100 m do
  número, de 40 a 51 e de 14 a 27.
- **Para quem porta.** Muda a ordem dos critérios (`elsewhere` antes de `house`): o conjunto de conformidade das
  gerações até 2026-12-08-ce43353d ainda tem a ordem antiga. Nas 967 buscas dele, feitas
  em GO e no DF, nenhuma resposta muda.

## D19: o endereço por quadra e lote (2026-12-25)

- **O que acontecia.** No DF, 97% das portas do Censo não têm número de casa: o endereço é "SQS 111 Bloco D" ou "QR 425
  Conjunto 1, Lote 14", e o OpenStreetMap só tem uma parte. Em Goiás, metade é "Rua 14, Quadra 5, Lote 3", e a busca
  com a quadra e o lote não achava nada, porque pede todas as palavras.
- **No pacote (só DF).** `blocks.py` junta 22 mil quadras, conjuntos e blocos do CNEFE, com os lotes na escada de números;
  o que o mapa já tem só ganha os lotes. O banco vai de 11,1 para 18,3 MB. O pacote antigo e o app antigo seguem lendo.
  Quando o que o mapa tem é um bairro ou um ponto com o nome da quadra ("CSB 9" é um restaurante), a quadra com lotes
  entra ao lado: sem isso, no ensaio de 2026-12-28, 27 quadras ficavam sem os 960 lotes delas.
- **Na busca.** (1) Sem resultado, o endereço com lote, quadra ou apartamento é procurado de novo sem eles, o lote antes
  como número da casa (`search.looser`). (2) O número que é do nome não é o da casa: "sqn 305 bloco c" trazia o bloco C
  das outras quadras, e "qng 42", a QNG 8 no lote 42.
- **Medido**, em endereços sorteados do Censo. DF, 200 com a posição por perto: o primeiro resultado a até 150 m foi de 48
  para 150, e a até 50 m, de 18 para 123; com o nome da localidade no lugar da posição, a até 150 m, de 13 para 113. GO,
  100 com quadra e lote e a cidade: sem nenhum resultado, de 100 para 17; o primeiro a até 1 km, de 0 para 55 (é a
  rua: a quadra dentro dela não está no pacote). Nos 300 com número de GO e nos 300 de SE, os acertos não mudaram.
- **Para quem porta.** As duas regras da busca são novas, no [`CONSUMO.md`](CONSUMO.md), passos 7 e 9.
- **O que falta.** O ponto da quadra e do lote em Goiás e em Palmas: 1,6 milhão de lotes só em GO, que pedem uma tabela
  própria.

## D20: a trava das buscas aguenta o mapa mudar (2026-12-28)

- **O que acontecia.** Bastava uma das 413 buscas de conferência não trazer o nome esperado para nenhum estado ser
  publicado. No ensaio de Goiás com o mapa de 2026-12-27, a "Avenida Brasil" de Anápolis tinha virado "Avenida Brasil
  Sul", no mesmo lugar: nada quebrado, e a geração de janeiro parava ali.
- **A regra.** Até 2% das buscas da geração (8 das 413), e até 2 num estado (4% nos que têm mais de 50), a que falha vira
  aviso no log, no `relatorio.json` e nas notas da release. Passando disso, todas travam: uma fonte que sumiu ou uma
  regra errada derruba várias de uma vez. A de município, de CEP e de km de rodovia trava sempre, porque esses vêm de
  cadastro e não mudam sozinhos. Com menos de 50 buscas (um estado pequeno sozinho), nenhuma falha passa.
- **O que ela pede de volta.** Os avisos se acumulam de uma geração para outra. Corrigir o caso em
  [`buscas.json`](../gerador/buscas.json) leva um minuto; sem isso, um dia o limite estoura e a geração para, dizendo
  quais são.

## D21: o bairro do Censo (2026-12-28)

- **O que acontecia.** O OpenStreetMap só tem a área de parte dos bairros. Fora delas valia o ponto de bairro mais
  perto, a até 3 km, e a "Rua EF-5", do Residencial Eli Forte, saía no Jardim Presidente. Quem digitava o endereço como
  ele se escreve, com o bairro, não achava nada: a busca pede todas as palavras.
- **Quanto errava.** Contra a localidade do CNEFE, em 12.817 ruas de Goiás fora das áreas de bairro, o ponto mais perto
  é o bairro certo em 63% até 250 m, 47% até 500, 24% até 1 km, 7% até 1,5 km e em nenhuma a mais de 2 km. A área do
  mapa acerta de 71% a 83%; a de distrito (nível 9), 3%. Um nome escrito de outro jeito conta como erro.
- **A regra.** Todo endereço do CNEFE diz o bairro. Os que têm a coordenada própria votam em quadrados de ~110 m, e o
  bairro de uma rua ou de um ponto de interesse é, nesta ordem: a área do mapa; o mais votado em volta; o ponto do mapa
  a até 500 m; o distrito. O bairro do Censo usa o nome do mapa, se há um igual por perto; os outros entram em
  `district` só com o ponto, como já entravam os que o mapa tem sem área.
- **Os dois nomes.** Onde a área do mapa e o Censo discordam, o registro mostra o do mapa e se acha também pelo do
  Censo, que é o que os Correios escrevem ([`CEP.md`](CEP.md)).
- **Medido** em Goiás. Em 600 endereços sorteados do Censo, escritos "rua, número - bairro, cidade", o primeiro
  resultado a até 1 km foi de 24% para 54%, e os sem resultado, de 76% para 45%; sem a cidade, de 23% para 50%. Sem o
  bairro nada mudou: 66%, o teto de hoje. 80 mil dos 145 mil registros ganharam o bairro assim, 4 mil bairros são só do
  Censo, e o pacote foi de 13,1 para 13,8 MB, sem mais tempo nem memória.
- **A ordem.** Com mais bairros no índice, "rua 10 setor oeste", sem a cidade, passou a trazer antes a "Rua 10 Oeste,
  Setor Sul", de Goianésia: só contavam as palavras do nome. As do bairro citado contam agora do mesmo jeito. "Rua e
  bairro", em 1.500 ruas de GO, DF, AL, PB e RN, traz a certa em primeiro em 96,8% (eram 95,2%), e dos dois primeiros de
  "farmácia e bairro", 96% são farmácias dele (eram 57%: vinha antes o próprio bairro).
- **O que falta.** A avenida que passa por vários bairros se acha só pelo do meio dela: 3 dos 600 endereços que antes se
  achavam deixaram de se achar.
- **Para quem lê os pacotes.** Nada muda no formato: há mais linhas em `district`, e mais palavras em `item_text.area`.
  A ordem nova é um porte pequeno ([`CONSUMO.md`](CONSUMO.md), passo 9).

## D22: o número dentro do nome (2026-12-28)

- **O que acontecia.** O índice tinha as duas formas só do número de uma palavra ("Rua Quatorze" e "Rua 14"). Quem
  digitava "rua 25 de março", em São Paulo, não achava a Rua Vinte e Cinco de Março; "rua 1º de maio" não achava nada
  onde o mapa escreve "Rua Primeiro de Maio"; e "praça joão 23" trazia o número 23 de outra Praça João. Nas 1,6 milhão
  de ruas da geração 2026-12-08-ce43353d, 6 mil com número composto, 8 mil com ordinal e 5 mil com romano não se
  achavam pelo algarismo.
- **A regra** (`sabia/numerals.py`). O nome vai para o índice com o algarismo junto quando traz um número de mais de uma
  palavra, um romano de II a XXXIX, o dia primeiro do mês ou o ordinal ou a letra que fecha o nome de um rei ou de um
  papa ("Dom Pedro Segundo", "Pio X"). A letra sozinha é o nome da rua ("Rua V"), e o bem-te-vi não é o sexto. "1ª" e
  "primeira", e o romano digitado ("xv" por "15"), são linhas novas de `word_form`.
- **A ordem.** Escrito de um jeito ou de outro, o nome vale o mesmo; e o número que é do nome não é o da casa.
- **O CNEFE** mistura as formas: em três estados, 107 ruas "PRIMEIRO DE", 64 "1 DE" e 53 "UM DE" algum mês. A mesma
  função passou a casar a rua dele com a do mapa: a 1ª, a 5ª e as outras avenidas de Goiânia ganharam os números.
- **Medido** nas ruas com esses nomes, digitadas em algarismo (250 de cada estado; em Goiás, com a cidade e sem posição):

  | | Entre as 10 primeiras | Em primeiro | Nada |
  |---|---:|---:|---:|
  | Antes | 54% | 26% | 25% |
  | Pacote novo, com a busca de antes | 95% | 52% | 0% |
  | Pacote e busca novos | 99% | 61% | 0% |

  Sem a cidade, com a posição: 17%, 23% e 100% entre as 10 primeiras. No Acre, em Alagoas e na Paraíba, de 66% a 77%
  para 100%. Com números de casa, 50 ruas a mais e 4 a menos em Goiás; 68 e 4 em Alagoas.
- **O que falta.** "rua vinte e cinco de março", digitada por extenso, não acha a "Rua 25 de Março": com o algarismo
  escrito por extenso no índice, "rua cinco" traria a Rua 25.
- **Para quem lê os pacotes.** O formato não muda, e quem ainda busca como antes já acha essas ruas; para a ordem, o
  porte repete `database.index_text`, `search.name_score`, `search.name_cover` e o critério do número que é do nome
  ([`CONSUMO.md`](CONSUMO.md)).

## D23: o estado no fim da busca (2026-12-28)

- **O que acontecia.** O endereço brasileiro termina com o estado ("Avenida Brasil, 100 - Jundiaí, Anápolis - GO"), e é
  assim que ele chega num site ou numa mensagem. Todo registro de um pacote é do mesmo estado, e por isso nenhum o diz;
  a busca, que pede todas as palavras, não achava nada, ou achava outra coisa: "campina grande pb" trazia uma faculdade
  com a sigla no nome, e "petropolis rio de janeiro", uma rua.
- **A regra.** O estado do pacote, no fim do texto e depois do nome de um lugar, não é palavra a procurar. Se pode ser
  parte de um nome ("hotel paraíba"), a busca inteira vem antes. São Paulo, Rio de Janeiro e Goiás são também cidades, e
  nelas ficam o "pacaembu são paulo" e a "rua barão de mesquita rio de janeiro". Os casos estão no
  [`CONSUMO.md`](CONSUMO.md), passo 1.
- **Medido** em sete estados (PB, DF, GO, MA, PE, RJ e SP), em 60 municípios, 40 vilas e 60 ruas com número de cada um: o
  primeiro resultado certo.

  | | Cidade | Vila | Rua e cidade |
  |---|---:|---:|---:|
  | Sem o estado | 100% | 95% a 100% | 95% a 100% |
  | Com a sigla, antes | 0% a 22% | 0% a 25% | 0% a 37% |
  | Com a sigla, agora | 100% | 95% a 100% | 95% a 100% |
  | Com o nome do estado, antes | 0% a 20% | 0% a 38% | 0% a 28% |
  | Com o nome do estado, agora | 98% a 100% | 95% a 100% | 95% a 100% |

- **O que falta.** O estado escrito no meio ("goiânia go centro") continua sendo uma palavra.

## D24: a rua perto do bairro citado (2026-12-28)

- **O que acontecia.** O bairro de uma rua no pacote é um só, o do meio dela. "Avenida T-63 - Setor Bueno, Goiânia" não
  achava nada: a avenida atravessa o Setor Bueno e tem o meio no Jardim América. O mesmo com a rua da divisa, que quem
  escreve o endereço põe no bairro vizinho.
- **A regra.** Só quando nada tem todas as palavras, e as do fim, antes da cidade, são o nome inteiro de um bairro: a
  rua, sem ele, a até 1 km do ponto dele, medido até o traçado; sem o número da casa, ela vem no trecho mais perto do
  bairro, e não no meio ([`CONSUMO.md`](CONSUMO.md), passo 7).
- **Medido** em 600 endereços sorteados do Censo em Goiás, escritos "rua, número - bairro, cidade". O alcance de 1 km
  acha o mesmo que os maiores e erra menos:

  | Alcance | A até 1 km do endereço | A mais de 1 km | Nada |
  |---|---:|---:|---:|
  | Sem a regra | 53,5% | 1,5% | 45,0% |
  | 750 m | 64,5% | 1,7% | 33,8% |
  | **1.000 m** | 66,3% | 1,7% | 32,0% |
  | 1.500 m | 66,5% | 2,5% | 31,0% |
  | 2.000 m | 66,6% | 2,7% | 30,7% |

- **O que faltava.** A avenida comprida citada com um bairro a mais de 1 km dela não se achava com ele: D28.

## D25: a rua com nome de letra (2026-12-28)

- **O que acontecia.** O número depois de uma letra solta é do nome ("Avenida T-63"), e por isso "Rua B, 100" não achava
  nada. Os loteamentos têm muitas ruas assim: são 25 dos 600 endereços sorteados de Goiás, 10 dos 400 de Pernambuco e 7
  dos 400 do Maranhão.
- **A regra.** Se nada se acha, o número é o da casa, e só vale a rua com o nome acabado na letra: a "Rua B-5" é outra
  ([`CONSUMO.md`](CONSUMO.md), passo 7).
- **Medido** nos 25 de Goiás, com a cidade: a até 150 m do endereço, de 0 para 11; sem nada, de 20 para 4. Dos que
  erram, 3 estão na rua de mesmo nome em outro bairro, que só o bairro digitado separa.
- **As duas regras juntas** (D24 e D25), em endereços sorteados do Censo escritos com a rua, o número, o bairro e a
  cidade (antes → com elas):

  | | A até 1 km | A mais de 1 km | Nada |
  |---|---:|---:|---:|
  | Goiás (600) | 53,5% → 69,2% | 1,5% → 1,8% | 45,0% → 29,0% |
  | Maranhão (400) | 59,7% → 70,0% | 2,2% → 2,5% | 38,0% → 27,5% |
  | Pernambuco (400) | 61,0% → 67,0% | 0,8% → 1,5% | 38,2% → 31,5% |
  | Paraíba (400) | 57,3% → 62,0% | 0,0% → 0,0% | 42,8% → 38,0% |

- **Junto com ela.** Sem a quadra, "quadra 138, 17, planaltina" virava a Rua 17: um número sozinho não diz mais uma rua.
- **Para quem porta (D23 a D25).** O formato dos pacotes não muda, e as três regras valem também nos pacotes de antes.
  São passos novos da busca, com `before_state`, `letter_number` e `closest` nas funções puras do conjunto de
  [conformidade](CONFORMIDADE.md).

## D26: o ponto da quadra em Goiás (2027-01-02)

- **O que acontecia.** D19 deixou por fazer o ponto da quadra em Goiás: a busca com quadra e lote mostrava o meio da
  rua. São quase metade dos endereços do estado.
- **No pacote (só GO).** Tabela nova `street_block`: o ponto de cada quadra em cada rua, pela mediana do CNEFE. Nenhuma
  tabela, coluna ou sentido de antes muda, e um leitor antigo não a lê. O download de Goiás cresce 10% (13,8 → 15,2 MB).
- **Na busca.** Só com "quadra" ou "qd" no texto: as ruas que têm a quadra vêm na frente, no ponto dela. O número de
  casa tem preferência, mesmo o que saiu do "lote N" (D19): trocar isso foi medido e não ganhou nada.
- **Se a conta falhar** na geração, o pacote sai sem a tabela, com um aviso, e a publicação segue.
- **Medido** em [ENDERECOS.md](ENDERECOS.md#a-quadra-em-goiás-2027-01-02).
- **Para quem porta.** [`CONSUMO.md`](CONSUMO.md), passo 7, e `block_in` no conjunto de [conformidade](CONFORMIDADE.md).

## D27: o endereço escrito como nos cadastros (2027-01-02)

- **O que acontecia.** "Rua X, s/n" não achava nada, em nenhum estado: dobrado, o "s/n" vira duas letras soltas, que a
  busca exige como palavras. O mesmo com "qd12", "q. 12, l. 5" e a letra depois do número ("quadra 12-A").
- **A regra** (`search.address_forms`, [`CONSUMO.md`](CONSUMO.md), passo 7). Só quando o texto inteiro não acha nada,
  como o lote e a quadra de D19: o que já respondia pela primeira tentativa não muda. Depois de "rua", "via" e afins,
  a letra é o nome ("rua q 10"). Saem também o andar, "fundos", "térreo" e a letra depois do número da casa ("50-A").
- **Duas leituras.** A quadra e o lote dados por uma letra só ("q 12", "l 5") vêm depois das formas que não deixam
  dúvida, e o "l" só vale logo depois da quadra. Lido sempre como lote, "L2 Sul, Quadra 605", em Brasília, virava o lote
  2 do Lago Sul, e "Caminho L2" e "Rua 1, Q. 12" pioravam: 228 de 3.312 buscas em ruas com esses nomes. Assim, 4 de 1.842
  (todas numa rua que se chama "ERS-S/N"), contra 447 que melhoram.
- **Palavras do endereço não são erro de digitação.** "Apto" não está em nome nenhum, e a correção fazia dele "alto" ou
  "auto": "apto 101" deixava a busca sem nada em 183 de 307 endereços; agora, em 19.
- **Medido** em [`QUALIDADE.md`](QUALIDADE.md#endereço-como-nos-cadastros).

## D28: o endereço inteiro (2027-01-02)

- **O que acontecia.** A busca exigia todas as palavras. O endereço de um cadastro, de um recibo ou de uma mensagem traz
  o complemento, e o bairro escrito nele muitas vezes não é o do mapa: bastava um dos dois para não achar nada. Em 1.296
  endereços sorteados de postos (ANP) e de unidades de saúde (CNES), nos 27 estados, 75% ficavam sem resposta.
- **A regra** (`search._address`, [`CONSUMO.md`](CONSUMO.md), passo 7). Só quando nada mais achou: a rua, com o número, na
  cidade do fim do texto, e, do que se corta, só o bairro conta, para a ordem. A rua tem de ser a pedida: todas as
  palavras do nome digitado estão no dela, a começar pela primeira, e cobrem dois terços. Depois, a mesma com outro tipo
  ou sem o título ("Avenida Doutor X", que o mapa chama de Rua X) e o povoado pelo nome.
- **Nunca na cidade errada.** Sem a cidade no texto, vale a de quem procura, mas não se ele termina com a sigla de outro
  estado ou com o nome de uma cidade do país. Sem essa trava, 251 de 320 endereços com a cidade de outro estado no fim
  iam parar numa rua da cidade de quem procurava; com ela, 3, e nos 3 o nome é também o de um bairro dali. O preço são 6
  de 263 respostas certas: um bairro que o pacote não tem, com o nome de uma cidade ("Bela Vista").
- **Medido** em [`QUALIDADE.md`](QUALIDADE.md#endereço-de-cadastro-inteiro): sem resposta, de 75% para 22%; a rua certa em
  primeiro, a até 1 km do ponto do cadastro, de 21% para 62%. Nada que já respondia mudou: nem as 413 buscas de
  conferência, nem as 2.373 com nomes sorteados.
- **O que falta é dado.** Dos 287 que continuam sem resposta, 267 (93%) são de uma rua que o pacote não tem, naquela
  cidade, com todas as palavras do nome digitado: o mapa não a tem, ou a tem com outro nome ou outra grafia. Um quinto é
  da zona rural. Procurar o bairro citado também entre os lugares do mapa, e não só nos de `district`, foi medido e não
  melhorou nada.
- **Junto com ela.** "Rua T53", "BR153", "W 3 Sul" e "Rua 09" passam a achar (`search.other_forms`).
- **Para quem porta.** O formato dos pacotes não muda. Passos novos da busca, com `address_forms` (agora com `short`),
  `other_forms`, `street_parts`, `street_cover` e `other_place` nas funções puras do conjunto de
  [conformidade](CONFORMIDADE.md), e o caso `endereco_inteiro`.

## D29: perto primeiro (2027-01-02)

- **O que acontecia.** "Rua Bahia, 153, Centro", sem a cidade, levava a outra cidade do estado, a 224 km, e não à Rua
  Bahia de onde a pessoa está. Dois motivos: a de lá tem o número na escada, que pesava mais que a distância; e tem um
  bairro "Centro" no mapa, e a daqui não tem bairro nenhum, então a busca inteira só casava com a de lá. Em 1.274
  endereços de cadastro sem a cidade, procurados a 3 km deles, o primeiro resultado ficava a mais de 30 km em 103.
- **A regra.** Com a posição e sem a cidade no texto ([`CONSUMO.md`](CONSUMO.md), passos 7 e 9):
  1. entre as ruas que casam, as de até 30 km (`NEAR_M`) vêm antes, com ou sem o número da casa;
  2. se nada do que se achou está perto e o texto é um endereço, a rua na cidade de quem procura (D28) vem na frente, e o
     resto continua na lista.
- **Quando o texto diz outra cidade, vale ela.** O nome dela no fim, ou um bairro que existe em até 3 municípios do
  estado (`DISTRICT_TOWNS`): "av getulio vargas 1151 menino deus" é Porto Alegre, de onde for, e "centro" não é cidade
  nenhuma. Sem isso, 25 dos 844 endereços com bairro procurados de longe passavam para a rua errada; com 3, são 5, e os
  de perto perdem 4 dos 81 que ganham. Com 1, 2, 5 ou 10 municípios a troca é igual ou pior.
- **O bairro com nome de cidade.** Um em cada quatro endereços tem um bairro com o nome de uma cidade do país ("São
  José", "Planalto", "Vitória"). A trava da D28 deixava 110 de 330 deles sem resposta; agora, 79. O nome do fim é o
  bairro se vem depois do tipo dele ("vila bom jardim"), se é um bairro do município ou, para uma cidade de outro estado,
  se é exatamente o nome de um bairro de qualquer município do pacote. As capitais e as cidades de mais de 500 mil
  habitantes (`BIG_CITIES`, Censo de 2022) ficam fora deste último caso: sem essa exceção, 33 de 320 endereços com uma
  cidade grande de outro estado no fim iam para uma rua daqui, contra 3.
- **Medido** em [`QUALIDADE.md`](QUALIDADE.md#endereço-sem-a-cidade): o primeiro resultado a até 1 km vai de 52% para 58%,
  e o que fica a mais de 30 km, de 103 para 43. Nas buscas com a cidade ou sem a posição nada muda: as 437 de
  conferência passam, e as 2.373 com nomes sorteados dão o mesmo.
- **Junto com ela.** Uma palavra colada que a correção parte em duas ("caixaeletronico") desalinhava as palavras do
  endereço que vêm depois dela.
- **Para quem porta.** O formato dos pacotes não muda. Um critério novo na ordem (o que está a mais de `near_m` vem
  depois), a busca na cidade de quem procura, três constantes (`near_m`, `district_towns`, `big_cities`), o nome do
  estado por extenso em `other_place` e o caso `perto_primeiro` no conjunto de [conformidade](CONFORMIDADE.md).

## Medições (2026-10-01 a 2026-10-05)

| Medição | Resultado |
|---|---|
| Tamanho | Brasil inteiro, com o índice de busca: 350 MB (121 MB em gzip); São Paulo 82 MB, Amapá 1 MB |
| Android 10 | O banco FTS4 abre no SQLite 3.22 e responde igual ao computador, em 0 a 5 ms |
| "Que rua é esta?" | O traçado simplificado a 10 m acerta 99% com 8 MB em Goiás |
| Relações do OpenStreetMap | Pouco em nomes (+1,7%); muito em bairros (750 em Goiás) |
| Juntar trechos de rua | "Se tocam ou as pontas a menos de 60 m" |
| 50 buscas em Goiás | O primeiro resultado é o certo em 37 de 50; os erros pedem as regras de D7 e D8 |
| Endereços do IBGE (CNEFE) | Goiás por face de quadra: 13 MB, erro mediano de 6 m |
| Postos da ANP | O OpenStreetMap tem ~43% dos postos de Goiás |
