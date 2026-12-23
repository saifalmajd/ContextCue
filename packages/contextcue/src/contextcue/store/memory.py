"""An in-process store answering the same queries as the Neo4j store.

It holds one :class:`GraphDocument` in plain dicts. It is used for tests, the
offline demo and anywhere a database would be overkill. A parity test checks
that it returns the same decisions as :class:`~contextcue.store.neo4j.Neo4jStore`.
"""

from __future__ import annotations

import threading
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from contextcue.graph import GraphDocument, Node, Relationship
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

_FAMILY_TYPES = ("COMPOSED_OF", "INTENSITY_OF")


class MemoryStore:
    def __init__(self, doc: GraphDocument | None = None) -> None:
        self._nodes: dict[str, tuple[str, dict[str, Any]]] = {}
        self._out: dict[tuple[str, str], set[str]] = defaultdict(set)
        self._rel_props: dict[tuple[str, str, str], dict[str, Any]] = {}
        self._lock = threading.RLock()
        if doc is not None:
            self.load(doc)

    @classmethod
    def from_seed(cls) -> MemoryStore:
        from contextcue.seed import cached_seed_graph

        return cls(cached_seed_graph())

    @contextmanager
    def snapshot(self) -> Iterator[None]:
        """Hold the store's lock, so no write lands in the middle of a decision."""
        with self._lock:
            yield

    # ------------------------------------------------------------------ helpers

    def _props(self, ident: str, label: str) -> dict[str, Any] | None:
        entry = self._nodes.get(ident)
        if entry is None or entry[0] != label:
            return None
        return entry[1]

    def _targets(self, rtype: str, start: str) -> list[str]:
        return sorted(self._out.get((rtype, start), ()))

    def _add_rel(self, rtype: str, start: str, end: str, props: dict[str, Any] | None = None) -> None:
        self._out[(rtype, start)].add(end)
        if props:
            self._rel_props[(rtype, start, end)] = dict(props)

    # ------------------------------------------------------------------ lookups

    def get_robot(self, robot_id: str) -> RobotRecord | None:
        p = self._props(robot_id, "Robot")
        if p is None:
            return None
        return RobotRecord(
            id=robot_id,
            name=p["name"],
            role=p["role"],
            personality=p["personality"],
            capabilities=tuple(sorted(p.get("capabilities", []))),
            states=tuple(self._targets("IN_STATE", robot_id)),
        )

    def get_event(self, event_id: str) -> EventRecord | None:
        p = self._props(event_id, "Event")
        if p is None:
            return None
        elicits = self._targets("ELICITS", event_id)
        return EventRecord(
            id=event_id,
            name=p["name"],
            actor=p["actor"],
            default_context=p["default_context"],
            elicits=elicits[0] if elicits else None,
            concerns=tuple(self._targets("CONCERNS", event_id)),
        )

    def get_emotion(self, emotion_id: str) -> EmotionRecord | None:
        p = self._props(emotion_id, "Emotion")
        if p is None:
            return None
        return EmotionRecord(id=emotion_id, intensity=p["intensity"], kind=p["kind"])

    def get_strategies(self, ids: list[str]) -> dict[str, StrategyRecord]:
        out: dict[str, StrategyRecord] = {}
        for sid in sorted(set(ids)):
            p = self._props(sid, "CommunicationStrategy")
            if p is None:
                continue
            out[sid] = StrategyRecord(
                id=sid,
                name=p["name"],
                description=p["description"],
                kind=p["kind"],
                focus=p["focus"],
                type=p["type"],
                target_activity=p.get("target_activity"),
                required_capabilities=tuple(sorted(p.get("required_capabilities", []))),
                serves=tuple(self._targets("SERVES", sid)),
            )
        return out

    def existing_ids(self, label: str, ids: list[str]) -> list[str]:
        return sorted(i for i in set(ids) if self._props(i, label) is not None)

    def emotion_family(self, emotion_id: str) -> list[tuple[str, str]]:
        return sorted((t, e) for t in _FAMILY_TYPES for e in self._targets(t, emotion_id))

    # ------------------------------------------------------------------ pathways

    def query_emotion_pathway(self, user_emotion: str | None, robot_emotion: str | None) -> list[EmotionHit]:
        hits: list[EmotionHit] = []
        for via, root in (("user_emotion", user_emotion), ("robot_emotion", robot_emotion)):
            if root is None or self._props(root, "Emotion") is None:
                continue
            reach: list[tuple[str, str | None]] = [(root, None)]
            reach += [(e, t) for t, e in self.emotion_family(root)]
            for matched, hop in reach:
                if via == "user_emotion":
                    strategies = [s for (t, s), ends in self._out.items() if t == "MANAGES" and matched in ends]
                else:
                    strategies = self._targets("MOTIVATES", matched)
                for s in strategies:
                    hits.append(EmotionHit(via, root, matched, hop, s))  # type: ignore[arg-type]
        return sorted(hits, key=lambda h: (h.via, h.strategy, h.matched))

    def query_interest_pathway(self, robot_id: str, interest_ids: list[str] | None = None) -> list[InterestHit]:
        hits: list[InterestHit] = []
        for interest in self._targets("HAS_INTEREST", robot_id):
            p = self._props(interest, "Interest")
            if p is None:
                continue
            if (interest not in interest_ids) if interest_ids is not None else not p.get("active"):
                continue
            hits.extend(InterestHit(interest, s) for s in self._targets("TRIGGERS", interest))
        return sorted(hits, key=lambda h: (h.strategy, h.interest))

    def query_experience_pathway(self, robot_id: str, context: str) -> list[ExperienceHit]:
        hits: list[ExperienceHit] = []
        for exp in self._targets("HAS_EXPERIENCE", robot_id):
            p = self._props(exp, "Experience")
            if p is None or p["context"] != context or p["outcome"] != "accepted":
                continue
            events = self._targets("OF_EVENT", exp)
            for s in self._targets("USED_STRATEGY", exp):
                hits.append(ExperienceHit(exp, events[0] if events else None, s, p["context"], p["outcome"]))
        return sorted(hits, key=lambda h: (h.strategy, h.experience))

    def count_declines(self, robot_id: str, context: str, strategy_ids: list[str]) -> dict[str, int]:
        wanted = set(strategy_ids)
        out: dict[str, int] = {}
        for exp in self._targets("HAS_EXPERIENCE", robot_id):
            p = self._props(exp, "Experience")
            if p is None or p["context"] != context or p["outcome"] != "declined":
                continue
            for s in self._targets("USED_STRATEGY", exp):
                if s in wanted:
                    out[s] = out.get(s, 0) + 1
        return dict(sorted(out.items()))

    def query_limits(self, state_ids: list[str], strategy_ids: list[str]) -> list[LimitRecord]:
        wanted = set(strategy_ids)
        out = [
            LimitRecord(state, s, self._rel_props[("LIMITS", state, s)]["level"])
            for state in sorted(set(state_ids))
            for s in self._targets("LIMITS", state)
            if s in wanted
        ]
        return sorted(out, key=lambda r: (r.strategy, r.state))

    # ------------------------------------------------------------------ enrichment

    def add_experience(self, exp: NewExperience) -> bool:
        with self._lock:
            return self._add_experience(exp)

    def _add_experience(self, exp: NewExperience) -> bool:
        if exp.id in self._nodes:
            if self._props(exp.id, "Experience") is None:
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
        self._nodes[exp.id] = ("Experience", props)
        self._add_rel("HAS_EXPERIENCE", exp.robot_id, exp.id)
        self._add_rel("OF_EVENT", exp.id, exp.event_type)
        self._add_rel("USED_STRATEGY", exp.id, exp.strategy_id)
        return True

    def set_robot_states(self, robot_id: str, state_ids: list[str]) -> list[str]:
        with self._lock:
            previous = self._targets("IN_STATE", robot_id)
            self._out[("IN_STATE", robot_id)] = set(state_ids)
            return previous

    # ------------------------------------------------------------------ administration

    def load(self, doc: GraphDocument, *, reset: bool = False) -> None:
        with self._lock:
            self._load(doc, reset=reset)

    def _load(self, doc: GraphDocument, *, reset: bool) -> None:
        if self._nodes and not reset:
            raise StoreNotEmptyError("the store already holds data; pass reset=True to replace it")
        self._nodes.clear()
        self._out.clear()
        self._rel_props.clear()
        for n in doc.nodes:
            self._nodes[n.id] = (n.label, dict(n.properties))
        for r in doc.relationships:
            self._add_rel(r.type, r.start, r.end, dict(r.properties))

    def counts(self) -> dict[str, int]:
        return self.document().counts()

    def document(self) -> GraphDocument:
        """The current graph, including enrichment writes."""
        nodes = [Node(label, ident, dict(p)) for ident, (label, p) in self._nodes.items()]
        rels = [
            Relationship(t, s, e, dict(self._rel_props.get((t, s, e), {})))
            for (t, s), ends in self._out.items()
            for e in ends
        ]
        return GraphDocument.build(nodes, rels)

    def close(self) -> None:
        return None
