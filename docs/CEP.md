# O CEP

Quem digita um CEP ("70040-010", "70040010" ou o endereço inteiro com ele) chega ao lugar dele, sem internet. Aqui
estão as tabelas, a consulta, o que mostrar em cada caso, e as medições que levaram a esse formato. A referência é
[`gerador/sabia/postal_search.py`](../gerador/sabia/postal_search.py) (reconhecer o CEP e achar o lugar) e
`_postal_search`, em [`gerador/sabia/search.py`](../gerador/sabia/search.py) (o resto do texto); os casos para conferir
um porte estão no conjunto de [conformidade](CONFORMIDADE.md).

Um pacote de antes não tem as tabelas, e um leitor de antes não as lê: `format_version` continua 1.

## O que a busca responde

Um CEP não é um ponto. Pode ser de um lado de uma rua, de um prédio, de um bairro ou de uma cidade inteira, e o
resultado diz qual é o caso, para o programa não fingir uma precisão que não existe.

| `kind` do resultado | O que é | No país | O ponto | `radius_m` |
|---|---|---:|---|---|
| `postal_code=street` | O CEP de uma rua, de um trecho, de uma quadra ou de um prédio | 920.982 | Um endereço dela | Mediana de 110 m |
| `postal_code=area` | De um bairro ou povoado: nenhuma rua tem a maioria dos endereços | 24.639 | Um endereço dele | Mediana de 300 m |
| `postal_code=city` | O CEP geral de uma cidade: ao menos metade dos endereços dela | 4.884 | A sede do município | Mediana de 12 km |
| `postal_code=nearby` | Não está na lista; os CEPs vizinhos estão | | O meio dos vizinhos | 1.500 m ou mais |
| `postal_code=municipality` | Só na base nacional: a cidade do começo do CEP | 25.283 começos | A sede | `null` |

`radius_m` é a distância do ponto que cobre 9 de cada 10 endereços do CEP.

## As tabelas

Nos bancos dos estados, uma linha por CEP do estado. Um CEP é de um estado só:

```sql
CREATE TABLE postal_code(cep INTEGER PRIMARY KEY, kind INTEGER NOT NULL, municipality INTEGER NOT NULL,
                         district INTEGER, street INTEGER, name TEXT, place TEXT,
                         lat INTEGER NOT NULL, lng INTEGER NOT NULL, radius INTEGER NOT NULL);
```

