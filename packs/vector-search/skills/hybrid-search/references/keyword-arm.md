# The keyword arm in PostgreSQL

The detail behind `vector-search:hybrid-search`. Read when building or debugging the keyword arm, when full-text search returns nothing for words that are visibly there, or when the text is not English. Every failure below returns zero rows or plausible rows, never an error. In the examples `$1`, `$2` are bound parameters.

## Long questions match nothing

`plainto_tsquery` and `websearch_to_tsquery` both AND every bare term. A question with nine content words matches only rows that hold all nine stems, which on real prose is none, and the keyword arm adds nothing to the fusion. English hides this because its stop words drop out; in a language whose questions are mostly content words it happens constantly.

For plain input: parse (stemming and stop words stay), rewrite AND to OR, and let `ts_rank_cd` put the rows that match more of the terms first:

```sql
SELECT d.id
FROM documents d
CROSS JOIN LATERAL (
  SELECT replace(plainto_tsquery('english', $1)::text, ' & ', ' | ')::tsquery AS tsq
) q
WHERE numnode(q.tsq) > 0 AND d.tsv @@ q.tsq
ORDER BY ts_rank_cd(d.tsv, q.tsq) DESC, d.id
LIMIT 50;
```

The OR form ranks every row that holds any of the terms: `ts_rank_cd` is computed for each of them before the `LIMIT` applies. On a large table cap the number of terms (the cap on input of `vector-search:hybrid-search`), measure a long question with `EXPLAIN (ANALYZE, BUFFERS)` on a copy of production size, and give the arm a statement timeout.

If the interface lets the user write quotes, `OR` or `-term`, keep `websearch_to_tsquery` unchanged: the same rewrite turns `foo -bar` into `foo | !bar`, which matches almost everything.

## The index must match the query

- A stored generated column with a GIN index is the usual form: `tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(title, '') || ' ' || coalesce(content, ''))) STORED`, then `CREATE INDEX ... USING gin (tsv)`. On a filled table a stored generated column rewrites the table under an exclusive lock, and the GIN index is built `CONCURRENTLY` in a migration of its own: both are the owner's steps on production.
- An expression index serves only the exact expression, the configuration included: an index on `to_tsvector('simple', content)` is not used by a query that says `'english'`.
- `to_tsvector` computed per row inside the query uses no index at all. Fine on a small table, a full scan on a large one.

## Language configurations and accents

