# Exemplos

## Baixar um estado e buscar (Python, só a biblioteca padrão)

```
curl -sSO https://raw.githubusercontent.com/Murkiriel/sabia/main/exemplos/buscar.py
python3 buscar.py SE "rodoviaria aracaju"
```

O programa lê o `catalogo.json`, baixa o pacote de Sergipe (3,7 MB), confere o `sha256`, descompacta e busca. Saída
com a geração 2026-12-08-ce43353d, em 2027-01-02 (os três primeiros resultados):

```
Rodoviária de Aracaju  [amenity=bus_station]  Aracaju  -10.91661,-37.08863
QUIOSQUE RODOVIARIA ARACAJU  [amenity=fast_food]  Aracaju  -10.91826,-37.08635
Rodoviária Praça João XXIII  [amenity=bus_station]  Aracaju  -10.90841,-37.05207
```

É o começo de um leitor, não a busca completa: não corrige erro de digitação, não posiciona o número da casa, não busca
por CEP nem ordena como a busca de referência. As regras todas estão em [`../docs/CONSUMO.md`](../docs/CONSUMO.md).

## O mesmo no Android (Kotlin)

Trecho para copiar, **não compilado aqui**. O banco é lido pelo SQLite do próprio Android; para descompactar é preciso
uma biblioteca de zstd (por exemplo, `com.github.luben:zstd-jni`).

```kotlin
fun install(packed: File, database: File) {
    ZstdInputStream(packed.inputStream()).use { source -> database.outputStream().use { source.copyTo(it) } }
}

// O mesmo dobrar do gerador: sem acento, minúsculo, pontuação vira espaço.
fun fold(text: String): List<String> =
    Normalizer.normalize(text.lowercase(), Normalizer.Form.NFKD)
        .replace(Regex("\\p{M}"), "")
        .split(Regex("[^\\p{L}\\p{N}]+"))
        .filter { it.isNotEmpty() }

fun search(database: File, text: String): List<String> {
    val terms = fold(text).filter { it !in setOf("de", "da", "do", "das", "dos", "e") }
        .joinToString(" ") { word -> if (word.all(Char::isDigit)) word else "$word*" }
    SQLiteDatabase.openDatabase(database.path, null, SQLiteDatabase.OPEN_READONLY).use { db ->
        db.rawQuery(
            "SELECT i.name, m.name, i.lat, i.lng FROM item_text JOIN item i ON i.id = item_text.docid " +
                "JOIN municipality m ON m.id = i.municipality WHERE item_text MATCH ? " +
                "ORDER BY i.rank DESC LIMIT 5",
            arrayOf(terms),
        ).use { row ->
            return generateSequence { if (row.moveToNext()) row else null }
                .map { "${it.getString(0)}, ${it.getString(1)}: ${it.getInt(2) / 1e5}, ${it.getInt(3) / 1e5}" }
                .toList()
        }
    }
}
```

Antes de usar um pacote, confira `SELECT value FROM meta WHERE key = 'format_version'` e recuse uma versão maior que a
que o seu código conhece. Para um porte completo da busca, há o conjunto de casos de
[`../docs/CONFORMIDADE.md`](../docs/CONFORMIDADE.md).
