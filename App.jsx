// AtmoGraph dashboard - Week 1 (React + D3 graph) and Week 2 (zoom, pan, node click details, live risk from Neo4j)
// Canvas rendering keeps thousands of nodes smooth (mid-review requirement).
import { useEffect, useRef, useState } from "react";
import * as d3 from "d3";

const API = "http://localhost:8000";
const W = 900, H = 600;

const riskColor = (r) => (r >= 0.7 ? "#e53935" : r >= 0.4 ? "#fb8c00" : r > 0 ? "#fdd835" : "#43a047");

function mockGraph(n) {
  const nodes = Array.from({ length: n }, (_, i) => ({
    id: "n" + i, label: "Supplier " + i, type: ["supplier", "manufacturer", "port", "warehouse", "retailer"][i % 5],
    country: ["India", "China", "Taiwan", "Germany", "USA"][i % 5], risk: Math.random() < 0.05 ? Math.random() : 0,
  }));
  const links = [];
  for (let i = 1; i < n; i++) {
    links.push({ source: "n" + i, target: "n" + Math.floor(Math.random() * i), weight: Math.random() });
    if (Math.random() < 0.4) links.push({ source: "n" + i, target: "n" + Math.floor(Math.random() * n), weight: Math.random() });
  }
  return { nodes, links };
}

