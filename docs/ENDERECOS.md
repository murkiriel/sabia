# Endereço com número: o CNEFE do IBGE (medição em Goiás, 2026-10-09)

O pacote de então achava a rua, não o número ("Rua 9, 1200"). O número entrou como descrito em "O que entrou" e
está em todas as UFs desde a geração 2026-11-10-c17dff60 (tabela `house_number`, [FORMATO.md](FORMATO.md)). Para o
número, a fonte é o **CNEFE do Censo 2022** do IBGE (Cadastro Nacional de Endereços para Fins Estatísticos), baixado
direto do IBGE, com o crédito; não a Overture Addresses, que no Brasil é o mesmo CNEFE marcado como proprietário.

## A fonte

`ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/Censo_Demografico_2022/Arquivos_CNEFE/CSV/UF/`:
um zip por UF (GO 121 MB, DF 20 MB, SP 1,08 GB), um CSV (`;`, UTF-8) com o município, o logradouro (tipo, título e
nome), o número, a localidade, o CEP e `LATITUDE`/`LONGITUDE` com `NV_GEO_COORD` (1 e 2: a coordenada do próprio
endereço; 3 a 6: estimada pela face de quadra, localidade ou setor). É o retrato do Censo: não muda, baixa-se uma vez.

## Números de Goiás

| | |
|---|---|
| Endereços | 3.960.937 |
| Com coordenada do próprio endereço (nível 1 ou 2) | 3.948.856 (99,7%) |
| Com número (maior que zero) | 1.389.920 (35%) |
| Com número e coordenada própria | 1.385.136 |
| Ruas (município + nome) com número | 63.885 |
| Ruas que casam pelo nome com as do pacote | 24.913 (39%), com 68% dos endereços numerados |

