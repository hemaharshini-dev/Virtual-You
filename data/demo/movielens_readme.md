---
doc_id: movielens_readme
doc_type: project
version: 2
date: "2025-11"
person: Alex Rivera
---

# MovieLens Recommender Project

This synthetic project note describes Alex Rivera's MovieLens 100K recommender work. The first iteration used matrix factorization. The later iteration retrieves candidates with a two-tower model, then reranks them with a learning-to-rank model.

The updated version reports NDCG@10 of 0.76, compared with 0.62 in the baseline. Other evaluation measures include Precision@10, Recall@10, and Mean Reciprocal Rank (MRR). Experiments used a held-out split of MovieLens 100K and were served as a Python API with FastAPI. The prototype used Docker for packaging and PostgreSQL for recommendation metadata.

