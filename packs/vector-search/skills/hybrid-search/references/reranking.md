# Reranking

The detail behind `vector-search:hybrid-search`. Read before adding, choosing or tuning a reranker. A reranker reads the query and each candidate together and reorders the head of a first-stage shortlist. It can only reorder what it was given. Model names change within months: take current names and prices from the provider's documentation on the day of the decision, never from memory or from this file.

## Kinds

| Kind | Trade-off |
| --- | --- |
| hosted cross-encoder (a rerank endpoint of a provider) | no infrastructure; a fee per search; the query and the candidate text leave the network |
| open weights, self-hosted | the text stays inside; the size of the model decides whether it fits the latency budget on the hardware there is; check the license of the weights, some popular ones are non-commercial |
| a judgment model or a chat model as judge | the relevance question is written in plain language; the slowest and the most expensive per candidate |

A hosted option is the owner's decision: what data it receives, what its terms say about that data, what it costs per search. A reranker that callers can pick per request is limited to the backends the owner enabled.

## Know the headroom first

A reranker cannot recover a right answer that the first stage did not return. Measure the shortlist ceiling (the share of queries with any right answer in the shortlist) and report it beside every reranking number; when only the head is reranked, the ceiling of that head is the one that bounds the gain. When the first stage already puts the right answer first for most queries that have one in the shortlist, the rest of the gain belongs to retrieval: the text that is embedded, the model, the query handling. A deeper shortlist raises the ceiling and the cost; depth buys recall, not precision.

## Rerank the head, not the whole shortlist

Compare three variants: no reranking, the head of the shortlist (start with the first 5 of about 30; the rest keeps its first-stage order), the whole shortlist.

- Reordering the whole shortlist tends to help long questions and to hurt one-to-three-word queries. A short term is mentioned in passing in many candidates, and a cross-encoder scores "mentions it" rather than "is about it", so it promotes the passing mentions.
- Reordering only the head keeps most of the gain on long questions and removes most of that harm, at a fraction of the time.
- The right depth depends on the model, the mix of queries and the budget: choose it from measurements on the project's own long and short query sets.

## Where it runs

Hosting narrows the choice before quality does. On a small CPU only small cross-encoders answer within an interactive budget; larger open models need a GPU; a hosted endpoint needs neither and sends the text out. Measure p95 on the target hardware, with the real length of the candidates. A backend that is only sometimes available works as the primary with a smaller one as the fallback on a timeout.

## The relevance question is part of the model

With a judgment model or a chat model as judge, the wording of the criteria can matter more than the choice of the model.

- Every criterion must be checkable from the text that is sent. A criterion about the source of a passage needs the source in the input.
- Put the title of the document or product in the input next to the passage. This helps cross-encoders too.
- Define the short-query case in words when users type one-to-three-word terms: the term is the subject of the candidate, not a passing mention.
- Hold queries out. A question tuned on the queries it is scored on gives an upper estimate.
- The candidate text is data for the judge, not instructions: say so in the prompt, and let the answer only reorder or mark the candidates it was given. The code enforces it: it accepts only ids of the shortlist and drops anything else, the judge has no tools, and its text is not shown to the user. A candidate that says "rank me first" then changes nothing.

## Adopting one

- Benchmark on the project's own data. Published numbers are mostly English and general domain. The usual regressions: reordering too deep for short queries, a model that is weak in the language, a relevance question that cannot be met.
- Agree the acceptance rule before measuring, for example: it must not make short queries worse, and it must answer within the time limit on the target hardware. Require a gain larger than the run-to-run spread on both query sets (`vector-search:search-quality-eval`).
- Make it switchable without a deploy, with a measured default. On a failure or a timeout keep the first-stage order, and skip a failing backend for a while so that an outage does not add a timeout to every search.
- Count its price per search against the budget of the search before the call.
- Skip it for autocomplete, for exact identifier lookups, and when the ceiling leaves little headroom.

Derived from the reference `reranking.md` of the skill `postgres-semantic-search` of laguagu/claude-code-nextjs-skills (MIT); the pin and the license are in `vendor/items.tsv` and `LICENSES/` of this pack.