- List what the server has: `SELECT cfgname FROM pg_ts_config;`. A language with no configuration of its own has no stemmer: use `'simple'` with prefix or trigram matching, or a dictionary installed on the server (the owner's step). Stock PostgreSQL has no Ukrainian stemmer (the source tree of version 18, checked 2026-12-07).
- Mixed or unknown languages: `'simple'` plus prefix or trigram matching. A per-row language works in a generated column only when the column has the type `regconfig`; casting a text column to it is not immutable and is refused.
- Fold accents only where they are decorative, and do it inside a text search configuration so that the index and the query agree. In languages where the marked letters are letters of their own (Finnish, Swedish, German, Turkish, Hungarian and others) blanket folding merges different words. Handle typing without the marks with a trigram fallback instead.
- Zero-width characters from exports (U+200B, U+FEFF) are not whitespace for PostgreSQL: a token glued to one skips stemming and never matches. Strip them at ingest and from queries; keep U+200C and U+200D where the script uses them.

## A dead keyword arm

A stored generated tsvector column can become a plain column when an ORM writes a migration without the expression. Every row then holds NULL, the keyword arm matches nothing, and hybrid search is vector search. Results still come back, so it can go unnoticed for months.

```sql
-- attgenerated: 's' stored, 'v' virtual (PostgreSQL 18, the default without STORED, cannot be indexed), '' plain
SELECT a.attrelid::regclass, a.attname, a.attgenerated
FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid
WHERE a.attname = 'tsv' AND NOT a.attisdropped AND c.relkind IN ('r', 'p');

SELECT count(*) AS total, count(tsv) AS populated FROM documents;
```

From the application side: compare keyword-only, hybrid and vector-only results for a literal term. Identical hybrid and vector lists are a symptom, not a proof: weak weights or overlapping candidates give them too.

## Inflected languages: prefix matching

With `'simple'`, prefix terms (`word:*`) match suffixed forms of the typed word. Rules that keep such a query from returning nothing:

- OR the terms. One term that misses an inflected form (a stem change) would sink an AND of all of them; `ts_rank_cd` still puts rows with more matches first.
- A hyphenated token becomes a phrase in `to_tsquery` and does not match its inflected forms: expand it into an OR of the compound and its parts, leaving out parts under three characters.
- Keep only letters and digits of each token of raw input (an allowlist, so that no tsquery operator or punctuation can raise a syntax error), build the `word:*` string in the code and pass it to `to_tsquery` as one bound parameter. A configuration name that depends on the request is chosen from a fixed list in the code.
- A prefix reaches suffixed forms of the typed word, never the base form of an inflected query. Where queries arrive inflected, add a stemmed arm if the language has a stemmer.

Morphology helps a keyword arm on its own more than it helps the fused result: embeddings already absorb much of the inflection. Measure the fused result before paying for a stemmer, a lemmatizer or compound splitting; compound splitting in particular floods the arm with matches.

## Trigrams, typos and partial words

- `%` compares whole strings: a short query against a long text scores far below the default threshold. `<%` (`word_similarity`) compares with the best-matching words; use it for short queries and prefixes. The short query is the left operand: `WHERE $1 <% d.content ORDER BY word_similarity($1, d.content) DESC, d.id LIMIT 50`. With the operands swapped the test means something else and returns wrong rows without an error. The thresholds are settings: `pg_trgm.similarity_threshold` (0.3 by default) for `%`, `pg_trgm.word_similarity_threshold` (0.6) for `<%`.
- A trigram GIN index (`gin_trgm_ops`) serves `%`, `<%`, `LIKE` and `ILIKE`, with parameters too. GiST (`gist_trgm_ops`) adds nearest-neighbour ordering by `<->`.
- Escape `%`, `_` and `\` in user input before building a `LIKE` pattern, and pass the pattern as a bound parameter (`LIKE $1 ESCAPE '\'`), never as text glued into the SQL.

## Fusion in one statement

Both arms and reciprocal rank fusion in SQL. Each arm is limited first and numbered after; either input may be absent. Where rows have an owner, a tenant or a visibility, the same access condition goes into the inner `WHERE` of both arms, before the `LIMIT`: filtering the fused list afterwards is not access control.

```sql
WITH vector_arm AS (
  SELECT t.id, row_number() OVER (ORDER BY t.distance, t.id) AS rnk
  FROM (
    SELECT d.id, d.embedding <=> $1::halfvec(1536) AS distance
    FROM documents d
    ORDER BY distance
    LIMIT 50
  ) t
),
keyword_arm AS (
  SELECT t.id, row_number() OVER (ORDER BY t.score DESC, t.id) AS rnk
  FROM (
    SELECT d.id, ts_rank_cd(d.tsv, q.tsq) AS score
    FROM documents d
    CROSS JOIN LATERAL (
      SELECT replace(plainto_tsquery('english', $2)::text, ' & ', ' | ')::tsquery AS tsq
    ) q
    WHERE numnode(q.tsq) > 0 AND d.tsv @@ q.tsq
    ORDER BY score DESC, d.id
    LIMIT 50
  ) t
)
SELECT coalesce(v.id, k.id) AS id,
       coalesce(1.0 / (60 + v.rnk), 0) + coalesce(1.0 / (60 + k.rnk), 0) AS score
FROM vector_arm v
FULL OUTER JOIN keyword_arm k ON k.id = v.id
ORDER BY score DESC, id
LIMIT 10;
```

The inner sort of the vector arm stays the bare distance (a second key there can cost the index); the tie-break by id is in the window over the 50 rows. `hnsw.ef_search` must be at least the candidate count of the vector arm (`SET LOCAL` in the same transaction; a value that depends on the request is bound through `set_config`, see `vector-search:pgvector-search`), or the default silently trims the arm. Table and column names, the dimension and the configuration are the project's own; the statement is a shape to adapt in a migration or a query of the repo, and nothing here creates or drops objects.

## BM25 extensions

PostgreSQL's `ts_rank` is not BM25. True BM25 ranking comes with extensions, and each is a decision for the owner:

- maturity: check what the extension's own documentation says about production use and which PostgreSQL versions it supports, on the day of the decision;
- license: an extension under a copyleft license is a different commitment from one under a permissive license;
- hosting: managed PostgreSQL services differ in which extensions they offer, and that list changes;
- upkeep: its index is rebuilt when fields or tokenizers change, and its query syntax moves between releases, so syntax is taken from its current documentation, never from memory.

Plain full-text search with the fixes above is often enough. Propose an extension only with a measurement that shows what it adds on the project's own queries.

Derived from the reference `keyword-search.md` and the files `scripts/hybrid_search_fts.sql` and `scripts/prefix_tsquery.sql` of the skill `postgres-semantic-search` of laguagu/claude-code-nextjs-skills (MIT), and from the skill `postgres-hybrid-text-search` of timescale/pg-aiguide (Apache-2.0); the pins and the licenses are in `vendor/items.tsv`, `LICENSES/` and `NOTICE` of this pack.
