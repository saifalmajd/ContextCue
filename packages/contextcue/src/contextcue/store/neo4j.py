"""The Neo4j store: each pathway is one Cypher query.

Every node it writes carries the shared label ``ContextCue`` besides its class
label, and every query is scoped to that label: seeding and resetting touch only
ContextCue's own nodes, never other data in the same database.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

from contextcue.graph import LABELS, GraphDocument
from contextcue.ontology import RELATION_TYPES
from contextcue.store.base import (
    EmotionHit,
    EmotionRecord,
    EventRecord,
    ExperienceHit,
    InterestHit,
    LimitRecord,
    NewExperience,
    RobotRecord,
    StoreNotEmptyError,
    StrategyRecord,
    UnknownEntityError,
)

SHARED_LABEL = "ContextCue"

# --------------------------------------------------------------------------- Cypher

Q_ROBOT = """
MATCH (r:ContextCue:Robot {id: $id})
OPTIONAL MATCH (r)-[:IN_STATE]->(s:ContextCue:RobotState)
RETURN r {.*} AS r, collect(s.id) AS states
"""

Q_EVENT = """
MATCH (e:ContextCue:Event {id: $id})
OPTIONAL MATCH (e)-[:ELICITS]->(m:ContextCue:Emotion)
OPTIONAL MATCH (e)-[:CONCERNS]->(g:ContextCue:Goal)
RETURN e {.*} AS e, collect(DISTINCT m.id) AS elicits, collect(DISTINCT g.id) AS concerns
"""

Q_EMOTION = "MATCH (e:ContextCue:Emotion {id: $id}) RETURN e {.*} AS e"

Q_FAMILY = """
MATCH (:ContextCue:Emotion {id: $id})-[r:INTENSITY_OF|COMPOSED_OF]->(b:ContextCue:Emotion)
RETURN type(r) AS rel, b.id AS id
ORDER BY rel, id
"""

Q_STRATEGIES = """
MATCH (s:ContextCue:CommunicationStrategy) WHERE s.id IN $ids
OPTIONAL MATCH (s)-[:SERVES]->(g:ContextCue:Goal)
RETURN s {.*} AS s, collect(g.id) AS serves
ORDER BY s.id
"""

# (i) Emotion-based: strategies that manage the user's emotion, and strategies the
# robot's emotion motivates; both also reach one hop (intensity variant -> basic
# emotion, dyad -> its components).
Q_EMOTION_PATHWAY = """
MATCH (root:ContextCue:Emotion {id: $user})
MATCH p = (root)-[:INTENSITY_OF|COMPOSED_OF*0..1]->(m:ContextCue:Emotion)
MATCH (s:ContextCue:CommunicationStrategy)-[:MANAGES]->(m)
RETURN 'user_emotion' AS via, root.id AS root, m.id AS matched,
       [r IN relationships(p) | type(r)] AS hops, s.id AS strategy
UNION ALL
MATCH (root:ContextCue:Emotion {id: $robot})
MATCH p = (root)-[:INTENSITY_OF|COMPOSED_OF*0..1]->(m:ContextCue:Emotion)
MATCH (m)-[:MOTIVATES]->(s:ContextCue:CommunicationStrategy)
RETURN 'robot_emotion' AS via, root.id AS root, m.id AS matched,
       [r IN relationships(p) | type(r)] AS hops, s.id AS strategy
"""

# (ii) Interest-based: the robot's active interests mapped to aligned activities.
Q_INTEREST_PATHWAY = """
MATCH (:ContextCue:Robot {id: $robot})-[:HAS_INTEREST]->(i:ContextCue:Interest {active: true})
      -[:TRIGGERS]->(s:ContextCue:CommunicationStrategy)
RETURN i.id AS interest, s.id AS strategy
ORDER BY strategy, interest
"""

# The same, for the interests given in the context instead of the stored active flag.
Q_INTEREST_PATHWAY_GIVEN = """
MATCH (:ContextCue:Robot {id: $robot})-[:HAS_INTEREST]->(i:ContextCue:Interest)
      -[:TRIGGERS]->(s:ContextCue:CommunicationStrategy)
WHERE i.id IN $interests
RETURN i.id AS interest, s.id AS strategy
ORDER BY strategy, interest
"""

# (iii) Experience/context-based: strategies accepted in past experiences of the same context.
Q_EXPERIENCE_PATHWAY = """
MATCH (:ContextCue:Robot {id: $robot})-[:HAS_EXPERIENCE]->
      (x:ContextCue:Experience {context: $context, outcome: 'accepted'})
      -[:USED_STRATEGY]->(s:ContextCue:CommunicationStrategy)
