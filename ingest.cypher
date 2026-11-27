// Week 1 - Cypher ingestion script: mock global supply chain
// Run in Neo4j Browser (http://localhost:7474): paste and run all statements.

// 1. Constraints and index
CREATE CONSTRAINT entity_id IF NOT EXISTS FOR (n:Entity) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT event_id IF NOT EXISTS FOR (e:Event) REQUIRE e.id IS UNIQUE;
CREATE INDEX entity_type IF NOT EXISTS FOR (n:Entity) ON (n.type);

// 2. Nodes
UNWIND [
  {id:'sup_rawmat_cn',  name:'Lithium Mines Ltd',      type:'supplier',     country:'China'},
  {id:'sup_chips_tw',   name:'Taiwan Chip Fab',        type:'supplier',     country:'Taiwan'},
  {id:'sup_plastic_in', name:'Gujarat Polymers',       type:'supplier',     country:'India'},
  {id:'fac_battery_cn', name:'Shenzhen Battery Plant', type:'manufacturer', country:'China'},
  {id:'fac_phone_in',   name:'Noida Phone Assembly',   type:'manufacturer', country:'India'},
  {id:'port_shanghai',  name:'Shanghai Port',          type:'port',         country:'China'},
  {id:'port_mundra',    name:'Mundra Port',            type:'port',         country:'India'},
  {id:'wh_delhi',       name:'Delhi Warehouse',        type:'warehouse',    country:'India'},
  {id:'ret_online',     name:'Online Retailer',        type:'retailer',     country:'India'},
  {id:'ret_stores',     name:'Retail Store Chain',     type:'retailer',     country:'India'}
] AS row
MERGE (n:Entity {id: row.id})
SET n.name = row.name, n.type = row.type, n.country = row.country, n.risk = 0.0;

// 3. Relationships (weight = dependency strength 0-1)
UNWIND [
  {s:'sup_rawmat_cn', t:'fac_battery_cn', w:0.9,  d:5},
  {s:'fac_battery_cn', t:'port_shanghai', w:0.8,  d:2},
  {s:'sup_chips_tw',  t:'port_shanghai',  w:0.7,  d:3},
  {s:'port_shanghai', t:'port_mundra',    w:0.85, d:14},
  {s:'port_mundra',   t:'fac_phone_in',   w:0.8,  d:2},
  {s:'sup_plastic_in', t:'fac_phone_in',  w:0.4,  d:3},
  {s:'fac_phone_in',  t:'wh_delhi',       w:0.9,  d:1},
  {s:'wh_delhi',      t:'ret_online',     w:0.7,  d:2},
  {s:'wh_delhi',      t:'ret_stores',     w:0.6,  d:3}
] AS row
MATCH (a:Entity {id: row.s}), (b:Entity {id: row.t})
MERGE (a)-[r:SUPPLIES]->(b)
SET r.weight = row.w, r.lead_days = row.d;

// 4. Check
MATCH (n)-[r]->(m) RETURN n, r, m;
