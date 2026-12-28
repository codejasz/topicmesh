# ADR 0001: Embedding model

- **Status:** draft. Only the benchmark section is written; the model comparison follows in T5.
- **Date:** 2026-12-28

## Public benchmark task

The domain golden set is small, so its confidence intervals are wide. One public Polish task backs the model and configuration choices in T4–T6.

**Choice: SciFact-PL from BEIR-PL**, test split: 5,183 documents and 300 queries with 339 relevance judgements. The download is 3.2 MB. It is a scientific claim-verification task machine-translated from English with Google Translate, so it differs from the target domain in topic, style and naturalness of the Polish.

| Part | Source, pinned revision |
|---|---|
| Corpus, queries | [clarin-knext/scifact-pl](https://huggingface.co/datasets/clarin-knext/scifact-pl) at `47932a35` |
| Judgements | [clarin-knext/scifact-pl-qrels](https://huggingface.co/datasets/clarin-knext/scifact-pl-qrels) at `30f53065` |

### Licence

Checked at the source on 2026-12-28.

| Part | Licence | Stated in |
|---|---|---|
| Original claims and annotations | CC BY 4.0 | [SciFact LICENSE.md](https://github.com/allenai/scifact/blob/master/LICENSE.md) |
| Original abstracts | ODC-By 1.0 | the same file |
| Polish judgements | CC BY-SA 4.0 | dataset card |
| **Polish corpus and queries** | **not stated** | neither the dataset card nor the [paper](https://arxiv.org/abs/2305.19840) names one |

The original licences permit use and adaptation with attribution. The translators published the Polish text as a public benchmark, but did not attach a licence to it. This is a gap, not a permission. Using the task despite it is a proposal until the maintainer accepts it in the pull request.

Consequences:

- The data is downloaded on demand to an ignored directory, used only to compute metrics, and never committed or redistributed. The files are checked against pinned SHA-256 sums.
- Only aggregate metrics are published, with attribution to SciFact and BEIR-PL.
- If the authors state a licence that forbids this use, the task is replaced.

Other BEIR-PL tasks that were checked do not close the gap: NFCorpus-PL, ArguAna-PL and FiQA-PL also state no licence on their cards, and the original licences of NFCorpus and ArguAna could not be verified.

### Reference run

`uv run python -m evals.run --suite benchmark`, term-overlap ranker, N = 300, mean with 95% bootstrap CI:

| recall@1 | recall@3 | recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|
| 0.34 [0.29, 0.39] | 0.43 [0.37, 0.48] | 0.46 [0.41, 0.52] | 0.41 [0.36, 0.46] | 0.41 [0.36, 0.46] |

This is a floor to check the harness, not a lexical baseline: the ranker has no stemming and no term weights.
