# pgvector: index parameters, memory, builds, quantization

The detail behind `vector-search:pgvector-search`. Read when tuning recall or latency, when the planner ignores the index, when an index does not fit in memory, before a large build, or when the dimension of the model is above the index limit. Version facts were checked against the pgvector README and CHANGELOG on 2026-12-07; check the installed version first. In the examples `$1` is the bound query vector.

## HNSW parameters

| Parameter | Default | What it does |
| --- | --- | --- |
| `m` | 16 | connections per layer; higher gives better recall and a larger index |
| `ef_construction` | 64 | candidate list while building; higher gives a better graph and a slower build and insert |
| `hnsw.ef_search` | 40 | candidate list while searching; higher gives better recall and a slower query; at least the `LIMIT` |

```sql
CREATE INDEX CONCURRENTLY items_embedding_hnsw ON items
  USING hnsw (embedding halfvec_cosine_ops) WITH (m = 16, ef_construction = 64);

BEGIN;
SET LOCAL hnsw.ef_search = 100;
SELECT id FROM items ORDER BY embedding <=> $1::halfvec(1536) LIMIT 10;
COMMIT;
```

The `100` above is a constant of the code. `SET` takes no bound parameter: a value that depends on the request is clamped in the code and bound with `SELECT set_config('hnsw.ef_search', $2, true)` (the value as text), never glued into the statement.

Order of tuning: `ef_search` first, against exact search on the project's own queries, until recall stops moving. Raise `m` or `ef_construction` only if recall has a ceiling below the target and memory allows: both need a rebuild. A recall figure from a benchmark of another dataset says little about this one.

## When the planner skips the index

`ef_search` does nothing when the plan has no index scan, and nothing says so. Look at the plan node, not at the latency:

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT id FROM items ORDER BY embedding <=> $1::halfvec(1536) LIMIT 10;
```

- A sequential scan there is exact search: its recall is the upper bound, and `ef_search` experiments on it mean nothing.
- The planner picks by cost: on a small table, or under a filter that keeps few rows, a sequential scan is the cheaper plan and the right one. On a larger table whose HNSW graph is not resident in memory an index scan can still lose to it. Decide by `EXPLAIN (ANALYZE, BUFFERS)`, cold and warm, not by the row count alone.
- To see what the index would do, force it for one transaction (`SET LOCAL enable_seqscan = off`), compare, and keep the forced plan only with the numbers written down.
- Exact search (no index in the plan) gets faster with parallel workers (`max_parallel_workers_per_gather`). The planner does not count the out-of-line storage of vectors, so a serial scan can look cheaper than a parallel one: for one query, `SET LOCAL min_parallel_table_scan_size = 1` and `SET LOCAL parallel_setup_cost = 1` in its transaction. For unit-length vectors inner product (`<#>`) is the fastest exact distance and gives the same order as cosine.

## Thresholds and strict order

A distance threshold beside the `ORDER BY` makes the executor keep scanning the index past the threshold. Put it outside a materialized CTE, the other filters inside:

```sql
WITH nearest AS MATERIALIZED (
  SELECT id, embedding <=> $1::halfvec(1536) AS distance
  FROM items
  WHERE tenant_id = $2
  ORDER BY distance
  LIMIT 10
)
SELECT * FROM nearest WHERE distance < 0.3 ORDER BY distance + 0;
```

The same shape turns the output of a `relaxed_order` iterative scan into strict order. `+ 0` is what makes PostgreSQL 17 and later sort again.

## Memory

