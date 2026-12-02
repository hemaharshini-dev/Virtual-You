---
doc_id: alex_resume_v2
doc_type: resume
version: 2
date: 2024-03-01
person: Alex Rivera
---

# Alex Rivera
alex.rivera@email.com | github.com/alexrivera | linkedin.com/in/alexrivera

## Summary
Senior ML engineer with 4 years of experience building recommendation systems, RAG pipelines, and LLM-powered applications. Track record of shipping production ML at scale.

## Experience

### Senior ML Engineer — DataFlow Inc (Jan 2022 – Present)
- Led migration of recommendation engine from collaborative filtering to a two-tower neural model (PyTorch), improving NDCG@10 by 18% and reducing serving latency by 30%.
- Built an internal RAG system over 10k engineering documents using LangChain, ChromaDB, and GPT-4, cutting average ticket resolution time by 25%.
- Mentored 2 junior engineers; introduced weekly ML paper reading sessions.
- Designed evaluation framework for LLM outputs: faithfulness, relevance, and groundedness metrics tracked in CI.

### Data Scientist — Analytix Co (Jun 2020 – Dec 2021)
- Developed a churn prediction model (XGBoost) achieving 0.87 AUC, deployed via Flask REST API.
- Built automated reporting dashboards in Tableau connected to a Redshift warehouse.
- Ran A/B tests on email campaign personalization, lifting click-through rate by 12%.

## Education
B.S. Computer Science, University of Texas at Austin, 2020
Relevant coursework: Machine Learning, Algorithms, Databases, Linear Algebra

## Skills
Python, PyTorch, scikit-learn, SQL, Spark, Kafka, Docker, AWS (S3, EC2, SageMaker), LangChain, ChromaDB, OpenAI API, Groq, Redis, Feast, Git

## Projects

### MovieLens Recommender
Hybrid recommender (matrix factorization + content-based) on MovieLens 1M. Implemented BPR loss for implicit feedback. NDCG@10: 0.41 vs 0.31 baseline.
GitHub: github.com/alexrivera/movielens-rec

### Sentiment Pipeline
End-to-end sentiment analysis: scrape → clean → fine-tune DistilBERT → FastAPI. Processes 10k reviews/hour on a single CPU instance.
GitHub: github.com/alexrivera/sentiment-pipeline

### RAG Document Assistant
Private RAG system over internal engineering docs. Hybrid BM25 + vector retrieval, cross-encoder reranking, citation-grounded answers. Eval suite with recall@k and faithfulness metrics.
GitHub: github.com/alexrivera/rag-doc-assistant