export default function App() {
  const canvasRef = useRef(null);
  const graphRef = useRef({ nodes: [], links: [] });
  const sim = useRef(null);
  const tf = useRef(d3.zoomIdentity);
  const [info, setInfo] = useState("Loading...");
  const [selected, setSelected] = useState(null);
  const [mode, setMode] = useState("live"); // live (Neo4j) or stress (mock)
  const [nlpOut, setNlpOut] = useState(null);

  const draw = () => {
    const ctx = canvasRef.current.getContext("2d");
    const { nodes, links } = graphRef.current;
    ctx.save();
    ctx.clearRect(0, 0, W, H);
    ctx.translate(tf.current.x, tf.current.y);
    ctx.scale(tf.current.k, tf.current.k);
    ctx.strokeStyle = "rgba(120,120,120,0.35)";
    ctx.lineWidth = 1 / tf.current.k;
    ctx.beginPath();
    for (const l of links) { ctx.moveTo(l.source.x, l.source.y); ctx.lineTo(l.target.x, l.target.y); }
    ctx.stroke();
    const r = nodes.length > 500 ? 3 : 8;
    for (const n of nodes) {
      ctx.beginPath();
      ctx.arc(n.x, n.y, selected && selected.id === n.id ? r + 3 : r, 0, 2 * Math.PI);
      ctx.fillStyle = riskColor(n.risk || 0);
      ctx.fill();
      if (nodes.length <= 60) {
        ctx.fillStyle = "#222"; ctx.font = "10px sans-serif"; ctx.fillText(n.label, n.x + 10, n.y + 3);
      }
    }
    ctx.restore();
  };

  const load = async () => {
    setSelected(null);
    let data, source = "Neo4j via API";
    if (mode === "stress") { data = mockGraph(3000); source = "mock stress test"; }
    else {
      try { data = await (await fetch(API + "/graph")).json(); }
      catch { data = mockGraph(30); source = "backend not reachable - showing mock data"; }
    }
    const t0 = performance.now();
    const nodes = data.nodes.map((d) => ({ ...d }));
    const links = data.links.map((d) => ({ ...d }));
    graphRef.current = { nodes, links };
    if (sim.current) sim.current.stop();
    sim.current = d3.forceSimulation(nodes)
      .force("link", d3.forceLink(links).id((d) => d.id).distance(nodes.length > 500 ? 20 : 90))
      .force("charge", d3.forceManyBody().strength(nodes.length > 500 ? -15 : -250).distanceMax(300))
      .force("center", d3.forceCenter(W / 2, H / 2))
      .stop();
    const ticks = nodes.length > 500 ? 120 : 250;
    for (let i = 0; i < ticks; i++) sim.current.tick(); // pre-compute layout so the browser never freezes
    tf.current = d3.zoomIdentity;
    draw();
    setInfo(`${nodes.length} nodes, ${links.length} links | source: ${source} | layout+render ${Math.round(performance.now() - t0)} ms`);
  };

  useEffect(() => { load(); }, [mode]);
  useEffect(() => { if (graphRef.current.nodes.length) draw(); }, [selected]);

  useEffect(() => {
    const canvas = d3.select(canvasRef.current);
    canvas.call(d3.zoom().scaleExtent([0.1, 10]).on("zoom", (e) => { tf.current = e.transform; requestAnimationFrame(draw); }));
  }, []);

  const onClick = async (e) => {
    const rect = canvasRef.current.getBoundingClientRect();
    const [x, y] = tf.current.invert([e.clientX - rect.left, e.clientY - rect.top]);
    const node = d3.least(graphRef.current.nodes, (n) => (n.x - x) ** 2 + (n.y - y) ** 2);
    if (!node || (node.x - x) ** 2 + (node.y - y) ** 2 > (14 / tf.current.k) ** 2) return setSelected(null);
    let detail = { ...node, name: node.label };
    if (mode === "live") {
      try { detail = { ...detail, ...(await (await fetch(API + "/entities/" + node.id)).json()) }; } catch {}
    }
    setSelected(detail);
  };

  const runNlp = async () => {
    try {
      const res = await (await fetch(API + "/nlp/demo", { method: "POST" })).json();
      setNlpOut(res);
      await load();
    } catch { setNlpOut({ error: "Backend not reachable" }); }
  };

  const btn = { padding: "6px 12px", marginRight: 8, cursor: "pointer" };
  return (
    <div style={{ fontFamily: "sans-serif", padding: 12 }}>
      <h2 style={{ margin: "0 0 6px" }}>AtmoGraph - Supply Chain Ripple Effect Dashboard</h2>
      <div style={{ marginBottom: 8 }}>
        <button style={btn} onClick={() => setMode("live")}>Live graph (Neo4j)</button>
        <button style={btn} onClick={() => setMode("stress")}>Stress test: 3000 nodes</button>
        <button style={btn} onClick={runNlp}>Run NLP on news</button>
        <button style={btn} onClick={load}>Reload</button>
      </div>
      <div style={{ fontSize: 13, color: "#555", marginBottom: 6 }}>{info}. Scroll = zoom, drag = pan, click a node for details.</div>
      <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
        <canvas ref={canvasRef} width={W} height={H} onClick={onClick} style={{ border: "1px solid #ccc", maxWidth: "100%" }} />
        <div style={{ minWidth: 260, maxWidth: 320 }}>
          <b>Legend:</b> <span style={{ color: "#43a047" }}>low</span> / <span style={{ color: "#fdd835" }}>some</span> /{" "}
          <span style={{ color: "#fb8c00" }}>medium</span> / <span style={{ color: "#e53935" }}>high</span> risk
          {selected && (
            <div style={{ marginTop: 10, padding: 10, border: "1px solid #ddd", borderRadius: 6 }}>
              <h3 style={{ margin: "0 0 6px" }}>{selected.name}</h3>
              <div>Type: {selected.type}</div>
              <div>Country: {selected.country || "-"}</div>
              <div>Risk: {(selected.risk || 0).toFixed(2)} {selected.risk_reason ? `(${selected.risk_reason})` : ""}</div>
              {selected.suppliers && <div>Suppliers: {selected.suppliers.join(", ") || "none"}</div>}
              {selected.customers && <div>Customers: {selected.customers.join(", ") || "none"}</div>}
            </div>
          )}
          {nlpOut && (
            <div style={{ marginTop: 10, fontSize: 13 }}>
              <b>NLP result</b> {nlpOut.ner_engine && `(${nlpOut.ner_engine})`}
              {nlpOut.error && <div>{nlpOut.error}</div>}
              {nlpOut.risk_updates && nlpOut.risk_updates.map((u) => (
                <div key={u.id}>{u.name}: {u.risk} ({u.reason})</div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
