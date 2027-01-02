# Como usar os pacotes

Para quem lê os pacotes: um programa no celular, um site, um script. O formato está em [`FORMATO.md`](FORMATO.md);
aqui, o que fazer com ele. A busca descrita abaixo está escrita, como referência, em
[`gerador/sabia/search.py`](../gerador/sabia/search.py), e é ela que as travas de cada geração usam para conferir as
buscas de verdade (`gerador/buscas.json`).

## Instalar

1. Leia o `catalogo.json` e escolha os pacotes: a **base** (todos os municípios do país) e os estados que interessam.
   O `bbox` de cada pacote é `[lat_min, lon_min, lat_max, lon_max]`, com a **latitude primeiro** (não é a ordem do
   GeoJSON): um ponto (lat, lon) está no retângulo se `bbox[0] <= lat <= bbox[2]` e `bbox[1] <= lon <= bbox[3]`. O
   retângulo é dos municípios inteiros e arredondado para fora, então os de estados vizinhos se sobrepõem.
2. Baixe cada arquivo e confira o `sha256`.
3. Descompacte (zstd) uma vez e guarde o `.sqlite`. O cabeçalho do quadro zstd traz o tamanho descompactado, para
   conferir o espaço antes.
4. Abra só leitura e confira `SELECT value FROM meta WHERE key = 'format_version'`: **recuse uma versão maior** que a
   que o seu código conhece.

Cada estado é independente: dá para instalar, atualizar e apagar um sem mexer nos outros, e gerações diferentes
convivem (o `build_id` de cada um está em `meta`).