OPTIONAL MATCH (x)-[:OF_EVENT]->(e:ContextCue:Event)
RETURN x.id AS experience, e.id AS event, s.id AS strategy, x.context AS context, x.outcome AS outcome
ORDER BY strategy, experience
"""

Q_DECLINES = """
MATCH (:ContextCue:Robot {id: $robot})-[:HAS_EXPERIENCE]->
      (x:ContextCue:Experience {context: $context, outcome: 'declined'})
      -[:USED_STRATEGY]->(s:ContextCue:CommunicationStrategy)
WHERE s.id IN $strategies
RETURN s.id AS strategy, count(DISTINCT x) AS declines
ORDER BY strategy
"""

Q_LIMITS = """
MATCH (st:ContextCue:RobotState)-[l:LIMITS]->(s:ContextCue:CommunicationStrategy)
WHERE st.id IN $states AND s.id IN $strategies
RETURN st.id AS state, s.id AS strategy, l.level AS level
ORDER BY strategy, state
"""

Q_FIND = "MATCH (n:ContextCue {id: $id}) RETURN labels(n) AS labels"

Q_CREATE_EXPERIENCE = """
MATCH (r:ContextCue:Robot {id: $robot}), (e:ContextCue:Event {id: $event}),
      (s:ContextCue:CommunicationStrategy {id: $strategy})
