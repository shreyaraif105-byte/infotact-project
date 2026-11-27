# Weekly Write-up - AtmoGraph (Supply Chain Ripple Effect Predictor)

## Week 1 - Graph Foundations / UI Foundations
**Backend**
- Set up a Neo4j graph database using Docker Compose.
- Designed the graph model for a mock global supply chain: `Entity` nodes (supplier, manufacturer, port, warehouse, retailer)
  and `SUPPLIES` edges with dependency weight and lead days.
- Wrote Cypher ingestion scripts (`ingest.cypher`) with constraints, indexes and UNWIND/MERGE statements, plus a Python seed script.
- Built a FastAPI layer to read/write the graph and a rule-based ripple effect query.

**Frontend**
- Scaffolded the React dashboard using Vite.
- Integrated D3.js to render the supply chain network graph.

## Week 2 - NLP Pipeline / Interactive Graph
**Backend**
- Built the NLP pipeline: sentence splitting and Named Entity Recognition (spaCy) on news text to extract organisations, places and facilities.
- Matched extracted entities to graph nodes (exact, partial and fuzzy matching).
- Added keyword-based risk scoring (strike, typhoon, shortage, delay, closure, etc.) and recovery detection.
- Updated the node `risk` property in Neo4j and stored `Article-[:MENTIONS]->Entity` relationships.
- Exposed the pipeline as APIs (`/nlp/ingest`, `/nlp/demo`, `/risk`).

**Frontend**
- Connected the UI to the graph API.
- Added zoom, pan and node-click interactivity showing supplier details (type, country, risk, suppliers, customers).
- Colour-coded nodes by risk and added a canvas-based renderer with a 3000-node stress test.

**Next (Week 3):** GNN training (PyTorch Geometric) to predict downstream delays; predictive overlay in the UI.