As coordenadas são WGS84. No banco, `lat` e `lng` são inteiros, graus × 100.000, e os blobs vêm em pares `lat, lng`:
**latitude primeiro** em tudo, banco e catálogo ([`FORMATO.md`](FORMATO.md#coordenadas)).

## Buscar

Com vários estados instalados, rode a busca em cada banco e junte os resultados pela mesma ordem. A base serve quando
o estado da cidade não está instalado (e diz, pela `uf`, qual pacote baixar).

**O CEP vem primeiro.** Se o texto tem um CEP inteiro, sozinho ("74120-020") ou num endereço, a busca é outra, a da
tabela `postal_code`: [`CEP.md`](CEP.md). Os passos abaixo são os do texto sem CEP.

1. **Dobrar o texto** como o gerador: minúsculas, sem acento (decomposição NFKD sem as marcas), tudo o que não é letra
   ou dígito vira espaço.
   **O estado no fim** ("Avenida Brasil, 100 - Jundiaí, Anápolis - GO"): todo registro é do estado do pacote
   (`meta.uf`) e nenhum o diz, então, com ele, a busca não acharia nada. Se o texto termina com a sigla ou o nome desse
   estado, com ou sem "brasil" ou "brazil" depois (`search.before_state`), procure (`search._readings`; os nomes de
   lugar se comparam dobrados e já com os erros de digitação trocados):
   - **só o que vem antes do estado**, se é a **sigla** e isso termina com o nome inteiro de um lugar do pacote
     (`cls = 'place'`: cidade, vila, bairro): "campina grande pb", "hotel campina grande pb". O **nome** do estado é
     também o de ruas, bairros e hotéis: com ele, isso tem de ser, inteiro, o nome de um município ou de uma cidade ou
     vila (`place=city`, `place=town`, `place=village`: "campina grande paraiba", "trancoso bahia"), ou terminar com o
     de um município, com mais que o tipo de uma rua antes ("rua 2 campina grande paraiba", mas não "avenida campina
     grande paraiba");
   - São Paulo, Rio de Janeiro e Goiás são também **cidades**, e nesses estados o nome do estado pode ser o dela. O
     município que tem o nome de um bairro (`district`) dessa cidade cai no caso seguinte: "pacaembu sao paulo" é o da
     capital. E, com uma rua antes do município, o texto inteiro vem primeiro, sem o que se tenta quando nada se acha, e
     só vale se o primeiro resultado é dessa cidade: "rua barao de mesquita rio de janeiro" fica na Tijuca, e "rua 90
     goiania goias", em Goiânia;
   - **senão, o texto inteiro**, com todos os passos, e, se ele não acha nada, o que vem antes do estado: "hotel
     paraiba", "avenida paulista 1000 apto 51 sao paulo".

   Com vários pacotes, no primeiro caso só responde o desse estado: nos outros, a sigla ainda seria uma palavra a
   casar. Na base nada muda, porque o texto dela traz a sigla e o nome dos estados.
   **Erros de digitação** (com a tabela `vocab`; pacote sem ela, pule): cada palavra só de letras que não está em
   `vocab` nem nas tabelas de busca (`category`, as duas colunas de `word_form`, as palavras de `drop_prefix`, as
   palavras vazias, `n`/`no`/`nr`/`num`/`numero` e as que levam número no nome) é trocada pela mais parecida. A última
   palavra, ainda sendo digitada, existe se alguma palavra começa com ela (`word >= ? AND word < ?||'{'`), e a troca
   é pelo começo de uma palavra (com 1 letra a mais ou a menos que a digitada). Erros aceitos: nenhum até 3 letras, 1
   de 4 a 7, 2 a partir de 8, contando letra a mais, a menos, trocada e duas vizinhas trocadas de lugar. A primeira
   letra é igual ou do mesmo som (`c k q s z x`, `g j`, `i y`, `u v w`), e um `h` mudo no começo da candidata não
   conta ("otel" e "hotel"). As candidatas são as de `vocab` com essa primeira letra (`word >= 'c' AND word < 'd'`,
   e o mesmo com `h` na frente) e tamanho perto, mais as palavras das tabelas de busca. Vence a de menos erros; no
   empate, a mais comum (`n`; as das tabelas contam 0) e a palavra inteira antes do começo dela. Daqui em diante, a
   busca é a do texto trocado. **Sem nenhum resultado**, refaça a busca uma vez com cada palavra (menos as das tabelas
   de busca) trocada pela vizinha mais comum, mesmo existindo no pacote ("rua 90 goiana" → "goiania").
   A palavra errada que existe no pacote ("kenedy", "izabel") não se troca assim: para ela há a troca de uma palavra só,
   depois do passo 7.
2. **Expressão dispensável no começo:** as linhas `drop_prefix` de `word_form` ("cidade de goias" → "goias").
3. **Município citado:** se a busca **termina** com o nome inteiro (dobrado) de um município da tabela
   `municipality`, ele é o município citado; vale o nome mais longo ("rua 10 aparecida de goiania" é Aparecida de
   Goiânia, não Goiânia). No meio da busca, o nome de um município é só uma palavra ("avenida anhanguera goiania":
   Anhanguera também é município).
4. **Palavras vazias:** tire "de", "da", "do", "dos", "das", "e" (a não ser que a busca seja só elas).
5. **Categoria:** primeiro as frases de `category` (as linhas com espaço, comparadas sem as palavras vazias, da mais
   longa à mais curta: "posto de saude" é clínica, não posto de combustível; "pronto socorro"; "caixa eletronico");
   senão, a primeira palavra que está em `category` vira filtro de `kind` (os valores separados por vírgula). Sem
   categoria, uma palavra de `brand` ("ipiranga", "shell", "drogasil") dá os tipos da marca, mas **fica no texto**
   (casa no nome) e o tipo dela vem antes no critério 5 da ordem. As palavras das frases e as marcas também são
   "conhecidas" para a correção de erros (passo 1).
   As outras palavras continuam como texto. Busque dos dois jeitos e junte: com o filtro de tipo (e sem a palavra da
   categoria no texto) e sem o filtro (com a palavra no texto: "Posto Cerrado" tem "posto" no nome). Só a categoria,
   sem mais nada ("posto"), é uma busca por perto: os registros do tipo nos 9 quadrados em volta, do mais perto.
6. **Alternativas de cada palavra** (`word_form`): a própria palavra; nas linhas `abbr`, a forma por extenso de uma
   abreviação digitada ("dr" → "doutor") e, no outro sentido, a abreviação de uma palavra digitada por extenso
   ("capitao" → "cap"), esta **só como palavra inteira** (para "setor" → "st" não casar com "styles"); as linhas
   `form` e `number`, estas também **só como palavra inteira** ("10" casa com "dez", nunca com "dezesseis"; "1a", com
   "primeira"; "xv", com "15").
7. **Número da casa:** o último número da busca, quando vem depois de outra palavra, é o número da casa ("rua 10,
   152, setor oeste"; "rua 10 nº 152": `n`, `no`, `nr`, `num` e `numero` logo antes dele saem junto). Não é número da
   casa o que vem logo depois de uma palavra que leva número no nome (`rua`, `avenida`, `quadra`, `lote`, `km`, `br`,
   a sigla de um estado e as outras da lista `NAME_NUMBER_WORDS` de `search.py`) nem o que vem depois de uma letra
   solta ("avenida t 63"). Com número da casa, busque também as ruas (`cls = 'street'`) com as outras palavras, e
   cada termo inteiro se o número fechava a busca (quem digitou já passou da rua). Nas ruas com mais palavras
   casadas, procure o número na escada da rua (`house_number`, ver [`FORMATO.md`](FORMATO.md)): no lado do número
   (par 0, ímpar 1), o pedaço com um degrau igual a ele ou com dois degraus seguidos que o cercam, e a posição
   interpolada entre os dois. Nunca de um pedaço para outro. A rua com o número vem antes das outras com as mesmas
   palavras, no ponto do número; sem pedaço que o cerque, a rua continua no resultado, no ponto dela e sem número.
   Se nada foi achado e a busca traz um lote, uma quadra, um complemento ou um "s/n", procure de novo, até achar
   (`search.looser`). Daqui em diante, as palavras do endereço (`UNIT_WORDS`, `LOT_WORDS`, `BLOCK_WORDS` e `FLOOR_WORDS`)
   valem como foram digitadas, sem a correção do passo 1: "apto", que não está em nome nenhum, virava "alto". Primeiro,
   o endereço como a busca o lê (`search.address_forms`):
   - sem o "sem número": `s n` (o "s/n" dobrado), `s no`, `sn`, `s numero`, `sem numero`, `sem no`, `sem n`, quando há uma
     palavra antes e não vem um número depois;
   - a quadra e o lote colados no valor separados dele ("qd12" → "qd 12", "lt5" → "lt 5");
   - sem o "nº" entre a cabeça e o número ("quadra no 12"), e com a letra junto do número da quadra ou do lote
     ("quadra 12 a" → "quadra 12a"), menos "e" e "n" e a letra seguida de número;
   - sem a letra depois do número da casa ("rua x 50 a" → "rua x 50"), se ele não é do nome: a palavra antes dele tem
     mais de uma letra e não está em `NAME_NUMBER_WORDS` nem em `UNIT_WORDS` ("rua 50 a" e "avenida t 63 a" ficam);
   - da terceira palavra em diante, sem "fundos", "terreo" e "sobreloja", sem o andar ("2o andar", "12 andar") e sem a
     palavra "bairro" antes de outra;
   - depois de uma palavra que dá nome (`NAMING_WORDS`: "rua", "via", "avenida"...), a letra é o nome e não é quadra,
     lote nem "s/n" ("rua q 10", "via l 2", "rua s n").
   Depois, sobre esse texto: sem o apartamento (`UNIT_WORDS`) e com "lote N", "lt N" ou "casa N" trocado por "n N"
   ("qr 425 conjunto 1 lote 14" → "qr 425 conjunto 1 n 14"); sem o lote; sem a quadra. E os quatro de novo, lendo também
   a quadra e o lote dados por uma letra só: "q 12" e "q12" viram "quadra 12" e, logo depois do valor de uma quadra, "l 5"
   e "l5" viram "lote 5". Sozinho, o "l" é nome: "l2 sul quadra 605" é na L2 Sul. Pule o texto em que, fora a cidade, só
   sobrou um número: "quadra 138, 17, planaltina" não é a Rua 17. Com vários pacotes, só passe ao passo seguinte quando
   nenhum deles achou nada.
   **A quadra** (`search._in_block`, só no pacote que tem `street_block`). Se a busca traz a quadra
   (`search.block_in`, que lê as mesmas formas: "quadra 12", "qd12", "q. 12", "qd 12 a lote 5"), responda como acima, mas pedindo pelo menos
   `BLOCK_ROWS` (50) resultados. Para cada rua sem número de casa que tem a quadra em `street_block`, troque o ponto
   pelo dela; essas ruas vão para a frente, na ordem em que já estavam, e só então corte no limite pedido. O lote não muda
   o ponto.
   **A rua perto do bairro** (`search._around_district`): se nem assim, e as palavras do fim, antes da cidade, são o nome
   inteiro de um bairro de `district` (todas elas são dele e todas as dele estão ali, menos as vazias e, dele, o tipo
   de `DISTRICT_FILLERS`; vale a sequência mais comprida), procure o que vem antes, com a cidade, e fique só com o que
   está a até `DISTRICT_REACH_M` (1.000 m) do ponto do bairro. O bairro de uma rua é o do meio dela: "avenida t 63 setor
   bueno goiania" não achava a avenida, que está no Jardim América. O ponto do bairro é a posição dessa busca, e a
   distância até uma rua é a do traçado dela (os pedaços de `street_line` nos 9 quadrados em volta do ponto); sem o
   número da casa, a rua vem no lugar do traçado mais perto do bairro (`street_lines.closest`), e não no meio dela. Sem
   a cidade no texto, tente até `DISTRICT_TRIES` (3) bairros com o nome, do mais perto de quem procura (sem a posição,
   do município mais importante), cada um com a cidade dele. Antes do bairro tem de haver um nome ou um número, e não só
   o tipo da rua. Faça isso com o texto inteiro e, sem nada, com os de `looser`.
   **A rua com nome de letra** (`search.letter_number`), por último: o número logo depois de uma letra solta é do nome
   ("avenida t 63"), mas, se nada se achou, é o da casa. Ponha `n` antes do último número da busca ("rua b 100 goiania"
   → "rua b n 100 goiania"), leia até `LETTER_ROWS` (50) resultados e fique só com os de nome acabado nessa letra: a Rua
   B-5 é outra. Também com os textos de `looser` e, em cada um, primeiro a busca comum e depois a rua perto do bairro.

   **Ainda sem nada**, em **nenhuma** leitura do texto (com e sem o estado) nem em nenhum pacote, tente nesta ordem, até
   achar (`search._answer`). Nada disto muda uma busca que já respondia:
   1. só a rua, na cidade (`search._address`, abaixo), em cada leitura;
   2. a letra e o número de outro jeito (`search.other_forms`): sem o zero à esquerda ("rua 09" → "rua 9"); separados
      ("rua t53" → "rua t 53", "br153" → "br 153"); juntos ("w 3 sul" → "w3 sul"); e sem o bloco e o conjunto
      (`BUILDING_WORDS`: "scs quadra 1 bloco a" → "scs quadra 1"). Cada texto passa por todos os passos até aqui e, se
      nenhum deles acha nada, por "só a rua, na cidade";
   3. uma palavra de cada vez (`search._one_word`, abaixo), em cada leitura;
   4. só a rua, na cidade, com uma palavra trocada (`search._address` com `swap`), em cada leitura.

   **Só a rua, na cidade.** É o que acha o endereço de um recibo, de um cadastro ou de uma mensagem, com o complemento e
   um bairro que o pacote não conhece, ou que fica longe da rua: "Av. Anhanguera, 5000, bloco B, apto 101 - Jardim Tal,
   Goiânia".
   - **A cidade** (`search._cities_of`) é o nome de município mais comprido no fim do texto. Sem nada nela, ou sem ela, e
     com a posição, tente também **a de quem procura**: a do registro do pacote mais perto da posição
     (`search._municipality_at`: no quadrado dela e, sem nenhum, nos 8 em volta), com o texto inteiro. Mas não quando ele
     acaba com outro lugar: "Rua Augusta, 500, Consolação, São Paulo", de quem está em Goiânia, não é a Rua Augusta de
     Goiânia. Sem cidade nenhuma, nada.
     O outro lugar é o município do estado, a sigla de outro estado ou uma cidade do país, com ou sem o nome do estado
     depois (`search.other_place`; os nomes das cidades são os da base, em `cities` de `search.search`). Ele é, mesmo
     assim, um **bairro daqui** se: vem depois do tipo de um bairro (`DISTRICT_TYPES`: "vila esperança", e aí esta leitura
     é tentada antes da outra); é o nome de um bairro do município de quem procura, com ou sem o tipo ("campinas", em
     Goiânia); ou, só para a cidade de outro estado que não está em `BIG_CITIES` (as capitais e as de mais de 500 mil
     habitantes) e acaba o texto, é exatamente o nome de um bairro de qualquer município do pacote ("são josé").
   - Nada também para o km de uma estrada (passo 8), se o texto não começa com um tipo de rua de cidade (`CITY_TYPES`): a
     estrada inteira não diz onde. O tipo repetido ("rua rua do cruzeiro") vale uma vez.
   - **Os pedaços** do texto que podem ser a rua (`search.street_parts`), do mais comprido ao mais curto. Da última
     palavra à segunda: até um número, que fica como número da casa ("rua x 50 predio azul" → "rua x n 50"), se a palavra
     antes dele não é de complemento; e o que vem antes da primeira vírgula ou travessão do texto digitado, de um "s/n",
     de um zero ou de uma palavra que só vem depois da rua (`AFTER_STREET`: "setor", "jardim", "apto", "centro"...). Cada
     um tem de ter mais que o tipo da rua.
   - Procure cada pedaço, com a cidade e as palavras inteiras já corrigidas (passo 1), nos passos 8 e 9, com até
     `DISTRICT_ROWS` (50) resultados, a partir do bairro citado, se o pacote o conhece, ou da posição. Ficam as ruas e
     estradas dessa cidade em que `search.street_cover` dá o mesmo tipo e pelo menos `STREET_COVER` (2/3): todas as
     palavras digitadas estão no nome, e a primeira é a primeira dele. "Avenida Brasil" não é a Avenida Jaime Brasil, nem
     "Rua Geral", a Rua Geraldo Melo. Ordem: o nome inteiro primeiro; a que tem o número da casa; a mais perto do bairro
     citado; a ordem em que vieram. Vale o primeiro pedaço que acha.
   - Sem nada, os mesmos pedaços **sem o tipo e sem o título** (`TITLES`), para a "Avenida Doutor X" que o mapa chama de
     Rua X: só os que têm uma palavra de mais de 3 letras que não está em `NAME_NUMBER_WORDS` ("rua 10" não é a Avenida
     10), e só as ruas de um tipo de `SWAPPED_TYPES` com o nome inteiro na busca.
   - Sem nada, se o texto não começa com o tipo de uma rua, **o lugar** (`cls = 'place'`, menos o município) dessa cidade
     com exatamente esse nome, sem o que se escreve antes dele (`PLACE_TYPES`): "Povoado Terra Nova, s/n".
   - Com `swap` (o item 4 da lista): só o pedaço mais curto, com uma palavra trocada, como abaixo. Se o nome tem uma
     palavra só, ela precisa de `ALONE_LETTERS` (6) letras ou mais, e a troca, de um erro só: "rua nova" não é a Rua Nove.
   - **Com vários pacotes**, cada um procura pela regra dele, com os municípios da base e dos outros pacotes em `cities`.
     A nota de um pacote não se compara com a do outro neste passo: junte um resultado de cada por vez, a começar pelo
     pacote mais perto de quem procura.

   **Perto primeiro** (`search.here_first`, em `_answer`). Com a posição, quando o que se achou, na busca comum ou nas
   formas do item 2, está todo a mais de `NEAR_M` (30 km), e o texto é um endereço (`street_parts` dá algum pedaço),
   procure também **só a rua, na cidade** de quem procura, sem a do fim do texto. O que isso achar vem na frente, e o
   resto continua na lista, sem repetir. "Rua Bahia, 153, Centro" não pode levar à cidade a 200 km que tem um bairro
   Centro no mapa quando a daqui, sem bairro, tem a Rua Bahia. Não faça isso quando o texto já diz a cidade do primeiro
   resultado: acaba com o nome dela (sem um tipo de bairro antes) ou cita um bairro que existe em até `DISTRICT_TOWNS`
   (3) municípios do pacote, o dela entre eles ("av getulio vargas 1151 menino deus" é Porto Alegre, de onde for). Com
   vários pacotes, "o que se achou" é a lista de todos, e a rua é a do pacote da cidade de quem procura.

   **Uma palavra de cada vez.** Troque só uma palavra e mantenha as outras como na primeira tentativa (já corrigidas).
   Para cada palavra só de letras que não está nas tabelas de busca, as candidatas são as do passo 1, menos ela mesma e a
   que já a substituiu, até `one_word_neighbours` (3) por palavra; aqui uma palavra de 3 letras também entra, e só pode
   ganhar uma letra. Num texto com número de casa, não troque por uma palavra de `category`, que sairia do texto:
   "campinas" virava "camping". Junte as de todas as palavras na ordem (menos erros, mais comum, mais perto do começo do
   texto) e pare na primeira busca que acha algo, em `one_word_tries` (12) no máximo. É a busca do passo 8, sem os outros
   passos deste item.

8. **As consultas:** uma `MATCH` por combinação de alternativas (o gerador limita a 16), cada uma só com termos
   separados por espaço, que o FTS junta com AND. **Não use `OR` nem parênteses dentro de uma `MATCH`**: a precedência
   do OR muda entre a sintaxe padrão e a estendida do FTS, e o SQLite do aparelho pode ter qualquer uma das duas.
   Junte as combinações no seu código (ou com `UNION`). Cada termo é prefixo (`avenida*`), menos o número e a letra
   solta, que valem inteiros (`10`, não `10*`, para "rua 10" não trazer "Rua 100"), **exceto na última palavra**,
   que ainda está sendo digitada.

   ```sql
   SELECT i.* FROM item_text JOIN item i ON i.id = item_text.docid WHERE item_text MATCH 'rua* 10 setor* oeste*'
   ```

   **O km de uma rodovia** ("sp 330 km 50", "quilometro 120 da br 060"). Depois de juntar os registros das consultas
   e antes de ordenar, tire os marcos (`kind = 'highway=milestone'`) que não são o pedido. Vale sobre as palavras já
   dobradas e corrigidas (passo 1), todas, antes de tirar as vazias:
   - o **km pedido** é o número logo depois da primeira palavra `km` ou `quilometro` que tem um número em seguida; sem
     essa dupla, a regra não vale (quem digitou "br 060 km" ainda vê os marcos);
   - a **rodovia pedida**, se houver, é a primeira dupla de sigla (`br` ou a sigla de um estado) e número;
   - um marco fica só se o nome dele dobrado ("sp 330 km 50") termina no km pedido e, havendo rodovia pedida, começa
     por essa sigla e esse número. Compare os números como números ("060" é 60).

   Os outros registros não mudam. Sem a regra, o km que o pacote não tem vira outro, mostrado como se fosse o pedido,
   porque as palavras casam soltas e a última pela metade: "sp 323 km 2" traz o km 323 da SP-225, e "sp 251 km 6", o
   km 60. Sem o marco pedido, o certo é não achar nada.

9. **Ordenar**, nesta ordem de critérios:
   1. quantas palavras da busca casam com uma palavra do **nome** (com as alternativas; a categoria conta uma vez,
      pelo `kind` ou pela palavra dela no nome, menos na busca só pela categoria com a posição conhecida). O nome vale
      como vai para o índice (`database.index_text`), com cada número nas duas formas: "rua 25 de marco" casa inteira
      com a Rua Vinte e Cinco de Março.
      As palavras do município citado não contam aqui, a não ser que a busca seja só o nome dele; o número da casa
      também não. Se as palavras do município também estão antes dele ("avenida itapemirim 30 itapemirim"), as
      primeiras são do nome da rua e contam: só a última de cada uma diz a cidade.
      O registro (menos ponto de interesse) que casou a busca **inteira**, com o número, e tem esse número no nome, do
      mesmo jeito, ganha uma palavra a mais, e o número não é uma porta dele: "qng 42" é a QNG 42, e não a QNG 8 no
      42; "praca joao 23" é a Praça João XXIII.
      As palavras do **bairro citado** contam como as do nome, sem contar duas vezes a que está nos dois. A busca cita
      o bairro do registro (`district`) quando traz todas as palavras do nome dele, menos as vazias e o tipo
      (`DISTRICT_FILLERS`), e só ganha com ele quem já casou uma palavra no nome ou o tipo da categoria. Sem isso, "rua
      10 setor oeste" trazia antes a Rua 10 Oeste, do Setor Sul de outra cidade, e "farmacia setor bueno", o próprio
      bairro;
   2. registros do município citado primeiro (ou cujo nome tem as palavras dele: "avenida anapolis" é também a
      Avenida Anápolis de Goiânia; com o nome repetido, "avenida anapolis 30 anapolis", só os do município);
   3. com o número da casa e a posição, e sem um município citado, o que está a até `NEAR_M` (30 km) primeiro: a rua
      daqui, mesmo sem o número, antes da de mesmo nome, noutra cidade, que o tem;
   4. a rua que tem o número da casa na escada;
   5. com categoria, os do tipo dela primeiro;
   6. a **nota** (maior primeiro), uma soma com pesos de notas de 0 a 1, calibrada nas buscas de verdade do gerador
      (os pesos estão no começo de `gerador/sabia/search.py`):
      - `W_FULL` 0,2 × o casamento das palavras da busca, **em ordem**, com o nome (sem as palavras vazias), contando
        as do município citado: 1 o nome é a busca, palavra por palavra inteira; 2/3 o nome começa com ela (ou é ela
        com a última palavra pela metade); 1/3 ela está no meio do nome; 0 o resto. Com categoria, o nome igual às
        outras palavras sem a da categoria também vale 1 ("posto ipiranga" e o posto chamado "Ipiranga"). O nome é
        lido como está escrito e com os números em algarismo (`numerals.in_digits`), e vale a leitura que casa
        melhor, aqui, em `W_NAME` e em `W_COVER`;
      - `W_NAME` 0,4 × o mesmo casamento sem as palavras do município citado;
      - `W_MUNICIPALITY` 0,1 × a fração das palavras do município citado que estão no nome;
      - `W_COVER` 0,2 × a fração das palavras do nome (sem as vazias) que alguma palavra da busca casa (o nome
        comercial comprido vale menos que o do bairro); fora na busca só pela categoria com a posição;
      - `W_RANK` 1,0 × `item.rank` / 255 (pacote sem a coluna: o valor do tipo em `ranks.py`);
      - `W_PLACE` 0,2 × o `rank` do município do registro / 255 (o registro `kind = 'municipality'` dele);
      - com a posição, `W_DISTANCE` 1,5 × (1 − log10(1 + km) / log10(2001)), zero a partir de 2.000 km;
   7. o nome mais curto; o `id` menor.
   Só a categoria com a posição ("posto"): os registros do tipo nos 9 quadrados em volta e, se forem menos que os
   pedidos, nos 25 e nos 81 (até ~20 km).
10. **Rótulo:** nome, o número da casa se houver, bairro e município, sem repetir ("Rua 10, 152, Setor Oeste,
    Goiânia"). Ponto de interesse sem nome (posto sem nome no OpenStreetMap) mostra o tipo ("Posto de combustível").

Com essas regras, as 267 buscas de verdade sem CEP de [`gerador/buscas.json`](../gerador/buscas.json) (nas 27 UFs: em Goiás,
as 50 da medição de antes do gerador, número da casa, erro de digitação e buscas com a posição; 21 do DF; em cada uma
das outras, a capital, uma segunda cidade e uma avenida da capital e, da receita de
[`CONFORMIDADE.md`](CONFORMIDADE.md#casos-levados-às-travas), o nome da capital com um erro de digitação, "posto" perto
da sede, "hospital" com a capital e uma rua da capital com o número da casa) passam todas na geração
2026-11-10-c17dff60, pelo critério das travas: o resultado certo é o primeiro em 263, o segundo em 3 e o quarto em 1,
um MRR (a média de 1/posição do resultado certo) de 0,992. Antes das regras, só 37 das 50 de Goiás traziam o certo em
primeiro. As 31 com CEP ([`CEP.md`](CEP.md)) passam nos bancos da geração 2026-12-08-ce43353d com as tabelas de CEP.
As 112 com número ou erro de digitação
([`CONFORMIDADE.md`](CONFORMIDADE.md#casos-levados-às-travas)) são o primeiro resultado nas gerações 2026-11-10-c17dff60
e 2026-12-08-ce43353d. As 3 de km de rodovia passam em 2026-12-25: as duas de Goiás numa geração de DF e GO, e a de
São Paulo no banco de 2026-12-08 com os marcos. As 24 de endereço inteiro passam nos bancos de 2026-12-08, em que a
busca daquela geração achava 4.

Quem porta a busca para outra linguagem confere o porte com o conjunto de conformidade de cada release (as funções
puras, centenas de buscas nas 27 UFs e o "que rua é esta?", com a saída da referência): [`CONFORMIDADE.md`](CONFORMIDADE.md).

## Que rua é esta?

1. Calcule o quadrado (`cell`) do ponto e os 8 vizinhos (fórmula em [`FORMATO.md`](FORMATO.md)).
2. Leia os pedaços de `street_line` desses 9 quadrados e meça a distância do ponto até cada segmento (num plano local:
   x = lng × 111.320 × cos(lat), y = lat × 111.320, em metros).
3. O pedaço mais perto dá a rua (`street_line.item` → `item`). Mais longe que ~75 m, não há rua (o ponto está fora
   das vias com nome).

Medido em Goiás: acerta a rua de 99% dos pontos tirados do meio de trechos de rua, até 12 m para o lado.

Para o bairro de um ponto: os polígonos de `district` (regra par-ímpar), preferindo `suburb` e `admin_level=10`, depois
`quarter`, `neighbourhood` e `admin_level=9`, e o menor no mesmo nível.

## Mais perto

"Postos perto de mim": `SELECT ... FROM item WHERE kind = 'amenity=fuel' AND cell IN (<os 9 quadrados>)`, ordenado
pela distância. Para um raio maior, aumente a vizinhança de quadrados (5 × 5, 7 × 7).

## Crédito

Os pacotes são base derivada do OpenStreetMap (ODbL 1.0): mostre "© colaboradores do OpenStreetMap" onde os
resultados aparecem. O texto do crédito está em `meta.attribution`.