CREATE (x:ContextCue:Experience {id: $id})
SET x += $props
CREATE (r)-[:HAS_EXPERIENCE]->(x), (x)-[:OF_EVENT]->(e), (x)-[:USED_STRATEGY]->(s)
RETURN x.id AS id
"""

Q_CLEAR_STATES = """
MATCH (:ContextCue:Robot {id: $robot})-[old:IN_STATE]->(s:ContextCue:RobotState)
WITH old, s.id AS id ORDER BY id
DELETE old
RETURN collect(id) AS previous
"""

Q_SET_STATES = """
MATCH (r:ContextCue:Robot {id: $robot}), (s:ContextCue:RobotState)
WHERE s.id IN $states
CREATE (r)-[:IN_STATE]->(s)
"""

Q_COUNT_NODES = "MATCH (n:ContextCue) RETURN count(n) AS n"
Q_COUNT_BY_LABEL = """
MATCH (n:ContextCue)
UNWIND [l IN labels(n) WHERE l <> 'ContextCue'] AS label
RETURN label, count(*) AS n
"""
Q_COUNT_BY_TYPE = "MATCH (:ContextCue)-[r]->(:ContextCue) RETURN type(r) AS type, count(*) AS n"


def _check_label(label: str) -> str:
    if label not in LABELS:
        raise ValueError(f"not an ontology class: {label!r}")
    return label


def _check_type(rtype: str) -> str:
    if rtype not in RELATION_TYPES:
        raise ValueError(f"not an ontology relationship: {rtype!r}")
    return rtype


class Neo4jStore:
    """A :class:`~contextcue.store.base.GraphStore` backed by Neo4j."""

    def __init__(
        self,
        uri: str,
        auth: tuple[str, str] | None = None,
        *,
        database: str | None = None,
        driver: Any | None = None,
    ) -> None:
        if driver is None:
            from neo4j import GraphDatabase

            driver = GraphDatabase.driver(uri, auth=auth, notifications_min_severity="OFF")
        self._driver = driver
        self._db = database
        self._local = threading.local()

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Neo4jStore:
        """Connect with ``CONTEXTCUE_NEO4J_URI`` (and optional ``_USER``, ``_PASSWORD``, ``_DATABASE``)."""
        env = os.environ if env is None else env
        uri = env.get("CONTEXTCUE_NEO4J_URI", "bolt://127.0.0.1:7687")
        user, password = env.get("CONTEXTCUE_NEO4J_USER"), env.get("CONTEXTCUE_NEO4J_PASSWORD")
        auth = (user, password) if user and password else None
        return cls(uri, auth, database=env.get("CONTEXTCUE_NEO4J_DATABASE") or None)

    # ------------------------------------------------------------------ plumbing

    @contextmanager
    def snapshot(self) -> Iterator[None]:
        """Run every read inside one read transaction: one consistent graph state.

        Re-entrant per thread; each thread (each server request) gets its own.
        """
        if getattr(self._local, "tx", None) is not None:
            yield
            return
        from neo4j import READ_ACCESS

        with (
            self._driver.session(database=self._db, default_access_mode=READ_ACCESS) as session,
            session.begin_transaction() as tx,
        ):
            self._local.tx = tx
            try:
                yield
            finally:
                self._local.tx = None

    def _read(self, query: str, **params: Any) -> list[dict[str, Any]]:
        from neo4j import RoutingControl

        tx = getattr(self._local, "tx", None)
        if tx is not None:
            return [r.data() for r in tx.run(query, params)]
        records, _, _ = self._driver.execute_query(query, params, database_=self._db, routing_=RoutingControl.READ)
        return [r.data() for r in records]

    def _write(self, query: str, **params: Any) -> list[dict[str, Any]]:
        records, _, _ = self._driver.execute_query(query, params, database_=self._db)
        return [r.data() for r in records]

    def verify(self) -> None:
        """Raise if the database cannot be reached."""
        self._driver.verify_connectivity()

    # ------------------------------------------------------------------ lookups

    def get_robot(self, robot_id: str) -> RobotRecord | None:
        rows = self._read(Q_ROBOT, id=robot_id)
        if not rows:
            return None
        r = rows[0]["r"]
        return RobotRecord(
            id=r["id"],
            name=r["name"],
            role=r["role"],
            personality=r["personality"],
            capabilities=tuple(sorted(r.get("capabilities") or [])),
            states=tuple(sorted(rows[0]["states"])),
        )

    def get_event(self, event_id: str) -> EventRecord | None:
        rows = self._read(Q_EVENT, id=event_id)
        if not rows:
            return None
        e, elicits = rows[0]["e"], sorted(rows[0]["elicits"])
        return EventRecord(
            id=e["id"],
            name=e["name"],
            actor=e["actor"],
            default_context=e["default_context"],
            elicits=elicits[0] if elicits else None,
            concerns=tuple(sorted(rows[0]["concerns"])),
        )

    def get_emotion(self, emotion_id: str) -> EmotionRecord | None:
        rows = self._read(Q_EMOTION, id=emotion_id)
        if not rows:
            return None
        e = rows[0]["e"]
        return EmotionRecord(id=e["id"], intensity=e["intensity"], kind=e["kind"])

    def get_strategies(self, ids: list[str]) -> dict[str, StrategyRecord]:
        out: dict[str, StrategyRecord] = {}
        for row in self._read(Q_STRATEGIES, ids=sorted(set(ids))):
            s = row["s"]
            out[s["id"]] = StrategyRecord(
                id=s["id"],
                name=s["name"],
                description=s["description"],
                kind=s["kind"],
                focus=s["focus"],
                type=s["type"],
                target_activity=s.get("target_activity"),
                required_capabilities=tuple(sorted(s.get("required_capabilities") or [])),
                serves=tuple(sorted(row["serves"])),
            )
        return dict(sorted(out.items()))

    def existing_ids(self, label: str, ids: list[str]) -> list[str]:
        q = f"MATCH (n:ContextCue:`{_check_label(label)}`) WHERE n.id IN $ids RETURN n.id AS id ORDER BY id"
        return [r["id"] for r in self._read(q, ids=sorted(set(ids)))]

    def emotion_family(self, emotion_id: str) -> list[tuple[str, str]]:
        return [(r["rel"], r["id"]) for r in self._read(Q_FAMILY, id=emotion_id)]

    # ------------------------------------------------------------------ pathways

    def query_emotion_pathway(self, user_emotion: str | None, robot_emotion: str | None) -> list[EmotionHit]:
        rows = self._read(Q_EMOTION_PATHWAY, user=user_emotion, robot=robot_emotion)
        hits = [
            EmotionHit(r["via"], r["root"], r["matched"], r["hops"][0] if r["hops"] else None, r["strategy"])
            for r in rows
        ]
        return sorted(hits, key=lambda h: (h.via, h.strategy, h.matched))

    def query_interest_pathway(self, robot_id: str, interest_ids: list[str] | None = None) -> list[InterestHit]:
        if interest_ids is None:
            rows = self._read(Q_INTEREST_PATHWAY, robot=robot_id)
        else:
            rows = self._read(Q_INTEREST_PATHWAY_GIVEN, robot=robot_id, interests=list(interest_ids))
        return [InterestHit(r["interest"], r["strategy"]) for r in rows]

    def query_experience_pathway(self, robot_id: str, context: str) -> list[ExperienceHit]:
        rows = self._read(Q_EXPERIENCE_PATHWAY, robot=robot_id, context=context)
        return [ExperienceHit(r["experience"], r["event"], r["strategy"], r["context"], r["outcome"]) for r in rows]

    def count_declines(self, robot_id: str, context: str, strategy_ids: list[str]) -> dict[str, int]:
        rows = self._read(Q_DECLINES, robot=robot_id, context=context, strategies=sorted(set(strategy_ids)))
        return {r["strategy"]: int(r["declines"]) for r in rows}

    def query_limits(self, state_ids: list[str], strategy_ids: list[str]) -> list[LimitRecord]:
        rows = self._read(Q_LIMITS, states=sorted(set(state_ids)), strategies=sorted(set(strategy_ids)))
        return [LimitRecord(r["state"], r["strategy"], r["level"]) for r in rows]

    # ------------------------------------------------------------------ enrichment

    def add_experience(self, exp: NewExperience) -> bool:
        found = self._read(Q_FIND, id=exp.id)
        if found:
            if "Experience" not in found[0]["labels"]:
                raise UnknownEntityError("Experience", exp.id)
            return False
        props: dict[str, Any] = {
            "description": exp.description,
            "context": exp.context,
            "outcome": exp.outcome,
            "emotional_load": exp.emotional_load,
        }
        if exp.observed_at is not None:
            props["observed_at"] = exp.observed_at
        rows = self._write(
            Q_CREATE_EXPERIENCE,
            robot=exp.robot_id,
            event=exp.event_type,
            strategy=exp.strategy_id,
            id=exp.id,
            props=props,
        )
        if not rows:
            raise UnknownEntityError("Robot, Event or CommunicationStrategy", exp.id)
        return True

    def set_robot_states(self, robot_id: str, state_ids: list[str]) -> list[str]:
        def work(tx: Any) -> list[str]:
            prev = tx.run(Q_CLEAR_STATES, robot=robot_id).single()
            tx.run(Q_SET_STATES, robot=robot_id, states=sorted(set(state_ids))).consume()
            return sorted(prev["previous"]) if prev else []

        with self._driver.session(database=self._db) as session:
            result: list[str] = session.execute_write(work)
            return result

    # ------------------------------------------------------------------ administration

    def ensure_schema(self) -> None:
        self._write("CREATE CONSTRAINT contextcue_id IF NOT EXISTS FOR (n:ContextCue) REQUIRE n.id IS UNIQUE")
        for label in LABELS:
            self._write(f"CREATE INDEX contextcue_{label.lower()}_id IF NOT EXISTS FOR (n:`{label}`) ON (n.id)")

    def load(self, doc: GraphDocument, *, reset: bool = False) -> None:
        existing = self._read(Q_COUNT_NODES)[0]["n"]
        if existing and not reset:
            raise StoreNotEmptyError(
                f"the database already holds {existing} ContextCue nodes; pass reset=True to replace them"
            )
        self.ensure_schema()
        if existing:
            self._write("MATCH (n:ContextCue) DETACH DELETE n")
        by_label: dict[str, list[dict[str, Any]]] = {}
        for n in doc.nodes:
            by_label.setdefault(_check_label(n.label), []).append({"id": n.id, "props": dict(n.properties)})
        for label, rows in by_label.items():
            self._write(
                f"UNWIND $rows AS row CREATE (n:ContextCue:`{label}`) SET n = row.props, n.id = row.id",
                rows=rows,
            )
        by_type: dict[str, list[dict[str, Any]]] = {}
        for r in doc.relationships:
            by_type.setdefault(_check_type(r.type), []).append(
                {"start": r.start, "end": r.end, "props": dict(r.properties)}
            )
        for rtype, rows in by_type.items():
            self._write(
                "UNWIND $rows AS row "
                "MATCH (a:ContextCue {id: row.start}), (b:ContextCue {id: row.end}) "
                f"CREATE (a)-[r:`{rtype}`]->(b) SET r = row.props",
                rows=rows,
            )

    def counts(self) -> dict[str, int]:
        out = {r["label"]: r["n"] for r in self._read(Q_COUNT_BY_LABEL)}
        out.update({r["type"]: r["n"] for r in self._read(Q_COUNT_BY_TYPE)})
        return dict(sorted(out.items()))

    def close(self) -> None:
        self._driver.close()

    def __enter__(self) -> Neo4jStore:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
