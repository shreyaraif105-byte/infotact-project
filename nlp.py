"""Week 2 - NLP pipeline: news text -> Named Entity Recognition -> match to graph nodes -> update node risk in Neo4j.

Uses spaCy (en_core_web_sm) for NER. If the spaCy model is not installed, it falls back to a
gazetteer + capitalised-phrase matcher, so the demo still works.
"""
import hashlib
import re
from datetime import datetime, timezone
from difflib import SequenceMatcher

try:
    import spacy
    _nlp = spacy.load("en_core_web_sm")
except Exception:  # model or spaCy missing
    _nlp = None

NER_LABELS = {"ORG", "GPE", "LOC", "FAC"}

# keyword -> risk weight (0 to 1)
RISK_WORDS = {
    "bankrupt": 0.9, "closure": 0.8, "closed": 0.8, "shutdown": 0.8, "shut down": 0.8, "suspend": 0.8,
    "halt": 0.8, "typhoon": 0.8, "hurricane": 0.8, "earthquake": 0.8, "flood": 0.8, "fire": 0.7,
    "cyberattack": 0.7, "sanction": 0.7, "ban": 0.6, "outage": 0.7, "strike": 0.6, "shortage": 0.6,
    "disruption": 0.6, "delay": 0.5, "congestion": 0.5, "protest": 0.4, "slowdown": 0.4,
}
RECOVERY_WORDS = ["resume", "reopen", "recovered", "restored", "normal operations", "back online"]


def split_sentences(text):
    if _nlp:
        return [s.text.strip() for s in _nlp(text).sents if s.text.strip()]
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def extract_mentions(sentence, entities):
    """Return list of (mention, label). NER + known-name (gazetteer) hits."""
    found = []
    if _nlp:
        found += [(e.text, e.label_) for e in _nlp(sentence).ents if e.label_ in NER_LABELS]
    else:
        found += [(m, "CAPITALISED") for m in re.findall(r"[A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*", sentence)]
    low = sentence.lower()
    for e in entities:  # gazetteer: exact known names
        if e["name"].lower() in low and not any(e["name"].lower() == m.lower() for m, _ in found):
            found.append((e["name"], "KNOWN_ENTITY"))
    return found


def match_entity(mention, entities):
    m = mention.lower().strip()
    best, best_score = None, 0.0
    for e in entities:
        name = e["name"].lower()
        if m == name:
            score = 1.0
        elif len(m) >= 4 and (m in name or name in m):
            score = 0.9
        else:
            score = SequenceMatcher(None, m, name).ratio()
        if score > best_score:
            best, best_score = e, score
    return (best, round(best_score, 2)) if best and best_score >= 0.85 else (None, 0.0)


def score_sentence(sentence):
    low = sentence.lower()
    if any(w in low for w in RECOVERY_WORDS):
        return "recovery", 0.0, []
    hits = [(w, v) for w, v in RISK_WORDS.items() if w in low]
    if not hits:
        return "neutral", 0.0, []
    top = max(v for _, v in hits)
    return "risk", min(1.0, round(top + 0.05 * (len(hits) - 1), 2)), [w for w, _ in hits]


def ingest_texts(texts, run_query):
    entities = run_query("MATCH (n:Entity) RETURN n.id AS id, n.name AS name, n.type AS type, "
                         "coalesce(n.risk, 0.0) AS risk")
    risk = {e["id"]: e["risk"] for e in entities}
    changed, reasons, articles = set(), {}, []
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    for text in texts:
        aid = hashlib.md5(text.encode()).hexdigest()[:10]
        art_entities, mentioned = [], {}
        for sent in split_sentences(text):
            kind, score, words = score_sentence(sent)
            for mention, label in extract_mentions(sent, entities):
                ent, conf = match_entity(mention, entities)
                art_entities.append({"mention": mention, "label": label,
                                     "matched_id": ent["id"] if ent else None,
                                     "matched_name": ent["name"] if ent else None, "confidence": conf})
                if not ent:
                    continue
                mentioned[ent["id"]] = max(mentioned.get(ent["id"], 0.0), score)
                if kind == "risk":
                    risk[ent["id"]] = max(risk[ent["id"]], score)
                    reasons[ent["id"]] = ", ".join(words)
                    changed.add(ent["id"])
                elif kind == "recovery":
                    risk[ent["id"]] = max(0.0, round(risk[ent["id"]] - 0.4, 2))
                    reasons[ent["id"]] = "recovery news"
                    changed.add(ent["id"])
        run_query("MERGE (a:Article {id:$id}) SET a.text=$text, a.ingested_at=$now", id=aid, text=text, now=now)
        for eid, sc in mentioned.items():
            run_query("MATCH (a:Article {id:$a}), (n:Entity {id:$n}) MERGE (a)-[m:MENTIONS]->(n) SET m.risk_score=$s",
                      a=aid, n=eid, s=sc)
        # keep one row per matched entity
        seen, uniq = set(), []
        for x in art_entities:
            key = (x["mention"], x["matched_id"])
            if key not in seen:
                seen.add(key)
                uniq.append(x)
        articles.append({"article_id": aid, "entities": uniq})

    updates = []
    for eid in changed:
        run_query("MATCH (n:Entity {id:$id}) SET n.risk=$r, n.risk_reason=$why, n.risk_updated=$now",
                  id=eid, r=risk[eid], why=reasons[eid], now=now)
        name = next(e["name"] for e in entities if e["id"] == eid)
        updates.append({"id": eid, "name": name, "risk": risk[eid], "reason": reasons[eid]})
    updates.sort(key=lambda u: -u["risk"])
    return {"ner_engine": "spaCy en_core_web_sm" if _nlp else "fallback (gazetteer)",
            "articles": articles, "risk_updates": updates}
