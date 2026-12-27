# Portfolio and interview guide

## Project title

Sentinel AI — Experimental Network Flow Classification & MLOps Platform

## CV bullets (English)

- Developed a Dockerized network-flow analytics system with Django REST,
  React, MySQL, Redis and Celery, including JWT role-based access and SSE.
- Built reproducible CPU-only Random Forest and XGBoost pipelines on
  CSE-CIC-IDS2018 with grouped data splitting, validation-based thresholds,
  and separately evaluated unseen-day and novel-flow generalization.
- Implemented versioned, checksum-verified model artifacts, controlled
  retraining, batch inference monitoring and streaming replay; verified
  aggregate reproducibility across an observed 1,000-flow workload.
- Added 69 backend tests and four JavaScript SSE tests, with Docker-based CI
  and a production-built local preview. Mention successful GitHub CI only
  once an actual workflow run has passed.

## CV bullets (French)

- Développé une plateforme expérimentale d'analyse de flux réseau avec
  Django REST, React, MySQL, Redis et Celery : authentification JWT,
  contrôle d'accès par rôle et actualisation temps réel via SSE.
- Conçu des pipelines ML reproductibles (Random Forest, XGBoost) sur
  CSE-CIC-IDS2018 avec séparation par groupes, sélection du seuil sur
  validation et évaluation sur des flux non vus.
- Implémenté le versionnement des modèles, l'intégrité SHA-256, le
  réentraînement contrôlé et l'inférence par lots et par rejeu de flux.

## Demonstration plan (2–3 minutes)

1. Show the live dashboard, explicitly saying the alert feed is synthetic.
2. Open ML analysis, upload an authorized sample CSV and show predictions.
3. Display the model registry and the gap between development and novel
   results. Explain why the candidate was deliberately not approved.
4. Show controlled retraining history with the same model pinned for inference.
5. Replay 1,000 recorded flow records in 100-flow chunks and explain the
   observed aggregate parity.
6. Show test/CI evidence, source architecture, README and model card.

For GitHub, capture sanitized screenshots of your actual system, using a demo
operator name without private details. Do not publish secrets, real network
identifiers, private user data, raw traffic, or the model binary. No fake
screenshots or simulated CI badges.

## Interview questions

- Why did you pick Random Forest and XGBoost before deep learning?
- What does grouped splitting prevent, and which leakage risks remain?
- Why does a 99.30% development F1 coexist with 0.55% novel-flow F1?
- Why is accuracy insufficient for an imbalanced security classification task?
- How is a queued model pinned by version and checksum?
- What happens to Celery tasks and SSE when a worker or Redis disconnects?
- Why do you reject automatic promotion, and how would you validate a candidate?
- What would need to change before external deployment?

The most important answer: the project demonstrates engineering and scientific
judgment, not operational detection performance. Explain the negative result
and the next independent validation plan honestly.
