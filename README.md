# E-Commerce Sales Analytics Dashboard

End-to-end analytics project: synthetic data generation → PostgreSQL → Python/ML → Power BI.

## Stack
`Python` · `PostgreSQL` · `Power BI` · `pandas` · `scikit-learn`

## Project Structure
```
ecommerce_analytics/
├── scripts/
│   ├── 01_generate_data.py     # Generates 2M+ rows of synthetic transactions
│   ├── 02_etl_load.py          # Loads CSVs into PostgreSQL via COPY
│   └── 03_rfm_segmentation.py  # RFM scoring + K-Means clustering
├── sql/
│   └── analytics_queries.sql   # Views for all dashboard pages
├── notebooks/
│   └── eda_analysis.ipynb      # Full EDA with charts
├── data/                       # Generated CSV files (git-ignored)
├── POWERBI_GUIDE.md            # DAX measures + dashboard setup
└── requirements.txt
```

## Quickstart

```bash
pip install -r requirements.txt

# 1. Generate data (~2M rows)
python scripts/01_generate_data.py

# 2. Load into PostgreSQL
DB_NAME=ecommerce DB_USER=postgres DB_PASS=secret python scripts/02_etl_load.py

# 3. RFM segmentation
python scripts/03_rfm_segmentation.py

# 4. Open notebook
jupyter notebook notebooks/eda_analysis.ipynb
```

## Key Features
- **2M+ synthetic transactions** across 50K customers, 2K products, 4 years
- **10 SQL analytical views**: cohort retention, basket stats, category trends, RFM
- **RFM segmentation** with K-Means (optimal k via silhouette score)
- **Power BI dashboard** with 10+ pages (see `POWERBI_GUIDE.md` for DAX measures)
