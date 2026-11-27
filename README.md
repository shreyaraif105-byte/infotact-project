# AtmoGraph - Supply Chain Ripple Effect Predictor

Weeks 1-2: Neo4j graph + NLP pipeline (backend) and React + D3 dashboard (frontend).

## Folder layout
```
main.py            FastAPI backend (graph API, ripple engine, NLP endpoints)
nlp.py             Week 2 NLP pipeline (spaCy NER -> risk update in Neo4j)
seed.py            Loads sample data (Python)
ingest.cypher      Week 1 Cypher ingestion script (run in Neo4j Browser)
sample_graph.json  Mock global supply chain data
sample_news.json   Sample news texts for NLP demo
frontend/App.jsx   React + D3 dashboard component (see Frontend section)
```

## Graph model
- `(:Entity {id, name, type, country, risk})` - supplier, manufacturer, port, warehouse, retailer
- `(:Entity)-[:SUPPLIES {weight, lead_days}]->(:Entity)`
- `(:Event)-[:AFFECTS {severity}]->(:Entity)`
- `(:Article {id, text})-[:MENTIONS {risk_score}]->(:Entity)` (created by the NLP pipeline)

## Backend run
```bash
docker compose up -d                    # Neo4j: http://localhost:7474  (neo4j / atmograph123)
python -m venv venv
venv\Scripts\activate                   # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
python -m spacy download en_core_web_sm
copy env.example .env                   # Mac/Linux: cp env.example .env
python seed.py                          # or paste ingest.cypher in Neo4j Browser
uvicorn main:app --reload               # API docs: http://localhost:8000/docs
```

## Week 2 NLP pipeline
Text -> sentence split -> spaCy Named Entity Recognition (ORG, GPE, LOC, FAC) + known-name matching -> match each mention to a graph node
-> keyword based risk score (strike, typhoon, shortage, delay...) -> update `risk` on the node in Neo4j and store `Article -[:MENTIONS]-> Entity`.
Recovery news (resumed, restored) lowers the risk. If spaCy model is missing, a fallback matcher is used.

Demo: `POST /nlp/demo` in `/docs`, then `GET /risk` or `GET /graph`. Custom text: `POST /nlp/ingest` with `{"texts": ["..."]}`.
Reset: `POST /risk/reset`.

## Frontend (React + D3, canvas rendering)
```bash
npm create vite@latest frontend -- --template react
cd frontend
npm install
npm install d3
# replace src/App.jsx with App.jsx from this repo
npm run dev                             # http://localhost:5173
```
Features: static graph render (Week 1); zoom, pan, node-click supplier details, risk colours, "Run NLP on news" button (Week 2);
"Stress test: 3000 nodes" button for the mid-review visualization check.

## API endpoints
`GET /health`, `GET /graph`, `GET/POST /entities`, `POST /relationships`, `POST/GET /events`,
`GET /ripple/{entity_id}`, `GET /events/{id}/ripple`, `POST /nlp/ingest`, `POST /nlp/demo`, `GET /risk`, `POST /risk/reset`.