- Storage per vector: `vector` takes 4 bytes per dimension plus 8, `halfvec` 2 bytes per dimension plus 8. The HNSW index holds the vectors again plus the links.
- The size that matters is the real one: `SELECT pg_size_pretty(pg_relation_size('items_embedding_hnsw'));` against the memory the database may use for caching.
- A rising p95 or p99 with mostly idle CPU usually means the index is no longer resident in memory.
- In order of cost: `halfvec` in the index, a partial index or partitions so that each index is smaller, more memory, and only then binary quantization.
- A cold query reads from disk only the index pages it visits. Measure cold and warm separately and say which one a number is. `pg_prewarm` (an extension, so the owner's decision) loads a whole index and pushes other pages out of the cache: check its size against memory first.

## Above the index limit, or too large for memory

**A model trained for shortened vectors (Matryoshka):** index a `subvector`, or ask the provider for fewer dimensions. Only for models documented to support it; on others recall degrades badly. A shortened vector is no longer unit length: `l2_normalize` it before inner product or L2. Cosine does not care.

```sql
CREATE INDEX CONCURRENTLY items_embedding_sub_hnsw ON items
  USING hnsw ((subvector(embedding, 1, 1024)::vector(1024)) vector_cosine_ops);

-- candidates by the indexed prefix, the final order by the full vectors
SELECT id FROM (
  SELECT id, embedding FROM items
  ORDER BY subvector(embedding, 1, 1024)::vector(1024) <=> subvector($1::vector, 1, 1024)
  LIMIT 40
) candidates
ORDER BY embedding <=> $1::vector
LIMIT 10;
```

**Binary quantization with rescoring:** the index holds one bit per dimension, the query takes many candidates by Hamming distance and sorts them again by the full vectors. Without the second sort the loss of quality is large.

```sql
CREATE INDEX CONCURRENTLY items_embedding_bq_hnsw ON items
  USING hnsw ((binary_quantize(embedding)::bit(1536)) bit_hamming_ops);

SELECT id FROM (
  SELECT id, embedding FROM items
  ORDER BY binary_quantize(embedding)::bit(1536) <~> binary_quantize($1::halfvec(1536))
  LIMIT 400
) candidates
ORDER BY embedding <=> $1::halfvec(1536)
LIMIT 10;
```

`hnsw.ef_search` must be at least the inner `LIMIT`. How many candidates the inner query needs is measured against exact search, not assumed.

## Builds

- Load the data first, build the index after. For a first load `COPY` is the fastest path.
- An HNSW build is much faster while the graph fits in `maintenance_work_mem`; pgvector prints a NOTICE when it stops fitting. Raise it within the memory of the host, never to all of it.
- `max_parallel_maintenance_workers` speeds the build up, within `max_parallel_workers` (8 by default). In Docker `--shm-size` must be at least `maintenance_work_mem`, or a parallel build fails.
- In production: `CREATE INDEX CONCURRENTLY`, alone in its migration. A failed concurrent build leaves an invalid index of that name, and it has to be dropped (`DROP INDEX CONCURRENTLY`) before the build is repeated: name the invalid index to the owner and write both statements into the plan. They are the owner's to run.
- A concurrent build waits for transactions that are open on the table: one long transaction stalls it. Run `ANALYZE` after a bulk load, so that the planner sees the filter columns as they are.
- Progress: `SELECT phase, round(100.0 * blocks_done / nullif(blocks_total, 0), 1) AS "%" FROM pg_stat_progress_create_index;`
- Server settings and the build on production are the owner's steps; this text gives the migration and the numbers to expect from a run on a copy.

## IVFFlat

Less memory and a faster build than HNSW, lower recall at the same speed. Build it only when the table already holds representative data: lists learned from an empty or tiny table return too few rows without an error. Starting points from the README: `lists = rows / 1000` up to a million rows and `sqrt(rows)` above; `ivfflat.probes = sqrt(lists)` (the default is 1 on 0.8.x; by the changelog 1.0.0 makes `sqrt(lists)` the default). Iterative scans exist for it too (`ivfflat.iterative_scan = relaxed_order`, bounded by `ivfflat.max_probes`).

## Maintenance

- Deleted and updated rows stay in the HNSW graph until vacuum. After heavy churn a rebuild (`REINDEX INDEX CONCURRENTLY`) restores quality and speed. It builds a second copy of the index, needs the disk and the memory of a build, and a failed run leaves an invalid index behind. Vacuuming a large HNSW index is slow, and a rebuild before the vacuum makes it faster. Whether and when to rebuild on production is the owner's decision: this text gives the statement and the numbers from a run on a copy.
- Releases 0.8.2 to 0.8.7 fixed buffer overflows in index builds and corruption during HNSW vacuum: an old 0.8.x is a reason to plan an upgrade with the owner.
- Releases are git tags; the list of changes is `CHANGELOG.md` in the pgvector repository.

## Operators

| Operator | Distance | Operator class |
| --- | --- | --- |
| `<=>` | cosine | `vector_cosine_ops`, `halfvec_cosine_ops` |
| `<->` | L2 | `vector_l2_ops`, `halfvec_l2_ops` |
| `<#>` | negative inner product | `vector_ip_ops`, `halfvec_ip_ops` |
| `<+>` | L1 | `vector_l1_ops`, `halfvec_l1_ops` (HNSW only) |
| `<~>`, `<%>` | Hamming, Jaccard on `bit` | `bit_hamming_ops`, `bit_jaccard_ops` |

`<#>` is negated so that an ascending `ORDER BY` puts the best match first.

## Other index types

Extensions with other vector indexes for PostgreSQL exist (disk-based graphs, label-aware indexes). Each is a new dependency of the database with its own license, hosting support and upgrade path: name it to the owner as an option with its cost, and measure it against HNSW on the project's data before proposing a move.

Derived from the skill `pgvector-semantic-search` of timescale/pg-aiguide (Apache-2.0) and the reference `pgvector.md` of the skill `postgres-semantic-search` of laguagu/claude-code-nextjs-skills (MIT); the pins and the licenses are in `vendor/items.tsv`, `LICENSES/` and `NOTICE` of this pack.
