"""Load the sample supply-chain graph into Neo4j.   Run:  python seed.py"""
import json
from pathlib import Path

from main import init_schema, run_query, close_driver


def main():
    data = json.loads((Path(__file__).parent / "sample_graph.json").read_text())
    init_schema()
    for e in data["entities"]:
        run_query("MERGE (n:Entity {id:$id}) SET n.name=$name, n.type=$type, n.country=$country",
                  id=e["id"], name=e["name"], type=e["type"], country=e.get("country"))
    for l in data["links"]:
        run_query("MATCH (a:Entity {id:$s}), (b:Entity {id:$t}) "
                  "MERGE (a)-[r:SUPPLIES]->(b) SET r.weight=$w, r.lead_days=$d",
                  s=l["source"], t=l["target"], w=l["weight"], d=l.get("lead_days"))
    for ev in data["events"]:
        run_query("MERGE (e:Event {id:$id}) SET e.title=$title, e.description=$desc, e.severity=$sev",
                  id=ev["id"], title=ev["title"], desc=ev.get("description"), sev=ev["severity"])
        for nid in ev["affected"]:
            run_query("MATCH (e:Event {id:$e}), (n:Entity {id:$n}) MERGE (e)-[a:AFFECTS]->(n) SET a.severity=$sev",
                      e=ev["id"], n=nid, sev=ev["severity"])
    print(f"Seeded {len(data['entities'])} entities, {len(data['links'])} links, {len(data['events'])} event(s).")
    close_driver()


if __name__ == "__main__":
    main()