Em Goiás quase dois terços dos endereços não têm número, e 42% são "SN" com quadra e lote (Goiânia, Aparecida e boa
parte das cidades): o número só resolve um terço. Para o resto há o ponto da quadra ([abaixo](#a-quadra-em-goiás-2027-01-02)).

## A escada de números

Guardar todo endereço seria grande e sem ganho: entre dois números da mesma rua, a posição se interpola. Por rua e lado
(par, ímpar), um **degrau** a cada N números, mais o último; o resto se interpola entre os dois degraus em volta. A
mesma "Rua 1" existe em vários bairros do mesmo município, então a escada é quebrada quando dois números seguidos ficam
a mais de 300 m: sem a quebra, o p90 do erro era de 1,5 km.

| Degrau a cada | Degraus em GO | Tamanho bruto (10 bytes cada) | Erro dos interpolados: mediana | p90 | Até 50 m |
|---|---|---|---|---|---|
| 10 números | 597.957 | ~6,0 MB | 12 m | 92 m | 82% |
| **20 números** | **498.378** | **~5,0 MB** | **12 m** | **92 m** | **82%** |
| 40 números | 429.898 | ~4,3 MB | 13 m | 103 m | 79% |

Proposta: degrau a cada 20 números, quebra a 300 m. O pacote de GO tinha então 6,2 MB em zstd; os degraus, com números e
coordenadas em inteiros como o resto do pacote, devem somar uns 2 a 3 MB comprimidos.

## O que entrou (2026-10-09)

A escolha da rua descrita aqui (pelo nome, a mais perto pelo ponto central, a até 2 km) foi trocada em 2026-12-25 pela
regra de [A regra do gerador](#a-regra-do-gerador-2026-12-25).

- **Só ruas que o mapa já tem.** A primeira geração local de GO pôs também, como registro novo, a rua do CNEFE sem
  par no pacote (55 mil): o pacote foi de 8,3 MB para 18,3 MB e a busca "br-153 anapolis" passou a trazer a
  "Avenida Br 153" do CNEFE na frente da rodovia. Sem traçado, essas ruas ajudam pouco; ficaram de fora.
- **Uma linha por rua, degraus num blob** (`house_number(street INTEGER PRIMARY KEY, rungs BLOB)`, no molde do
  `street_line`): a chave é o rowid, sem índice à parte. `WITHOUT ROWID` daria o mesmo, mas a trava de esquema do
  gerador não aceita nada além do que o SQLite 3.22 lê sem surpresa.
- **Goiás, geração local:** 27.730 ruas com número, 291.404 degraus; 99.193 pedaços casados com ruas do mapa e
  121.324 sem rua de mesmo nome por perto. Pacote de 8,3 MB para 10,2 MB comprimido (+2,0 MB); as 49 buscas de
  referência passam e o banco abre igual no SQLite 3.22.

## Por que metade dos pedaços ficava sem rua (2026-12-25)

Medida da regra de antes. Os endereços de mesmo nome no município faziam uma escada só, e cada pedaço dela ia para a
rua do mapa de mesmo nome (dobrado, sem o tipo do logradouro) com o **ponto central** mais perto, a até 2 km. Dos 8,0
milhões de pedaços do país, 52% ficavam sem rua: 55% em Goiás (37% dos endereços com número) e 35% em São Paulo (20%).
Medido com as ruas e os endereços da geração 2026-12-08-ce43353d.

### A amostra

300 pedaços sem rua sorteados, 150 de cada estado, lidos um a um com as ruas do mapa em volta:

| Causa | GO | SP |
|---|---:|---:|
| Estrada ou povoado rural, sem rua no mapa | 83 | 23 |
| A rua tem outro nome no mapa | 9 | 32 |
| Grafia ou erro de digitação ("Luiz Bortoliero" e "Luís Bortoliero") | 5 | 33 |
| Rua urbana que o mapa não tem | 8 | 28 |
| Número por extenso ("Rua Dois" e "Rua 2") | 26 | 3 |
| Sem nome no CNEFE ("Rua Sem Denominação") | 3 | 14 |
| Nome incompleto ou abreviado ("Marechal Castelo Branco") | 8 | 7 |
| Preposição a mais ou a menos ("Avenida do Lago") | 2 | 4 |
| Dois nomes num só ("Rua 225 ou Antônio Teodoro") | 4 | 0 |
| O mesmo nome, com o ponto central a mais de 2 km | 0 | 4 |
| Zero à esquerda ou letra colada ("Rua 010A") | 2 | 0 |
| Título a mais ou a menos ("Rua Doutor ...") | 0 | 2 |
| Ordinal, ou outro tipo de logradouro | 0 | 0 |

A mesma divisão feita por programa em todos os pedaços sem rua, em % dos pedaços e, entre parênteses, dos endereços:

| Causa | GO | SP |
|---|---:|---:|
| Número por extenso | 11,5 (17,7) | 2,8 (3,1) |
| Grafia ou erro de digitação | 3,8 (7,9) | 18,1 (34,0) |
| Zero à esquerda ou letra colada | 2,8 (4,1) | 0,1 (0,1) |
| Nome incompleto ou abreviado | 2,5 (5,0) | 6,6 (7,8) |
| Dois nomes num só | 1,0 (1,6) | 0,0 (0,0) |
| Preposição | 0,8 (1,5) | 4,0 (7,1) |
| O mesmo nome, com o ponto central a mais de 2 km | 0,4 (0,8) | 2,2 (3,0) |
| Título | 0,3 (0,9) | 1,5 (3,0) |
| Ordinal e algarismo romano | 0,0 (0,2) | 0,1 (0,1) |
| **A rua está no mapa, com o nome escrito de outro jeito** | **23,3 (39,7)** | **35,3 (58,2)** |
| Rural, sem rua no mapa | 55,1 (29,0) | 15,7 (4,9) |
| A rua ao lado tem outro nome no mapa | 10,3 (19,0) | 22,8 (21,2) |
| Urbana, sem rua no mapa | 6,2 (7,1) | 12,2 (9,5) |
| Sem nome no CNEFE | 3,6 (4,2) | 8,1 (3,9) |
| Rural, ao lado de rua de outro nome | 1,5 (1,0) | 5,9 (2,3) |

Uma regra de nome alcança a primeira metade da tabela; o resto é do mapa (falta a rua, ou ela tem outro nome). A
amostra mostrou também um defeito no que já casa: 12,2% dos pedaços com rua em Goiás e 8,4% em São Paulo estão a mais
de 100 m do traçado dela, porque o ponto central não diz onde a rua passa.

## A regra do gerador (2026-12-25)

Cada endereço, sozinho, procura a rua do município nesta ordem (`sabia/cnefe.py`):

1. a que passa a até **60 m** dele com o **mesmo nome** e tipo (a mais perto);
2. sem ela, a do mesmo nome e tipo mais perto, a até **300 m**, ou 150 m se o nome é só número ou letra ("Rua 9");
3. sem ela, a que passa a até 60 m com o mesmo nome e outro tipo ("Avenida Brasil" e "Rua Brasil") e, sem essa, com
   **nome parecido**;
4. sem nenhuma, fica de fora.

O endereço que assim cai numa **pista** ("Rodovia Presidente Dutra (Pista Lateral)", "(Marginal)") vai para a via da
cidade com o nome que ele traz, sem a pista, que é o nome que se procura: sem isso, a busca "rodovia presidente dutra
144 rio de janeiro" deixava de achar o número. Nos 27 estados isso muda 18 ruas (12 em São Paulo, 4 no Rio, 2 no
Paraná). O ponto do número é o do endereço do CNEFE, numa ou noutra.

O **mesmo nome** (`sabia/street_names.py`) é comparado sem acento, com as abreviações expandidas ("km" é "quilômetro"),
o número por extenso ou em romano em algarismo ("XV de Novembro" é "Quinze de Novembro", e "1 de Maio", "Primeiro de
Maio"), a letra separada do número, sem zero à esquerda e sem preposição, e vale o nome alternativo da rua no mapa.
**Parecido** é uma letra de diferença por palavra (duas, nas de 7 ou mais), palavras a mais num dos dois, a inicial no
lugar da palavra, o espaço ou um dos nomes de "X ou Y"; os números têm de ser os mesmos, e travessa, viela e beco nunca
são a rua de mesmo nome.

A escada é **uma por rua**, seja qual for a grafia, e se quebra onde não se pode interpolar: onde dois números
seguidos ficam a mais de 300 m, e onde **outro endereço do mesmo nome e tipo na cidade**, de outra rua ou de nenhuma,
tem um número entre os dois. Sem essa quebra, o número dele sairia interpolado na rua errada.

O nome alternativo da rua quebra a escada como o principal, **salvo se é o nome de outra rua da cidade** (2026-12-28):
por ele se acha a outra primeiro, com o número dela. A Avenida Alexandre de Moura, em São Luís, tem no mapa o
alternativo "Avenida Guaxenduba", que é o de outra avenida, com um 262: a escada da primeira se quebrava entre o 260 e
o 264, e "avenida alexandre de moura 262 sao luis", que está nas travas, deixava de achar o número. Um nome de
loteamento que ficou como antigo ("Rua 3") fazia o mesmo com a rua inteira. Muda a escada de 684 das 31.005 ruas com
número do Maranhão, 575 das 36.187 de Goiás e 269 das 23.862 da Paraíba. Tirando cada número dessas ruas e
interpolando de novo, o que passa a ter resposta erra como o das outras ruas do estado: a mais de 100 m, 15,5% contra
15,1% no Maranhão, 9,4% contra 13,0% em Goiás e 10,6% contra 7,1% na Paraíba.

Duas regras foram descartadas na medição: juntar numa escada os pedaços vizinhos de mesmo nome sem a quebra (dá mais
números e erra mais: o errado vai de 10,8 para 14,1% em Goiás, de 9,1 para 14,5% no Espírito Santo e de 5,0 para 6,2%
em São Paulo) e uma escada só por rua sem o passo 2 antes do 3 (Goiás: 13,7%). Um número de casa na rua errada é pior
que nenhum.

### O que quem procura recebe

Endereços sorteados de todos os do CNEFE com número e coordenada própria; a busca de referência com "logradouro número
município" no banco publicado (geração 2026-12-08-ce43353d) e no mesmo banco com os números da regra nova. **Certo** é
o 1º resultado com o número a até 100 m do endereço sorteado, **errado** é com o número mais longe. **Ponto falso** é o
1º resultado com o número a mais de 100 m de **qualquer** endereço do CNEFE com aquele nome e número na cidade: o
"errado" também conta a outra "Rua 9, 30" que existe de verdade, o ponto falso só conta o número onde ele não existe.

**Endereços que a montagem viu** (sorteados de todos):

| UF | certo | errado | ponto falso a mais de 100 m | erro no p90 |
|---|---:|---:|---:|---:|
| AM (3000) | 42,7 → 49,9% | 15,5 → 13,8% | 10,3 → 6,7% | 7850 → 6250 m |
| BA (3000) | 38,1 → 44,6% | 9,6 → 7,6% | 5,8 → 3,8% | 362 → 179 m |
| CE (3000) | 46,7 → 52,4% | 6,1 → 5,3% | 3,8 → 2,4% | 119 → 88 m |
| ES (3000) | 58,7 → 63,3% | 9,1 → 8,6% | 4,6 → 3,9% | 163 → 127 m |
| GO (3000) | 47,5 → 53,8% | 10,8 → 9,3% | 5,2 → 3,1% | 773 → 281 m |
| MG (3000) | 66,7 → 72,1% | 4,0 → 3,3% | 2,7 → 2,2% | 45 → 38 m |
| PR (3000) | 75,5 → 80,3% | 2,8 → 2,4% | 1,3 → 1,3% | 33 → 30 m |
| RS (3000) | 66,2 → 72,9% | 3,2 → 2,3% | 2,2 → 1,6% | 38 → 32 m |
| SP (2000) | 74,2 → 77,9% | 5,0 → 4,7% | 3,0 → 2,5% | 53 → 50 m |

**Endereços que a montagem não viu** (10% ficam fora da montagem e o sorteio é só deles: mede o número interpolado):

| UF | certo | errado | ponto falso a mais de 100 m | erro no p90 |
|---|---:|---:|---:|---:|
| AM (3000) | 28,6 → 32,3% | 15,9 → 16,9% | 13,1 → 12,3% | 9145 → 9671 m |
| BA (3000) | 28,9 → 32,1% | 10,0 → 10,3% | 8,0 → 7,6% | 1558 → 1519 m |
| CE (3000) | 37,8 → 41,8% | 6,2 → 6,2% | 4,9 → 4,6% | 181 → 155 m |
| ES (3000) | 39,2 → 42,0% | 11,3 → 12,2% | 9,4 → 9,4% | 457 → 608 m |
| GO (3000) | 28,6 → 31,7% | 15,1 → 16,0% | 11,0 → 10,5% | 3197 → 2771 m |
| MG (3000) | 54,0 → 57,2% | 6,5 → 6,5% | 5,8 → 5,5% | 120 → 104 m |
| PR (3000) | 60,0 → 62,9% | 4,6 → 4,5% | 3,9 → 3,8% | 64 → 61 m |
| RS (10000) | 54,5 → 58,4% | 5,2 → 5,3% | 4,5 → 4,5% | 84 → 82 m |
| SP (2000) | 60,2 → 62,4% | 7,2 → 6,8% | 6,2 → 5,5% | 114 → 97 m |

O certo sobe nos nove estados, nas duas medidas. Com os endereços que a montagem viu, o errado e o ponto falso caem ou
ficam iguais em todos; dos sorteados, 1 a 3% a busca acertava antes e deixa de acertar, e 5 a 10% passam a ser
acertados. Com os que ela não viu, o ponto falso cai ou fica igual em oito estados e sobe 0,06 ponto no RS (10 mil
sorteados: 67 novos contra 61 que somem), mas o **errado sobe até 1 ponto em AM, BA, ES, GO e RS**. Como o ponto falso
não sobe junto (fora o do RS), o aumento líquido é de respostas num lugar que tem mesmo aquele nome e número, noutra
rua de mesmo nome: há mais ruas com número para a busca escolher. Os pontos falsos novos são de dois tipos, o número
interpolado a mais de 100 m e o de outra rua de mesmo nome ou de nome parecido, às vezes longe; no ES entram 62 e saem
62. Onde a escada passa a ter um buraco, a busca também pode preferir uma rua de outro município que tem o número:
isso é da ordem dos resultados, não dos dados.

### Cobertura e custo

| UF | endereços numa rua | ruas com número | pacote comprimido |
|---|---:|---:|---:|
| AM | 60,8% | 12.176 → 13.282 | +1,8% |
| BA | 57,4% | 63.989 → 73.369 | +2,9% |
| CE | 62,6% | 29.288 → 34.018 | +6,7% |
| ES | 80,1% | 20.725 → 24.647 | +3,2% |
| GO | 74,5% | 27.764 → 35.644 | +4,3% |
| MG | 81,6% | 145.339 → 167.872 | +4,0% |
| PR | 88,6% | 70.548 → 79.399 | +6,3% |
| RS | 82,7% | 68.035 → 79.607 | +5,7% |
| SP | 89,3% | 254.559 → 297.504 | +4,0% (87,6 → 91,2 MB) |

O passo do CNEFE em São Paulo, o maior estado, lê o arquivo em fluxo e separa as linhas por município em arquivos
temporários: a memória que o passo acrescenta caiu de 1,3 GB para cerca de 1 GB, e o tempo subiu de 3 min 45 s para
4 a 5 minutos. Na gravação, os degraus passaram a ir em `array` do numpy, o que acrescenta 170 MB em vez de 770, com os
mesmos bytes no banco. O formato do banco não mudou: o app não precisa de versão nova.

### As travas

As 413 buscas de `buscas.json`, nos bancos dos 27 estados com os números da regra: passam as mesmas 379 que passam no
banco publicado, nenhuma a menos e nenhuma em outro lugar. Nenhuma trava foi trocada ou tirada.

### Conferência à mão

Quinze acertos novos (sem número antes, certo agora) sorteados em cada um de três estados e olhados um a um, contra as
ruas e os endereços ao redor:

- **Bahia**: 15 de 15 certos.
- **Ceará**: 14 certos e 1 duvidoso ("Rua N, 256", em Fortaleza: o número sai no ponto do próprio endereço, mas numa
  "Rua N" a 82 m, e há uma "Avenida N" a 3 m).
- **Minas Gerais**: 15 de 15 certos.

## Formato proposto (a primeira ideia)

- Tabela `house_number(street INTEGER NOT NULL, side INTEGER NOT NULL, seg INTEGER NOT NULL, number INTEGER NOT NULL,
  lat INTEGER NOT NULL, lng INTEGER NOT NULL)`: `street` é o item da rua (o casado pelo nome no município; a rua do
  CNEFE que o pacote não tem vira item novo, `kind` `cnefe`), `side` 0 par / 1 ímpar, `seg` o pedaço da escada.
- A busca "Rua X, 123": acha a rua como hoje e, com o número, o pedaço da escada que o contém; fora de todos, a rua.
- Crédito do IBGE no `catalogo.json` e no README, como as outras fontes.

## A quadra em Goiás (2027-01-02)

**O que faltava.** Num endereço "Rua RB 15, Quadra 12, Lote 5" o número não existe. A busca achava a rua e mostrava o
meio dela, que numa avenida fica a quilômetros.

**A regra** (`sabia/street_blocks.py`). Cada endereço do CNEFE com quadra e coordenada própria vai para uma rua do mapa
pela mesma regra do número da casa. O ponto de (rua, quadra) é a mediana das latitudes e das longitudes dela. Fica de
fora a quadra com menos de 3 endereços, e a espalhada demais: metade deles a mais de 150 m do ponto. O lote não entra:
são 1,6 milhão, e o ponto da quadra já chega perto.

**No pacote de Goiás**, com o mapa de 2027-01-01: 168.297 quadras em 45.036 ruas. De fora, 83.387 com menos de 3
endereços e 724 espalhadas demais. O download vai de 13,8 para 15,2 MB (10% a mais) e o banco aberto, de 49,0 para
51,3 MB. A geração de Goiás sozinha levou 165 s, contra 162 s sem a tabela.

**Medido de ponta a ponta.** 500 endereços sorteados entre os 1.668.568 de Goiás com quadra e lote e sem número,
buscados como "rua, Quadra Q Lote L, localidade, cidade" no mesmo pacote, sem e com a tabela; 200 deles também sem a
localidade. A distância é a do primeiro resultado até o endereço do CNEFE.

| | Até 100 m, sem → com | Até 300 m | Mediana, dos que dão numa rua |
|---|---:|---:|---:|
| Com a localidade (500) | 32,0% → 67,6% | 60,2% → 74,0% | 132 m → 29 m |
| Sem a localidade (200) | 22,5% → 68,0% | 42,0% → 71,0% | 300 m → 29 m |
| Com a localidade, quando a quadra é achada (348) | 43,7% → 94,8% | 78,2% → 98,0% | 118 m → 24 m |
| O mesmo, só quadras com 20 endereços ou mais (124) | 41,1% → 90,3% | 73,4% → 97,6% | 128 m → 38 m |

Em 30% das buscas com a localidade a quadra não é achada, quase sempre porque a própria rua não é: aí nada muda. Ficou
mais de 100 m pior em 6 das 500.

**O limite da medida.** O endereço sorteado também entra na mediana da quadra dele. Nas quadras de 20 endereços ou mais
um só pesa pouco, e o ganho continua. Uma prova anterior, com os endereços medidos fora da conta, deu 84 m → 30 m na
mediana. O Censo também erra: não foi conferido no terreno.

**Fora de Goiás.** No Distrito Federal a quadra é o próprio registro (D19). Nos outros estados, menos de 2% dos
endereços têm quadra sem número, menos no Tocantins (5,9%). Ligar o Tocantins é acrescentar a sigla em
`street_blocks.STATES` e medir; não foi medido aqui.