| Coluna | O que é |
|---|---|
| `cep` | O CEP como número, sem o zero da frente: 01310-100 é 1310100. Para mostrar, 8 dígitos com zeros à esquerda e o hífen depois do 5º |
| `kind` | 0 rua, 1 só o bairro, 2 a cidade toda |
| `municipality` | O código do IBGE (`municipality.id`) |
| `street` | O `item.id` da rua do CEP, quando o pacote a tem: o nome é o de `item.name`, e o número da casa sai de `house_number` |
| `name` | O nome da rua quando `street` é NULL (o mapa não tem essa rua, ou não com esse nome). NULL nos outros casos |
| `district` | O bairro (`district.id`), quando o pacote tem um com o nome que a fonte dá |
| `place` | O nome do bairro ou da localidade na fonte, quando `district` é NULL. Os dois NULL: sem bairro (no CEP da cidade, sempre) |
| `lat`, `lng` | O ponto, inteiros, graus × 100.000 ([Coordenadas](FORMATO.md#coordenadas)). No CEP da cidade, a sede |
| `radius` | Metros, do ponto: cobre 90% dos endereços. Nunca menos de 300 m quando só se conhecem até 3 endereços |

Exemplos do DF e de Goiás:

| CEP | `kind` | O que se lê | `radius` |
|---|---|---|---:|
| 70040-010 | 0 | SBN Quadra 1, Asa Norte, Brasília | 29 |
| 74115-030 | 0 | Avenida República do Líbano, Setor Oeste, Goiânia (`street` aponta para ela) | 841 |
| 74000-000 | 1 | Vila dos Alpes, Goiânia | 393 |
| 72930-000 | 2 | Alexânia | 23.960 |

Na base nacional, o município de cada começo de CEP (os 5 primeiros dígitos, como número), para dizer qual estado
baixar:

```sql
CREATE TABLE postal_area(prefix INTEGER PRIMARY KEY, municipality INTEGER NOT NULL);
```

## A busca, passo a passo

Vem **antes** de todos os passos de [CONSUMO.md](CONSUMO.md): se o texto tem um CEP inteiro, a busca é esta.

### 1. Reconhecer o CEP

1. Troque os traços U+2010 a U+2015 e U+2212 por `-`, e o espaço sem quebra (U+00A0) por espaço.
2. Procure, da esquerda para a direita, a expressão abaixo (serve igual em Java, Kotlin e JavaScript; `[0-9]`, e não
   `\d`, que em algumas linguagens casa dígitos de outras escritas). O CEP são os 8 dígitos dos grupos. Menor que
   1.000.000 (`00000-000`) não é CEP: siga para o próximo. Com dois CEPs, vale o primeiro.

   ```
   (?<![0-9])(?:([0-9]{5}) ?- ?([0-9]{3})(?![0-9])|([0-9]{2})\.([0-9]{3}) ?- ?([0-9]{3})(?![0-9])|(?<![0-9][.,])([0-9]{5}) ?([0-9]{3})(?![0-9]|[.,][0-9]))
   ```

3. O resto do texto: ponha uma vírgula no lugar do CEP e dobre (o `fold` da busca), sem as palavras `cep`, `brasil` e
   `brazil` e, se a última palavra que sobrou é a sigla de um estado, sem ela. É o `words`. O mesmo com a **primeira
   parte** que tenha alguma palavra, cortando em vírgula, ponto e vírgula, quebra de linha e " - ", é o `head`: num
   endereço, a rua.

"Rua 10, 152 - Setor Oeste, Goiânia - GO, 74120-020, Brasil" dá o CEP 74120020, `words` "rua 10 152 setor oeste
goiania" e `head` "rua 10". Telefone, CPF, CNPJ e coordenada não são CEP; os casos estão em `postal_code_query`.

### 2. Achar o lugar

No banco do estado:

1. **Na lista:** `SELECT * FROM postal_code WHERE cep = 74120020`.
2. **Fora da lista, com vizinhos:** CEPs seguidos ficam no mesmo bairro. Pegue até 5 de cada lado, com os mesmos 5
   primeiros dígitos e sem os de cidade:

   ```sql
   -- 74120-025
   SELECT * FROM postal_code WHERE cep BETWEEN 74120000 AND 74120025 AND kind <> 2 ORDER BY cep DESC LIMIT 5;
   SELECT * FROM postal_code WHERE cep BETWEEN 74120025 AND 74120999 AND kind <> 2 ORDER BY cep LIMIT 5;
   ```

   - o ponto é a mediana das latitudes e a das longitudes;
   - o raio, 3 vezes a mediana das distâncias deles ao ponto, arredondado, e ao menos 1.500 m. Com um vizinho só, que
     não diz quanto os outros se espalham, 15.000 m;
   - o município é o mais comum deles; o bairro (o par `district`, `place`), o mais comum, se ao menos metade o tem. No
     empate, o que aparece primeiro, na ordem das duas consultas.
3. **Só a cidade nesse começo de CEP:** sem vizinhos, o primeiro CEP com `kind` 2 dos mesmos 5 dígitos: o ponto, o
   município e o raio dele.
4. Nada disso: o CEP não é deste estado, e o resultado é vazio.

Na base, sem `postal_code`: o município de `postal_area` com `prefix` = os 5 primeiros dígitos.

### 3. O número da casa

Num endereço com CEP, o número da casa é o **primeiro** de `words` que não é zero, tem até 5 dígitos e não vem logo
depois de uma palavra que leva número no nome (`NAME_NUMBER_WORDS`: "rua 10", "quadra 5"), de uma do complemento
(`UNIT_WORDS`: "apto 302", "sala 5") nem de uma letra solta ("t 63"). Um conector logo antes dele (`n`, `no`, `nr`,
`num`, `numero`) decide na hora, e sai junto.

Se o CEP aponta para uma rua (`street`) e a escada dela tem o número ([`house_number`](FORMATO.md#house_number)), o
resultado é o ponto da casa, com `house_number`, e `radius_m` fica `null`. Senão, o ponto do CEP.

### 4. O resto do texto

O que sobra depois do número pode só repetir o que o CEP já disse ("setor oeste goiania") ou pedir outra coisa
("farmacia 74120-020"; a rua, num CEP que é da cidade toda). Tire as palavras vazias e compare cada uma, sozinha e como
palavra já terminada, com o nome, o bairro e o município do CEP e com as de `DISTRICT_FILLERS` (o tipo do bairro, que a
fonte muitas vezes não escreve), como no critério 1 da ordem ([CONSUMO.md](CONSUMO.md), passo 9). Se todas casam, ou se
o lugar não tem raio (a base), não há mais nada a procurar.

Senão, procure em volta do CEP, com a busca comum e a posição do ponto dele. Dois textos, nesta ordem, até um deles dar
resultado:

1. a rua e o número: `words` até o número da casa, inclusive ("rua 5 120");
2. a primeira parte do endereço: `head` ("rua 5", "farmacia").

Cada um vai com o nome do município no fim, a não ser que já termine com o de um ou seja só uma categoria. Dos 50
primeiros resultados, ficam os que estão a até 1.000 m do ponto do CEP, ou até o raio dele, se for maior. O bairro fica
de fora de propósito: em 160 endereços reais de cidades com CEP geral, em Goiás, a rua com o número achou a certa em 95,
e o texto inteiro, com o bairro, em 16.

### 5. A ordem

- CEP de rua (`street`): ele primeiro, os outros depois, sem repetir a rua dele. É um lugar só, e o que a pessoa pediu.
- Os outros: primeiro o que o texto achou, e o CEP por último, sempre dentro do `limit` (os outros são cortados antes).

"Rua 5, 120, Centro, Jaraguá - GO, 76330-000" dá "Rua 5, 120, Jaraguá" e, no fim, "Jaraguá", o CEP geral da cidade.

O resultado do CEP tem `cls` `postal_code`, `kind` da primeira tabela, `id` da rua ou 0, `name` a rua (ou o bairro, ou a
cidade), `district` e `municipality`, e mais `postal_code` (o número) e `radius_m`.

### 6. Com vários pacotes

Consulte todos e fique com um lugar só: na lista de algum estado; senão o `nearby` de menor raio; senão o município da
base (só quando nenhum estado instalado respondeu). Um CEP é de um estado só, então um pacote só o tem na lista; se dois
tiverem, por segurança, mostre os dois. Uma **coordenada** digitada vem antes do CEP. Se nenhum pacote conhece o CEP e há
mais texto, vale buscar só `words` pela busca comum, dizendo que o CEP não foi achado.

No Android, `rawQuery` liga todo argumento como texto. Contra uma coluna inteira a comparação converte sozinha (`cep =
?`, `cep BETWEEN ? AND ?`), mas numa expressão ou no `LIMIT`, não: escreva os números na consulta.

## O que mostrar

| Resultado | Título | Embaixo |
|---|---|---|
| `street` | "Rua 10" ("Rua 10, 152", com o número) | "Setor Oeste, Goiânia · CEP 74120-020" |
| `area` | "Vila dos Alpes" | "Goiânia · CEP 74000-000, só do bairro" |
| `city` | "Alexânia" | "CEP geral da cidade. Digite também a rua" |
| `nearby` | "Setor Oeste" (ou a cidade, sem bairro) | "Goiânia · CEP fora da lista; lugar aproximado" |
| `municipality` | "Brasília" | "CEP desta cidade. Baixe os dados do estado para achar a rua" |

- Com `radius_m` acima de 2.000, em `street` e `area`, diga "lugar aproximado": são os CEPs rurais e os que a fonte põe
  em dois lugares (2,7% dos de rua).
- Não diga que um CEP de bairro tem "várias ruas": quase sempre os Correios têm uma rua para ele, e é a fonte que não
  diz qual.
- De 5 a 7 dígitos, só números: falta terminar o CEP. A referência não responde nada; uma dica basta ("complete o
  CEP").
- Não prometa "o CEP oficial": a lista é a do Censo de 2022 e a do mapa (abaixo).

## De onde vem

**1. CNEFE do Censo 2022 (IBGE).** O mesmo arquivo dos números das casas ([ENDERECOS.md](ENDERECOS.md)): todo endereço
traz o CEP e a coordenada. São 111 milhões de endereços e 931.499 CEPs. O IBGE conferiu os CEPs com a lista dos Correios
pela primeira vez neste Censo ([nota metodológica](https://biblioteca.ibge.gov.br/visualizacao/livros/liv102091.pdf), p.
13); quando a rua não batia de imediato, "o recenseador era orientado a selecionar um CEP válido mais próximo".

**2. OpenStreetMap.** O CEP dos objetos do mapa (`addr:postcode` e `postal_code`), que acompanha o que mudou depois do
Censo: 116 mil CEPs, 19.385 deles fora do CNEFE.

Como cada CEP ganha um lugar (`gerador/sabia/postal_codes.py`):

- **O estado** é o da faixa do CEP nos Correios (os 3 primeiros dígitos, `RANGES`). O endereço com um CEP da faixa de
  outro estado fica de fora: é erro de digitação (Mazagão, AP, é 68940-000, e alguém escreveu 98940-000, que é de
  Tuparendi, RS) ou a casa de um lado da divisa com o CEP da cidade do outro. São 13 CEPs no país.
- **Os pedaços.** O IBGE pôs o CEP pelo nome da rua, e a "Rua 14" que existe em dois bairros levou o mesmo CEP nos dois.
  Os endereços de cada CEP são separados em pedaços (quadrados vizinhos de 500 m); ficam os três maiores.
- **Os vizinhos decidem.** CEPs seguidos ficam no mesmo bairro. O pedaço a mais de 2 km dos 5 CEPs de cada lado (e a
  mais de 3 vezes a dispersão deles) perde para outro que fica perto, ou para o mapa.
- **Dúvida vira raio.** Se nada decide entre dois lugares, o raio cobre os dois.
- **Cidade recodificada.** Onde 4 em cada 10 CEPs do mapa discordam do CNEFE, os Correios refizeram os CEPs depois do
  Censo, e vale o mapa. Hoje, só Contagem (MG).
- **O ponto** é um endereço de verdade, o mais perto do meio do pedaço, na rua que tem a maioria dos endereços.
- **O nome** vem sem acento e em caixa alta; os acentos voltam pela grafia mais comum de cada palavra no próprio pacote.
- **O bairro** é a localidade que o CNEFE escreve, não o polígono que contém o ponto: em 60 CEPs do DF e de GO em que os
  dois nomes diferem, a localidade é o bairro dos Correios em 55, e o polígono, em 13.

A leitura é a que o gerador já fazia para os números das casas: o CNEFE não é lido duas vezes.

## O que foi medido (2026-12-24)

### Os CEPs de cada estado

"Endereços em CEP geral": a parte dos endereços do Censo com CEP terminado em 000, de uma cidade ou de um distrito. São
43% no país, e para eles o CEP sozinho não acha a casa: é preciso digitar também a rua. Os raios são dos CEPs de rua;
"na rua do mapa" são os que apontam para uma rua do pacote; "a mais no pacote", a tabela compactada.

| UF | CEPs | De rua | Do bairro | Da cidade | Endereços em CEP geral | Raio até 200 m | Raio até 1 km | Na rua do mapa | A mais no pacote |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| AC | 3.070 | 2.952 | 97 | 21 | 57% | 67% | 91% | 73% | 0,05 MB (3,5%) |
| AL | 8.651 | 8.050 | 504 | 97 | 60% | 74% | 96% | 60% | 0,15 MB (4,2%) |
| AM | 10.306 | 9.790 | 459 | 57 | 49% | 71% | 93% | 64% | 0,18 MB (3,3%) |
| AP | 2.215 | 2.075 | 126 | 14 | 32% | 54% | 94% | 69% | 0,04 MB (3,0%) |
| BA | 48.237 | 46.483 | 1.358 | 396 | 64% | 77% | 97% | 61% | 0,82 MB (3,8%) |
| CE | 24.541 | 23.573 | 801 | 167 | 55% | 64% | 95% | 71% | 0,42 MB (3,6%) |
| DF | 26.679 | 26.334 | 345 | 0 | 2% | 83% | 99% | 1% | 0,37 MB (14,4%) |
| ES | 23.832 | 23.208 | 562 | 62 | 36% | 73% | 97% | 66% | 0,41 MB (5,2%) |
| GO | 48.539 | 44.935 | 3.382 | 222 | 37% | 64% | 97% | 79% | 0,79 MB (6,7%) |
| MA | 11.022 | 10.502 | 308 | 212 | 75% | 66% | 92% | 73% | 0,19 MB (2,5%) |
| MG | 105.416 | 103.017 | 1.628 | 771 | 47% | 69% | 97% | 74% | 1,79 MB (3,8%) |
| MS | 12.069 | 11.840 | 155 | 74 | 52% | 53% | 96% | 81% | 0,21 MB (2,8%) |
| MT | 17.605 | 17.076 | 398 | 131 | 55% | 61% | 95% | 73% | 0,31 MB (3,6%) |
| PA | 16.319 | 15.217 | 972 | 130 | 62% | 61% | 92% | 67% | 0,28 MB (3,1%) |
| PB | 11.771 | 11.239 | 316 | 216 | 64% | 74% | 98% | 71% | 0,21 MB (3,2%) |
| PE | 33.966 | 32.694 | 1.107 | 165 | 51% | 77% | 96% | 70% | 0,58 MB (4,6%) |
| PI | 7.655 | 6.493 | 942 | 220 | 70% | 58% | 93% | 69% | 0,13 MB (2,3%) |
| PR | 52.695 | 51.537 | 796 | 362 | 45% | 62% | 97% | 81% | 0,91 MB (3,5%) |
| RJ | 77.911 | 75.317 | 2.541 | 53 | 15% | 70% | 95% | 67% | 1,34 MB (6,1%) |
| RN | 12.484 | 12.072 | 250 | 162 | 58% | 75% | 97% | 72% | 0,21 MB (3,6%) |
| RO | 9.093 | 8.909 | 137 | 47 | 52% | 64% | 96% | 81% | 0,14 MB (4,0%) |
| RR | 2.366 | 2.321 | 31 | 14 | 41% | 41% | 96% | 89% | 0,04 MB (2,5%) |
| RS | 49.717 | 48.141 | 1.119 | 457 | 49% | 64% | 96% | 74% | 0,85 MB (2,8%) |
| SC | 41.247 | 40.326 | 653 | 268 | 48% | 67% | 97% | 84% | 0,65 MB (2,9%) |
| SE | 6.016 | 5.699 | 246 | 71 | 65% | 76% | 97% | 72% | 0,10 MB (2,7%) |
| SP | 280.645 | 276.008 | 4.278 | 359 | 20% | 71% | 98% | 77% | 4,88 MB (5,6%) |
| TO | 6.438 | 5.174 | 1.128 | 136 | 67% | 62% | 97% | 45% | 0,11 MB (3,1%) |
| **Brasil** | 950.505 | 920.982 | 24.639 | 4.884 | 43% | 69% | 97% | 72% | 16,2 MB (4,3%) |

O DF quase não tem rua do mapa ligada porque lá o CEP é da quadra e do bloco ("SQS 308 Bloco C"), nomes que o
OpenStreetMap não usa nas vias; o ponto e o nome vêm do CNEFE do mesmo jeito.

### O ponto está certo?

| Conferido contra | CEPs | Mediana | p90 | Mais de 2 km | Dentro do raio + 100 m |
|---|---:|---:|---:|---:|---:|
| OpenStreetMap, 3 objetos ou mais juntos | 28.971 | 64 m | 355 m | 0,6% | 93% |
| CNES e ANP, 3 registros ou mais juntos | 19.517 | 143 m | 652 m | 2,5% | 85% |
| CEPs só do mapa, contra CNES e ANP | 354 | 133 m | 667 m | 4,2% | 80% |

A primeira linha não é independente de todo (o mapa também decide os casos de dúvida); a segunda é. O CNES e a ANP têm
erro próprio: endereço de estabelecimento, coordenada digitada à mão.

O nome da rua é outro em 10% dos CEPs, contra as duas fontes: parte é grafia ("Rua 7 de Setembro" e "Rua Sete de
Setembro"), parte é a rua vizinha, pelo que o IBGE diz acima.

### 100 CEPs conferidos um a um

Sorteio com semente fixa, três de rua por UF, mais 10 de bairro e 9 de cidade; o nome conferido no ViaCEP e o ponto na
AwesomeAPI, que não usam o CNEFE.

- **De rua (81):** 80 existem nos Correios, todos no município certo; em 73 a rua é a mesma. A distância entre os dois
  pontos: mediana de 86 m, p90 de 841 m; 64 a até 500 m, 73 a até 1 km, **7 a mais de 2 km**.
- **Dos 7,** em cinco o nosso ponto é que está certo (a rua do mapa ou os CEPs vizinhos estão a menos de 700 m dele):
  69017-185 (AM), 25931-450 (RJ), 74355-810 (GO), 69911-665 (AC) e 65081-685 (MA). Em um não dá para saber: 13565-881
  (São Carlos, SP).
- **Um erro nosso: 89840-959** (SC). É da Rua Almirante Barroso, no centro de Coronel Freitas; o Censo o deu a quatro
  endereços, dois deles rurais, e o ponto caiu nesses, a 4,4 km. Depois disso o raio passou a cobrir os dois lugares
  quando o pedaço escolhido não tem a maioria dos endereços.
- **Rua diferente:** 57084-315 (AL), 73401-809 (DF), 78051-902 (MT) e 66615-796 (PA), com o ponto a até 552 m do outro;
  38038-426 (MG), a mesma rua com o nome antigo; e os dois de cima, de SC e de SP. 68900-000 (AP) era o CEP geral de
  Macapá e não existe mais.
- **De bairro (10):** todos no município certo. A outra fonte põe 5 a mais de 2 km; em três deles o bairro no mapa está
  do nosso lado (Abrantes, Jacinta Andrade e Paiol de Baixo), nos outros dois não dá para saber.
- **De cidade (9):** 8 certos; 14850-000 (Pradópolis, SP) já não existe, porque a cidade ganhou CEP por rua.

### O que mudou desde 2022

A lista oficial de hoje é a dos Correios (DNE), paga, que não entra aqui; não dá para contar exato. O que se vê:

- uma cidade refez os CEPs: Contagem (MG), onde 52% dos 2.103 comparados com o mapa ficam a mais de 1,5 km (os 6
  conferidos no ViaCEP deram razão ao mapa);
- três cidades que tinham só o CEP geral ganharam CEP por rua: Osório (RS), Igarapé (MG) e Pradópolis (SP);
- de cada 100 estabelecimentos do CNES e postos da ANP, 9 têm um CEP que o CNEFE não tem (20.289 CEPs): parte é CEP novo
  ou de grande usuário, parte é erro de cadastro. O mapa cobre 2.025 deles.

### O CEP que não está na lista

Tirando da lista, um de cada vez, CEPs que o mapa conhece, e respondendo pelos vizinhos:

| CEPs | Mediana | p90 | Mais de 2 km | O raio cobre |
|---|---:|---:|---:|---:|
| Só do mapa (5.883) | 284 m | 1.275 m | 5,4% | 94,4% |
| Do CNEFE (6.308) | 265 m | 910 m | 2,5% | 97,3% |

Com um vizinho só, 4 de cada 5 ficam a até 15 km dele: daí o raio maior.

### Tamanho, tempo e memória

- **Pacotes:** +16,2 MB no país, de 378,3 MB para baixar (+4,3%), e +41,4 MB no aparelho. A base cresce 51 kB. A tabela
  gasta ~17 bytes por CEP compactada; arredondar o raio ou o ponto não economiza nada.
- **Geração:** ~5 min a mais na leitura do CNEFE e 20 s na do extrato. A memória não passa do pico de hoje, o da leitura
  do extrato: os CEPs ficam em arquivos temporários enquanto o CNEFE é lido, e cada um dos 64 vira tabela sozinho, depois
  que os números das casas saem da memória (São Paulo: 799 MB). Medido por partes: a geração do Brasil inteiro com o CEP
  ainda não foi feita.
- **Consulta:** 8 a 13 ms em Goiás, no Python.

## Licença

O IBGE publica o CNEFE na área de downloads públicos ("Todos os arquivos aqui disponíveis são públicos"), sem citar uma
licença no arquivo nem na nota metodológica. Vale a regra geral dos dados do Executivo federal: "de livre utilização
pelos Poderes Públicos e pela sociedade" ([Decreto 8.777/2016](https://www2.camara.leg.br/legin/fed/decret/2016/decreto-8777-11-maio-2016-783082-normaatualizada-pe.html),
art. 4º). O crédito é "IBGE, CNEFE, Censo Demográfico 2022", já no `attribution` dos pacotes. O CEP do OpenStreetMap
está sob a ODbL, como o resto. Nada vem da base dos Correios (o DNE): o ViaCEP e a AwesomeAPI serviram só para conferir
a amostra.

## O que fica de fora

- **CEP de grande usuário e caixa postal** que o Censo não visitou e o mapa não tem: responde pelos vizinhos.
- **A faixa de números** de um CEP ("de 1 a 499, lado ímpar"): o CNEFE permitiria calcular, mas quem busca o CEP quer o
  lugar, e quem tem o número usa a escada.
- **Buscar o CEP de uma rua** (o caminho inverso): a tabela permite (`street`), a busca não oferece.
- **A rua mais provável de um CEP de bairro:** a mais comum acerta só de 41% a 59% das vezes. Melhor o bairro certo que
  a rua errada.
