"""AtmoGraph backend (Week 2) - Neo4j graph layer + FastAPI. Single-file version."""
import os
from contextlib import asynccontextmanager
from typing import List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from neo4j import GraphDatabase
from pydantic import BaseModel, Field

# ---------- Config ----------
load_dotenv()
NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "atmograph123")
FRONTEND_ORIGINS = [o.strip() for o in os.getenv("FRONTEND_ORIGINS", "http://localhost:5173").split(",")]

# ---------- Database ----------
_driver = None


def get_driver():
    global _driver
    if _driver is None:
        _driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    return _driver


def close_driver():
    global _driver
    if _driver is not None:
        _driver.close()
        _driver = None


def run_query(query: str, **params):
    """Run a Cypher query and return a list of dicts."""
    with get_driver().session() as session:
        return session.run(query, **params).data()


def init_schema():
    """Create constraints and indexes (safe to run many times)."""
    run_query("CREATE CONSTRAINT entity_id IF NOT EXISTS FOR (n:Entity) REQUIRE n.id IS UNIQUE")
    run_query("CREATE CONSTRAINT event_id IF NOT EXISTS FOR (e:Event) REQUIRE e.id IS UNIQUE")
    run_query("CREATE INDEX entity_type IF NOT EXISTS FOR (n:Entity) ON (n.type)")


# ---------- Models ----------
class EntityIn(BaseModel):
    id: str = Field(..., examples=["sup_tsmc"])
    name: str
    type: str = Field(..., description="supplier | manufacturer | port | warehouse | retailer")
    country: Optional[str] = None


class SupplyLinkIn(BaseModel):
    source_id: str = Field(..., description="Upstream entity (supplier)")
    target_id: str = Field(..., description="Downstream entity (customer)")
    weight: float = Field(0.5, ge=0, le=1, description="Dependency strength, 0 to 1")
    lead_days: Optional[int] = None


class EventIn(BaseModel):
    id: str = Field(..., examples=["evt_port_strike"])
    title: str
    description: Optional[str] = None
    severity: float = Field(0.8, ge=0, le=1)
    affected_ids: List[str] = Field(..., description="Entities hit directly by the event")

# ---------- API ----------
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_schema()
    yield
    close_driver()


app = FastAPI(title="AtmoGraph API", version="0.2.0",
              description="Supply Chain Ripple Effect Predictor - Week 2 backend (Neo4j graph layer)",
              lifespan=lifespan)

app.add_middleware(CORSMiddleware, allow_origins=FRONTEND_ORIGINS,
                   allow_methods=["*"], allow_headers=["*"])


@app.get("/health")
def health():
    get_driver().verify_connectivity()
    counts = run_query("MATCH (n:Entity) WITH count(n) AS entities "
                       "OPTIONAL MATCH ()-[r:SUPPLIES]->() RETURN entities, count(r) AS links")
    return {"status": "ok", "neo4j": "connected", **counts[0]}


# ---------- Entities ----------
@app.get("/entities")
def list_entities(type: str | None = None):
    if type:
        return run_query("MATCH (n:Entity {type:$t}) RETURN n.id AS id, n.name AS name, "
                         "n.type AS type, n.country AS country ORDER BY n.name", t=type)
    return run_query("MATCH (n:Entity) RETURN n.id AS id, n.name AS name, "
                     "n.type AS type, n.country AS country ORDER BY n.name")


@app.get("/entities/{entity_id}")
def get_entity(entity_id: str):
    rows = run_query("MATCH (n:Entity {id:$id}) "
                     "OPTIONAL MATCH (up:Entity)-[:SUPPLIES]->(n) "
                     "OPTIONAL MATCH (n)-[:SUPPLIES]->(down:Entity) "
                     "RETURN n.id AS id, n.name AS name, n.type AS type, n.country AS country, "
                     "coalesce(n.risk,0.0) AS risk, n.risk_reason AS risk_reason, n.risk_updated AS risk_updated, "
                     "collect(DISTINCT up.id) AS suppliers, collect(DISTINCT down.id) AS customers",
                     id=entity_id)
    if not rows or rows[0]["id"] is None:
        raise HTTPException(404, "Entity not found")
    return rows[0]


@app.post("/entities", status_code=201)
def create_entity(e: EntityIn):
    run_query("MERGE (n:Entity {id:$id}) SET n.name=$name, n.type=$type, n.country=$country",
              id=e.id, name=e.name, type=e.type, country=e.country)
    return {"created": e.id}


@app.post("/relationships", status_code=201)
def create_supply_link(l: SupplyLinkIn):
    rows = run_query("MATCH (a:Entity {id:$s}), (b:Entity {id:$t}) "
                     "MERGE (a)-[r:SUPPLIES]->(b) SET r.weight=$w, r.lead_days=$d RETURN count(r) AS n",
                     s=l.source_id, t=l.target_id, w=l.weight, d=l.lead_days)
    if rows[0]["n"] == 0:
        raise HTTPException(404, "Source or target entity not found")
    return {"linked": f"{l.source_id} -> {l.target_id}"}


