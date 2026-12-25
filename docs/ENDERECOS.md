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

Em Goiás quase dois terços dos endereços são "SN" com quadra e lote (Goiânia, Aparecida e boa parte das cidades): o
número só resolve um terço. Quadra e lote ficam para outra etapa.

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

- **Só ruas que o mapa já tem.** A primeira geração local de GO pôs também, como registro novo, a rua do CNEFE sem
  par no pacote (55 mil): o pacote foi de 8,3 MB para 18,3 MB e a busca "br-153 anapolis" passou a trazer a
  "Avenida Br 153" do CNEFE na frente da rodovia. Sem traçado, essas ruas ajudam pouco; ficaram de fora.
- **Uma linha por rua, degraus num blob** (`house_number(street INTEGER PRIMARY KEY, rungs BLOB)`, no molde do
  `street_line`): a chave é o rowid, sem índice à parte. `WITHOUT ROWID` daria o mesmo, mas a trava de esquema do
  gerador não aceita nada além do que o SQLite 3.22 lê sem surpresa.
- **Goiás, geração local:** 27.730 ruas com número, 291.404 degraus; 99.193 pedaços casados com ruas do mapa e
  121.324 sem rua de mesmo nome por perto. Pacote de 8,3 MB para 10,2 MB comprimido (+2,0 MB); as 49 buscas de
  referência passam e o banco abre igual no SQLite 3.22.

## Por que metade dos pedaços fica sem rua (2026-12-25)

**Só medição: a regra do gerador não mudou.** Hoje os endereços de mesmo nome no município fazem uma escada só, e
cada pedaço dela vai para a rua do mapa de mesmo nome (dobrado, sem o tipo do logradouro) com o **ponto central** mais
perto, a até 2 km. Dos 8,0 milhões de pedaços do país, 52% ficam sem rua: 55% em Goiás (37% dos endereços com número) e
35% em São Paulo (20%). Medido com as ruas e os endereços da geração 2026-12-08-ce43353d.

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

### Duas regras experimentadas

As duas começam igual. Cada endereço, sozinho, vai para a rua do município que passa a até **60 m** dele com o mesmo
nome e tipo; sem ela, com o mesmo nome e outro tipo; sem ela, com um nome parecido. O **mesmo nome** é comparado sem
acento, com as abreviações expandidas, o número por extenso em algarismo, a letra separada do número, sem zero à
esquerda e sem preposição. **Parecido** é uma letra de diferença por palavra (duas, nas de 7 ou mais), palavras a mais
num dos dois, a inicial no lugar da palavra, o espaço ou um dos nomes de "X ou Y"; os números têm de ser os mesmos, e
travessa, viela e beco nunca são a rua de mesmo nome.

- **A, adoção com ponte:** o que sobra forma escada com os do mesmo nome, e cada pedaço vai para a rua do mesmo nome e
  tipo a até 300 m (150 m se o nome é só número ou letra). Onde a numeração segue de um pedaço para o outro, dois degraus
  ligam os dois.
- **B, quebra no vizinho de mesmo nome:** o endereço que não tem ao lado uma rua do mesmo nome e tipo vai para a mais
  perto delas, a até 300 ou 150 m; sem nenhuma, fica com a parecida ao lado. A escada é uma por rua, e se quebra também
  **onde outro endereço do mesmo nome na cidade tem um número entre dois números seguidos da rua**.

### O que quem procura recebe

Endereços sorteados de todos os do CNEFE com número e coordenada própria; a busca de referência com "logradouro número
município"; **certo** é o 1º resultado com o número a até 100 m do endereço, **errado** é com o número mais longe.

| | publicada | A | B |
|---|---:|---:|---:|
| GO (3.000): certo | 47,5% | 50,0% | 53,8% |
| GO: errado | 10,8% | 14,1% | 9,3% |
| GO: erro no p90 | 773 m | 1.848 m | 281 m |
| ES (3.000): certo | 58,7% | 58,2% | 63,3% |
| ES: errado | 9,1% | 14,5% | 8,6% |
| ES: erro no p90 | 163 m | 1.742 m | 127 m |
| SP (2.000): certo | 74,2% | 76,2% | 77,9% |
| SP: errado | 5,0% | 6,2% | 4,7% |
| SP: erro no p90 | 53 m | 63 m | 50 m |

Com um décimo dos números fora da montagem, medido só onde há no município rua com as mesmas palavras e com uma
ordem simplificada (nome e tipo, ter o número, importância), o errado vai de 10,3% para 18,4% (A) e 10,0% (B) em Goiás,
de 10,5% para 17,5% e 10,2% no Espírito Santo e de 4,9% para 6,2% e 4,6% em São Paulo.

- **A não entrou:** dá mais números e erra mais. Um número de casa na rua errada é pior que nenhum. A variante sem a
  ponte, com uma escada só por rua, também piora o errado (GO: de 10,8% para 13,7%).
- **B é o caminho:** nas medidas acima erra menos que a publicada e acerta mais. **Ainda não está no gerador:** falta
  escrever, medir o pacote e a memória nas 27 UFs e passar as travas. Entre os endereços que a publicada acerta, B passa
  a errar ou a não dar número em parte deles (de todos os sorteados, 3,2% em Goiás, 3,1% no Espírito Santo e 1,5% em São
  Paulo), menos do que ganha (9,5%, 7,7% e 5,3%).
  O pacote cresce 4% em Goiás e em São Paulo e 3% no Espírito Santo. As travas de GO, ES e SP que passam hoje continuam
  passando.

## Formato proposto (a primeira ideia)

- Tabela `house_number(street INTEGER NOT NULL, side INTEGER NOT NULL, seg INTEGER NOT NULL, number INTEGER NOT NULL,
  lat INTEGER NOT NULL, lng INTEGER NOT NULL)`: `street` é o item da rua (o casado pelo nome no município; a rua do
  CNEFE que o pacote não tem vira item novo, `kind` `cnefe`), `side` 0 par / 1 ímpar, `seg` o pedaço da escada.
- A busca "Rua X, 123": acha a rua como hoje e, com o número, o pedaço da escada que o contém; fora de todos, a rua.
- Crédito do IBGE no `catalogo.json` e no README, como as outras fontes.
