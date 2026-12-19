"""The Gradio interface: ``contextcue-ui``.

Four tabs:

- **Conversation**: the user's words go through the whole agent (LLM, OCC
  appraisal, engine, LLM choice and reply). This is also where a voice front end
  plugs in: whatever turns speech into text calls :func:`contextcue.ui.session.chat_turn`.
- **Manual situation**: event, user emotion and OCC variables set by hand, no LLM
  needed, compared with the graph's fixed emotion.
- **Robot profile**: goal priorities, standards, active states, reply language, LLM.
- **Feedback and experiences**: turns saved as Experience nodes.

The language switch re-labels the page in English or Italian.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from typing import Any

import gradio as gr

from contextcue.agent import GeminiClient, LLMClient
from contextcue.agent.llm import DEFAULT_GEMINI_MODEL
from contextcue.engine import Engine
from contextcue.seed import STATES
from contextcue.ui.i18n import LANGUAGES, t
from contextcue.ui.session import (
    DEGREES,
    EFFECTS,
    NO_EFFECT,
    PRIORITIES,
    Services,
    Session,
    apply_profile,
    build_frame,
    chat_turn,
    comparison_markdown,
    exchanges_json,
    experiences_rows,
    graph_states,
    interests_rows,
    manual_turn,
    new_session,
    record_feedback,
    robot_card,
    save_states,
    trace_markdown,
)
from contextcue.vocabulary import Activity, EmotionalLoad, Outcome

ACTIVITIES = [a.value for a in Activity]
STATE_IDS = [s["id"] for s in STATES]


class Labels:
    """Components whose text follows the language switch."""

    def __init__(self) -> None:
        self.items: list[tuple[Any, str, str]] = []

    def add(self, component: Any, key: str, attr: str = "label") -> Any:
        self.items.append((component, attr, key))
        return component

    def updates(self, lang: str) -> list[Any]:
        out = []
        for _comp, attr, key in self.items:
            kwargs: dict[str, Any] = {attr: t(lang, key)}
            out.append(gr.update(**kwargs))
        return out


def build_app(services: Services) -> gr.Blocks:
    base = new_session(services)
    cfg = base.config
    lab = Labels()
    en = "en"

    with gr.Blocks(title="ContextCue", analytics_enabled=False) as demo:
        session = gr.State(None)
        lang = gr.State(en)

        with gr.Row():
            with gr.Column(scale=4):
                lab.add(gr.Markdown(t(en, "title")), "title", "value")
                lab.add(gr.Markdown(t(en, "subtitle")), "subtitle", "value")
            language = lab.add(
                gr.Radio(list(LANGUAGES), value="English", label=t(en, "ui_language"), scale=1), "ui_language"
            )

        with gr.Tabs():
            # ---------------------------------------------------------------- conversation
            with lab.add(gr.Tab(t(en, "tab_chat")), "tab_chat"):
                lab.add(gr.Markdown(t(en, "chat_intro")), "chat_intro", "value")
                lab.add(gr.Markdown(t(en, "chat_no_llm"), visible=not services.llm_available), "chat_no_llm", "value")
                chatbot = lab.add(gr.Chatbot(label=t(en, "chatbot"), height=320), "chatbot")
                with gr.Row():
                    user_text = lab.add(
                        gr.Textbox(
                            label=t(en, "user_text"),
                            placeholder=t(en, "user_text_ph"),
                            scale=5,
                            interactive=services.llm_available,
                        ),
                        "user_text",
                    )
                    send = lab.add(
                        gr.Button(t(en, "send"), variant="primary", scale=1, interactive=services.llm_available),
                        "send",
                        "value",
                    )
                gr.Examples(
                    [
                        ["Oh no, the pill this morning... I completely forgot about it."],
                        ["My daughter just called, she can't come on Sunday anymore."],
                        ["Oggi mi sento un po' giù, mia figlia non mi chiama da giorni"],
                    ],
                    inputs=[user_text],
                )
                with gr.Row():
                    observations = lab.add(gr.Textbox(label=t(en, "observations"), lines=2), "observations")
                    chat_declined = lab.add(gr.CheckboxGroup(ACTIVITIES, label=t(en, "declined")), "declined")
                chat_expl = lab.add(gr.Textbox(label=t(en, "explanation"), lines=3, interactive=False), "explanation")
                with lab.add(gr.Accordion(t(en, "trace"), open=False), "trace"):
                    chat_trace = gr.Markdown()
                with lab.add(gr.Accordion(t(en, "llm_exchanges"), open=False), "llm_exchanges"):
                    chat_json = gr.JSON()
                clear = lab.add(gr.Button(t(en, "clear"), size="sm"), "clear", "value")
                chat_fb = _feedback_row(lab)

            # ---------------------------------------------------------------- manual
            with lab.add(gr.Tab(t(en, "tab_manual")), "tab_manual"):
                lab.add(gr.Markdown(t(en, "manual_intro")), "manual_intro", "value")
                with gr.Row():
                    m_event = lab.add(gr.Dropdown(cfg.event_ids, value=cfg.event_ids[0], label=t(en, "event")), "event")
                    m_target = lab.add(
                        gr.Dropdown(["", *ACTIVITIES], value="", label=t(en, "target_activity")), "target_activity"
                    )
                    m_emotion = lab.add(
                        gr.Dropdown(["", *cfg.emotions], value="", label=t(en, "user_emotion")), "user_emotion"
                    )
                lab.add(gr.Markdown(t(en, "goal_effects")), "goal_effects", "value")
                goal_inputs: list[Any] = []
                for g in cfg.goals:
                    with gr.Row():
                        gr.Markdown(f"**{g.name}**  \n`{g.id}`")
                        goal_inputs.append(lab.add(gr.Radio(EFFECTS, value=NO_EFFECT, label=t(en, "effect")), "effect"))
                        goal_inputs.append(
                            lab.add(gr.Radio(DEGREES, value="moderate", label=t(en, "degree")), "degree")
                        )
                with gr.Row():
                    m_prospect = lab.add(
                        gr.Radio(["current", "future"], value="current", label=t(en, "prospect")), "prospect"
                    )
                    m_likelihood = lab.add(
                        gr.Radio(["low", "medium", "high"], value="high", label=t(en, "likelihood")), "likelihood"
                    )
                with gr.Row():
                    m_fortune = lab.add(
                        gr.Radio(["neutral", "good", "bad"], value="neutral", label=t(en, "user_fortune")),
                        "user_fortune",
                    )
                    m_fortune_deg = lab.add(
                        gr.Radio(DEGREES, value="moderate", label=t(en, "user_fortune_degree")), "user_fortune_degree"
                    )
                    m_agent = lab.add(
                        gr.Radio(["environment", "user", "robot"], value="environment", label=t(en, "agent")), "agent"
                    )
                lab.add(gr.Markdown(t(en, "standards_title")), "standards_title", "value")
                std_ids = [s.id for s in cfg.standards]
                with gr.Row():
                    m_upheld = lab.add(gr.CheckboxGroup(std_ids, label=t(en, "upheld")), "upheld")
                    m_violated = lab.add(gr.CheckboxGroup(std_ids, label=t(en, "violated")), "violated")
                    m_jdeg = lab.add(
                        gr.Radio(DEGREES, value="moderate", label=t(en, "judgement_degree")), "judgement_degree"
                    )
                with gr.Row():
                    m_declined = lab.add(gr.CheckboxGroup(ACTIVITIES, label=t(en, "declined")), "declined")
                    m_use_llm = lab.add(
                        gr.Checkbox(False, label=t(en, "use_llm_manual"), interactive=services.llm_available),
                        "use_llm_manual",
                    )
                m_run = lab.add(gr.Button(t(en, "run"), variant="primary"), "run", "value")
                with lab.add(gr.Accordion(t(en, "comparison"), open=True), "comparison"):
                    m_cmp = gr.Markdown()
                m_reply = lab.add(gr.Textbox(label=t(en, "reply"), interactive=False), "reply")
                m_expl = lab.add(gr.Textbox(label=t(en, "explanation"), lines=3, interactive=False), "explanation")
                with lab.add(gr.Accordion(t(en, "trace"), open=False), "trace"):
                    m_trace = gr.Markdown()
                with lab.add(gr.Accordion(t(en, "llm_exchanges"), open=False), "llm_exchanges"):
                    m_json = gr.JSON()
                manual_fb = _feedback_row(lab)

            # ---------------------------------------------------------------- profile
            with lab.add(gr.Tab(t(en, "tab_profile")), "tab_profile"):
                lab.add(gr.Markdown(t(en, "profile_intro")), "profile_intro", "value")
                card = gr.Markdown(robot_card(services, base, en))
                lab.add(gr.Markdown(t(en, "goals_priority")), "goals_priority", "value")
                with gr.Row():
                    prio_inputs = [gr.Dropdown(PRIORITIES, value=g.priority, label=g.name) for g in cfg.goals]
                lab.add(gr.Markdown(t(en, "standards_edit")), "standards_edit", "value")
                std_table = lab.add(
                    gr.Dataframe(
                        value=[[s.id, s.description] for s in cfg.standards],
                        headers=["id", "description"],
                        datatype=["str", "str"],
                        type="array",
                        interactive=True,
                        label=t(en, "standards_table"),
                    ),
                    "standards_table",
                )
                with gr.Row():
                    p_states = lab.add(gr.CheckboxGroup(STATE_IDS, label=t(en, "states")), "states")
                    p_save_states = lab.add(gr.Button(t(en, "save_states"), size="sm"), "save_states", "value")
                with gr.Row():
                    p_lang = lab.add(
                        gr.Dropdown(["English", "Italian"], value=cfg.language, label=t(en, "reply_language")),
                        "reply_language",
                    )
                    p_short = lab.add(
                        gr.Slider(1, 10, value=cfg.shortlist_size, step=1, label=t(en, "shortlist")), "shortlist"
                    )
                with gr.Row():
                    p_llm = lab.add(
                        gr.Checkbox(
                            services.llm_available, label=t(en, "llm_choice"), interactive=services.llm_available
                        ),
                        "llm_choice",
                    )
                    p_model = lab.add(
                        gr.Textbox(services.default_model or DEFAULT_GEMINI_MODEL, label=t(en, "model")), "model"
                    )
                p_apply = lab.add(gr.Button(t(en, "apply"), variant="primary"), "apply", "value")
                p_msg = gr.Markdown()
                lab.add(
                    gr.Dataframe(
                        value=interests_rows(services, base),
                        headers=["interest", "strategy"],
                        type="array",
                        interactive=False,
                        label=t(en, "interests"),
                    ),
                    "interests",
                )

            # ---------------------------------------------------------------- experiences
            with lab.add(gr.Tab(t(en, "tab_experiences")), "tab_experiences"):
                exp_table = lab.add(
                    gr.Dataframe(
                        headers=["id", "event", "strategy", "context", "outcome"],
                        type="array",
                        interactive=False,
                        label=t(en, "experiences"),
                    ),
                    "experiences",
                )

        # -------------------------------------------------------------------- events

        def on_load() -> tuple[Session, list[str]]:
            s = new_session(services)
            return s, graph_states(services, s)

        demo.load(on_load, outputs=[session, p_states])

        def on_language(choice: str, s: Session | None) -> list[Any]:
            code = LANGUAGES.get(choice, "en")
            card_md = robot_card(services, s or base, code)
            return [code, gr.update(placeholder=t(code, "user_text_ph")), card_md, *lab.updates(code)]

        language.change(on_language, [language, session], [lang, user_text, card, *[c for c, _, _ in lab.items]])

        def on_chat(
            text: str, obs: str, declined: list[str], history: list[dict[str, Any]], s: Session, lng: str
        ) -> tuple[Any, ...]:
            history = list(history or [])
            if not text.strip():
                gr.Warning(t(lng, "msg_empty"))
                return history, text, gr.update(), gr.update(), gr.update(), s
            try:
                turn = chat_turn(services, s, text, obs, declined)
            except Exception as err:
                gr.Warning(t(lng, "msg_error", error=err))
                return history, text, gr.update(), gr.update(), gr.update(), s
            history += [{"role": "user", "content": text}, {"role": "assistant", "content": turn.reply}]
            return history, "", turn.explanation, trace_markdown(turn, lng), exchanges_json(turn), s

        chat_io = [user_text, observations, chat_declined, chatbot, session, lang]
        chat_out = [chatbot, user_text, chat_expl, chat_trace, chat_json, session]
        send.click(on_chat, chat_io, chat_out)
        user_text.submit(on_chat, chat_io, chat_out)
        clear.click(lambda: ([], "", "", None), outputs=[chatbot, chat_expl, chat_trace, chat_json])

        def on_manual(*args: Any) -> tuple[Any, ...]:
            (event, target, emotion, *rest) = args
            n = 2 * len(cfg.goals)
            goals_raw, rest = rest[:n], rest[n:]
            (prospect, likelihood, fortune, fortune_deg, agent, upheld, violated, jdeg, declined, use_llm, s, lng) = (
                rest
            )
            try:
                frame = build_frame(
                    s.config,
                    list(zip(goals_raw[0::2], goals_raw[1::2], strict=True)),
                    prospect,
                    likelihood,
                    fortune,
                    fortune_deg,
                    agent,
                    upheld or [],
                    violated or [],
                    jdeg,
                )
                turn, baseline = manual_turn(
                    services, s, event, target or None, emotion or None, frame, declined or [], bool(use_llm)
                )
            except Exception as err:
                gr.Warning(t(lng, "msg_error", error=err))
                return gr.update(), gr.update(), gr.update(), gr.update(), gr.update(), s
            return (
                comparison_markdown(turn, baseline, lng),
                turn.reply,
                turn.explanation,
                trace_markdown(turn, lng),
                exchanges_json(turn),
                s,
            )

        m_run.click(
            on_manual,
            [
                m_event,
                m_target,
                m_emotion,
                *goal_inputs,
                m_prospect,
                m_likelihood,
                m_fortune,
                m_fortune_deg,
                m_agent,
                m_upheld,
                m_violated,
                m_jdeg,
                m_declined,
                m_use_llm,
                session,
                lang,
            ],
            [m_cmp, m_reply, m_expl, m_trace, m_json, session],
        )

        def on_feedback(outcome: str, load: str, s: Session, lng: str) -> tuple[str, list[list[str]], Session]:
            try:
                msg = record_feedback(services, s, outcome, load, lng)
            except Exception as err:
                msg = t(lng, "msg_error", error=err)
            return msg, experiences_rows(s), s

        for outcome, load, btn, msg in (chat_fb, manual_fb):
            btn.click(on_feedback, [outcome, load, session, lang], [msg, exp_table, session])

        def on_apply(*args: Any) -> tuple[Any, ...]:
            n = len(cfg.goals)
            prios, (std_rows, states, reply_lang, short, use_llm, model, s, lng) = args[:n], args[n:]
            try:
                apply_profile(services, s, prios, _rows(std_rows), reply_lang, short, use_llm, model, states or [])
            except Exception as err:
                return t(lng, "msg_error", error=err), gr.update(), gr.update(), s
            ids = [x.id for x in s.config.standards]
            return (
                t(lng, "msg_profile_applied"),
                gr.update(choices=ids, value=[]),
                gr.update(choices=ids, value=[]),
                s,
            )

        p_apply.click(
            on_apply,
            [*prio_inputs, std_table, p_states, p_lang, p_short, p_llm, p_model, session, lang],
            [p_msg, m_upheld, m_violated, session],
        )

        def on_save_states(states: list[str], s: Session, lng: str) -> tuple[str, str, Session]:
            try:
                msg = save_states(services, s, states or [], lng)
            except Exception as err:
                msg = t(lng, "msg_error", error=err)
            return msg, robot_card(services, s, lng), s

        p_save_states.click(on_save_states, [p_states, session, lang], [p_msg, card, session])

    return demo  # type: ignore[no-any-return]


def _feedback_row(lab: Labels) -> tuple[Any, Any, Any, Any]:
    lab.add(gr.Markdown(t("en", "feedback_title")), "feedback_title", "value")
    with gr.Row():
        outcome = lab.add(gr.Radio([o.value for o in Outcome], value="accepted", label=t("en", "outcome")), "outcome")
        load = lab.add(
            gr.Radio([e.value for e in EmotionalLoad], value="positive", label=t("en", "emotional_load")),
            "emotional_load",
        )
        btn = lab.add(gr.Button(t("en", "save_feedback"), size="sm"), "save_feedback", "value")
    msg = gr.Markdown()
    return outcome, load, btn, msg


def _rows(value: Any) -> list[list[Any]]:
    """Dataframe input as a list of rows (array, or pandas if Gradio sends one)."""
    if value is None:
        return []
    if hasattr(value, "values") and hasattr(value, "columns"):
        return [list(r) for r in value.values.tolist()]
    return [list(r) for r in value]


def make_services(store: str | None = None, model: str | None = None, offline_demo: bool = False) -> Services:
    from contextcue.store import open_store

    env = dict(os.environ)
    if store:
        env["CONTEXTCUE_STORE"] = store
    engine = Engine(open_store(env))
    factory = None
    if offline_demo:
        from contextcue.agent.demo import scripted_llm

        demo_llm = scripted_llm()

        def factory(m: str | None) -> LLMClient:
            return demo_llm

    elif os.environ.get("GEMINI_API_KEY"):

        def factory(m: str | None) -> LLMClient:
            return GeminiClient(model=m)

    default = model or os.environ.get("CONTEXTCUE_GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
    return Services(engine=engine, llm_factory=factory, default_model=default)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="contextcue-ui", description="Gradio interface for ContextCue.")
    parser.add_argument("--store", choices=["memory", "neo4j"], default=None)
    parser.add_argument("--model", default=None, help="Gemini model (default: CONTEXTCUE_GEMINI_MODEL or built-in)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=7860)
    parser.add_argument("--share", action="store_true", help="create a temporary public link")
    parser.add_argument(
        "--offline-demo", action="store_true", help="scripted LLM that only knows the three demo sentences (no key)"
    )
    args = parser.parse_args(argv)
    app = build_app(make_services(args.store, args.model, args.offline_demo))
    app.launch(server_name=args.host, server_port=args.port, share=args.share, theme=gr.themes.Soft())
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