# ---------- Graph for frontend (D3 / React Flow) ----------
@app.get("/graph")
def get_graph():
    nodes = run_query("MATCH (n:Entity) RETURN n.id AS id, n.name AS label, n.type AS type, n.country AS country, coalesce(n.risk,0.0) AS risk")
    links = run_query("MATCH (a:Entity)-[r:SUPPLIES]->(b:Entity) "
                      "RETURN a.id AS source, b.id AS target, r.weight AS weight, r.lead_days AS lead_days")
    return {"nodes": nodes, "links": links}


# ---------- Events ----------
@app.post("/events", status_code=201)
def create_event(ev: EventIn):
    run_query("MERGE (e:Event {id:$id}) SET e.title=$title, e.description=$desc, e.severity=$sev",
              id=ev.id, title=ev.title, desc=ev.description, sev=ev.severity)
    for eid in ev.affected_ids:
        run_query("MATCH (e:Event {id:$ev}), (n:Entity {id:$n}) "
                  "MERGE (e)-[a:AFFECTS]->(n) SET a.severity=$sev",
                  ev=ev.id, n=eid, sev=ev.severity)
    return {"created": ev.id, "affected": ev.affected_ids}


@app.get("/events")
def list_events():
    return run_query("MATCH (e:Event) OPTIONAL MATCH (e)-[:AFFECTS]->(n:Entity) "
                     "RETURN e.id AS id, e.title AS title, e.severity AS severity, "
                     "collect(n.id) AS affected")


# ---------- Ripple effect ----------
# Impact on a downstream entity = start severity x product of the dependency weights on the path.
# If several paths reach the same entity, the strongest path is reported.
def _ripple_query(depth: int, from_event: bool) -> str:
    start = ("MATCH (e:Event {id:$id})-[a:AFFECTS]->(s:Entity) WITH s, a.severity AS sev "
             if from_event else
             "MATCH (s:Entity {id:$id}) WITH s, $sev AS sev ")
    return (start +
            f"MATCH p=(s)-[:SUPPLIES*1..{depth}]->(t:Entity) "
            "WITH t, length(p) AS hops, reduce(i=sev, r IN relationships(p) | i * r.weight) AS impact, "
            "reduce(d=0, r IN relationships(p) | d + coalesce(r.lead_days, 0)) AS delay_days "
            "RETURN t.id AS id, t.name AS name, t.type AS type, "
            "round(max(impact)*1000)/1000 AS impact, min(hops) AS hops, max(delay_days) AS delay_days "
            "ORDER BY impact DESC")


@app.get("/ripple/{entity_id}")
def ripple_from_entity(entity_id: str,
                       severity: float = Query(0.8, ge=0, le=1),
                       depth: int = Query(4, ge=1, le=8)):
    if not run_query("MATCH (n:Entity {id:$id}) RETURN n.id", id=entity_id):
        raise HTTPException(404, "Entity not found")
    return {"source": entity_id, "severity": severity,
            "affected": run_query(_ripple_query(depth, False), id=entity_id, sev=severity)}


@app.get("/events/{event_id}/ripple")
def ripple_from_event(event_id: str, depth: int = Query(4, ge=1, le=8)):
    if not run_query("MATCH (e:Event {id:$id}) RETURN e.id", id=event_id):
        raise HTTPException(404, "Event not found")
    return {"event": event_id, "affected": run_query(_ripple_query(depth, True), id=event_id)}


# ---------- Week 2: NLP pipeline ----------
class NewsIn(BaseModel):
    texts: List[str] = Field(..., description="News / report texts to analyse")


@app.post("/nlp/ingest")
def nlp_ingest(body: NewsIn):
    """Run NER on the texts, match entities to graph nodes and update their risk in Neo4j."""
    from nlp import ingest_texts
    return ingest_texts(body.texts, run_query)


@app.post("/nlp/demo")
def nlp_demo():
    """Run the pipeline on sample_news.json (for demo / review)."""
    import json
    from pathlib import Path
    from nlp import ingest_texts
    data = json.loads((Path(__file__).parent / "sample_news.json").read_text())
    return ingest_texts([d["text"] for d in data], run_query)


@app.get("/risk")
def list_risk():
    return run_query("MATCH (n:Entity) WHERE coalesce(n.risk,0) > 0 "
                     "RETURN n.id AS id, n.name AS name, n.risk AS risk, n.risk_reason AS reason "
                     "ORDER BY n.risk DESC")


@app.post("/risk/reset")
def reset_risk():
    run_query("MATCH (n:Entity) SET n.risk = 0.0 REMOVE n.risk_reason, n.risk_updated")
    return {"status": "risk reset"}
