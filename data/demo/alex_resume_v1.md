---
doc_id: alex_resume_v1
doc_type: resume
version: 1
date: 2023-06-01
person: Alex Rivera
---

# Alex Rivera
alex.rivera@email.com | github.com/alexrivera | linkedin.com/in/alexrivera

## Summary
Machine learning engineer with 3 years of experience building recommendation systems and data pipelines. Passionate about turning research into production systems.

## Experience

### ML Engineer — DataFlow Inc (Jan 2022 – Present)
- Built a real-time product recommendation engine using collaborative filtering and content-based signals, serving 2M users with p99 latency under 80ms.
- Designed and maintained an ETL pipeline ingesting 500GB/day of clickstream data using Apache Kafka and Spark.
- Reduced model retraining time by 40% by migrating from batch jobs to an online learning setup.
- Collaborated with the data platform team to migrate feature store from Redis to Feast.

### Data Scientist — Analytix Co (Jun 2020 – Dec 2021)
- Developed a churn prediction model (XGBoost) achieving 0.87 AUC, deployed via Flask REST API.
- Built automated reporting dashboards in Tableau connected to a Redshift warehouse.
- Ran A/B tests on email campaign personalization, lifting click-through rate by 12%.

## Education
B.S. Computer Science, University of Texas at Austin, 2020
Relevant coursework: Machine Learning, Algorithms, Databases, Linear Algebra

## Skills
Python, PyTorch, scikit-learn, SQL, Spark, Kafka, Docker, AWS (S3, EC2, SageMaker), Redis, Feast, Tableau, Git

## Projects

### MovieLens Recommender
Built a hybrid recommender (matrix factorization + content-based) on the MovieLens 1M dataset. Implemented BPR loss for implicit feedback. Achieved NDCG@10 of 0.41 vs 0.31 baseline.
GitHub: github.com/alexrivera/movielens-rec

### Sentiment Pipeline
End-to-end sentiment analysis pipeline: scrape → clean → fine-tune DistilBERT → serve via FastAPI. Processes 10k reviews/hour on a single CPU instance.
GitHub: github.com/alexrivera/sentiment-pipeline
