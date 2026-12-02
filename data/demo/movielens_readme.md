---
doc_id: movielens_readme
doc_type: readme
version: 1
date: 2023-09-15
person: Alex Rivera
---

# MovieLens Recommender

A hybrid recommendation system built on the MovieLens 1M dataset combining matrix factorization with content-based signals.

## Motivation
Pure collaborative filtering struggles with the cold-start problem and ignores item content. This project explores how combining implicit feedback signals with genre/tag embeddings improves ranking quality.

## Approach

### Data
- MovieLens 1M: 1 million ratings from 6000 users on 4000 movies
- Implicit feedback: ratings ≥ 4 treated as positive interactions
- Item features: genre one-hot vectors + TF-IDF on movie tags

### Model
- Matrix factorization backbone trained with BPR (Bayesian Personalised Ranking) loss
- Item embeddings concatenated with content features before the final scoring layer
- Trained with PyTorch, Adam optimizer, embedding dim 64, batch size 1024

### Retrieval
- Approximate nearest neighbour search using FAISS (IndexFlatIP) for candidate generation
- Top-100 candidates re-ranked by the full model score

### Evaluation
- Offline: NDCG@10, Recall@20, MRR
- Results: NDCG@10 = 0.41 (vs 0.31 pure MF baseline), Recall@20 = 0.58
- Ablation: content features alone give 0.29 NDCG@10; hybrid beats both components

## Stack
- Python 3.11, PyTorch 2.1, FAISS, pandas, numpy
- Training: single GPU (RTX 3060), ~20 min per run
- Serving: FastAPI endpoint, model loaded once at startup, p99 latency 12ms

## Lessons Learned
- BPR loss significantly outperforms MSE on implicit feedback data
- Content features help most for new items with few ratings (cold-start)
- FAISS ANN retrieval is fast enough that reranking the top-100 adds negligible latency
- Hyperparameter sensitivity: embedding dim matters more than learning rate

## Running Locally
```bash
pip install -r requirements.txt
python train.py --epochs 20 --dim 64
python evaluate.py --split test
uvicorn serve:app --reload
```

## Future Work
- Two-tower model with user history encoder
- Online learning with streaming ratings
- Diversity-aware reranking to reduce popularity bias
