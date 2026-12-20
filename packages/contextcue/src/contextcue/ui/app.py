"""The Gradio interface: ``contextcue-ui``.

Four tabs:

- **Conversation**: the user's words go through the whole agent (LLM, OCC
  appraisal, engine, LLM choice and reply). This is also where a voice front end
  plugs in: whatever turns speech into text calls :func:`contextcue.ui.session.chat_turn`.
- **Manual situation**: event, user emotion and OCC variables set by hand, no LLM
  needed, compared with the graph's fixed emotion.
- **Robot profile**: goal priorities, standards, active states, reply language, LLM.
- **Experiences**: the reactions saved as Experience nodes.

Each tab with a result has the inputs on the left and the result on the right:
a short summary, the explanation, the feedback buttons and the full trace.
The language switch re-labels the page, and the robot's replies follow it.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import gradio as gr

from contextcue.agent import LLMClient, LLMUnavailableError, llm_from_env
from contextcue.agent.demo import SCENARIOS
from contextcue.agent.llm import DEFAULT_GEMINI_MODEL
from contextcue.engine import Engine
from contextcue.seed import STATES
from contextcue.ui.i18n import LANGUAGES, REPLY_LANGUAGE, t
from contextcue.ui.names import choices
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
    explanation_text,
    graph_states,
    interests_rows,
    localize_standards,
    manual_turn,
    new_session,
    record_feedback,
    robot_card,
    save_states,
    summary_markdown,
    trace_markdown,
)
from contextcue.vocabulary import Activity, EmotionalLoad, Outcome

ACTIVITIES = [a.value for a in Activity]
STATE_IDS = [s["id"] for s in STATES]
STATE_NAMES = {s["id"]: s["name"] for s in STATES}

CSS = """
.cc-muted, .cc-muted * {color: var(--body-text-color-subdued) !important}
.cc-summary {font-size: 1.06rem; line-height: 1.75}
.cc-summary strong {color: var(--color-accent)}
.cc-trace table {font-size: .95rem}
.cc-trace td, .cc-trace th {padding: 6px 10px !important}
.tab-container button, button[role="tab"] {font-size: 1.02rem !important; font-weight: 600}
.cc-goal {background: var(--block-background-fill); padding: 14px 16px !important; height: 100%;
          display: flex; align-items: center; font-size: 1.05rem}
footer {display: none !important}
"""

#: Readable system fonts (San Francisco on a Mac, Segoe UI on Windows); no download needed.
FONT = ("-apple-system", "BlinkMacSystemFont", "Segoe UI", "Inter", "Helvetica Neue", "Arial", "sans-serif")
FONT_MONO = ("ui-monospace", "SFMono-Regular", "Menlo", "Consolas", "monospace")


def make_theme() -> Any:
    """A high-contrast theme with larger text, for light and dark mode."""
    theme = gr.themes.Base(
        primary_hue="indigo",
        secondary_hue="indigo",
        neutral_hue="slate",
        text_size=gr.themes.sizes.text_lg,
        spacing_size=gr.themes.sizes.spacing_md,
        radius_size=gr.themes.sizes.radius_md,
        font=FONT,
        font_mono=FONT_MONO,
    )
    return theme.set(
        # page and blocks
        body_background_fill="#f6f7fb",
        body_background_fill_dark="#0b1220",
        block_background_fill="#ffffff",
        block_background_fill_dark="#162032",
        block_border_color="#d9dee8",
        block_border_color_dark="#2c3a52",
        border_color_primary="#d9dee8",
        border_color_primary_dark="#2c3a52",
        # text: dark on light, near white on dark
        body_text_color="#111827",
        body_text_color_dark="#eef2f8",
        body_text_color_subdued="#4b5563",
        body_text_color_subdued_dark="#b7c2d3",
        # labels as plain bold text instead of coloured badges
        block_label_background_fill="transparent",
        block_label_background_fill_dark="transparent",
        block_label_border_width="0px",
        block_label_text_color="#111827",
        block_label_text_color_dark="#eef2f8",
        block_label_text_size="1rem",
        block_label_text_weight="600",
        block_title_background_fill="transparent",
        block_title_background_fill_dark="transparent",
        block_title_text_color="#111827",
        block_title_text_color_dark="#eef2f8",
        block_title_text_size="1rem",
        block_title_text_weight="600",
        block_info_text_color="#4b5563",
        block_info_text_color_dark="#b7c2d3",
        # inputs
        input_background_fill="#ffffff",
        input_background_fill_dark="#0f192b",
        input_border_color="#c3cad6",
        input_border_color_dark="#3a4a66",
        input_text_size="1rem",
        # radio and checkbox chips
        checkbox_label_background_fill="#f1f3f8",
        checkbox_label_background_fill_dark="#1f2b42",
        checkbox_label_text_color="#111827",
        checkbox_label_text_color_dark="#eef2f8",
        checkbox_label_text_size="1rem",
        checkbox_label_background_fill_selected="*primary_600",
        checkbox_label_background_fill_selected_dark="*primary_500",
        checkbox_label_text_color_selected="#ffffff",
        checkbox_label_text_color_selected_dark="#ffffff",
        # buttons
        button_primary_background_fill="*primary_600",
        button_primary_background_fill_dark="*primary_500",
        button_primary_text_color="#ffffff",
        button_primary_text_color_dark="#ffffff",
        button_secondary_background_fill="#e8ebf2",
        button_secondary_background_fill_dark="#24324b",
        button_secondary_text_color="#111827",
        button_secondary_text_color_dark="#eef2f8",
        button_small_text_size="0.95rem",
        button_medium_text_size="1rem",
        # text blocks, tables, chat
        prose_text_size="1rem",
        chatbot_text_size="1.05rem",
        table_text_color="#111827",
        table_text_color_dark="#eef2f8",
        table_border_color="#d9dee8",
        table_border_color_dark="#2c3a52",
        table_even_background_fill="#ffffff",
        table_even_background_fill_dark="#162032",
        table_odd_background_fill="#f6f7fb",
        table_odd_background_fill_dark="#1b2740",
        color_accent_soft="*primary_50",
        color_accent_soft_dark="#24324b",
    )


@dataclass
class _Entry:
    component: Any
    label: str | None = None  # i18n key of the label
    value: str | None = None  # i18n key of the value (Markdown text, button text)
    choices: Callable[[str], list[tuple[str, str]]] | None = None
    text: Callable[[str], str] | None = None  # value computed from the language
    label_fn: Callable[[str], str] | None = None  # label computed from the language


class Labels:
    """Components whose text follows the language switch."""

    def __init__(self) -> None:
        self.entries: list[_Entry] = []

    def add(self, component: Any, label: str | None = None, **kw: Any) -> Any:
        self.entries.append(_Entry(component, label, **kw))
        return component

    @property
    def components(self) -> list[Any]:
        return [e.component for e in self.entries]

    def updates(self, lang: str) -> list[Any]:
        out = []
        for e in self.entries:
            kw: dict[str, Any] = {}
            if e.label:
                kw["label"] = t(lang, e.label)
            if e.label_fn:
                kw["label"] = e.label_fn(lang)
            if e.value:
                kw["value"] = t(lang, e.value)
            if e.text:
                kw["value"] = e.text(lang)
            if e.choices:
                kw["choices"] = e.choices(lang)
            out.append(gr.update(**kw))
        return out


def _opts(
    kind: str, ids: list[str], names: dict[str, str] | None = None, empty: bool = False
) -> Callable[[str], list[tuple[str, str]]]:
    """Translated choices for ``ids``; ``ids`` and ``names`` are read at call time, so they can change."""

    def make(lang: str) -> list[tuple[str, str]]:
        out = choices(kind, ids, lang, names)
        return [("-", ""), *out] if empty else out

    return make


def _md(lab: Labels, key: str, **kw: Any) -> Any:
    return lab.add(gr.Markdown(t("en", key), **kw), value=key)


def build_app(services: Services) -> gr.Blocks:
    base = new_session(services)
    cfg = base.config
    lab = Labels()
    en = "en"
    event_names = {e.id: e.name for e in cfg.events}
    std_names: dict[str, str] = {s.id: s.description for s in cfg.standards}
    std_ids: list[str] = [s.id for s in cfg.standards]

    opts = _opts

    def radio(kind: str, ids: list[str], value: str, label: str, **kw: Any) -> Any:
        c = opts(kind, ids)
        return lab.add(gr.Radio(c(en), value=value, label=t(en, label), **kw), label, choices=c)

    with gr.Blocks(title="ContextCue", analytics_enabled=False) as demo:
        session = gr.State(None)
        lang = gr.State(en)

        with gr.Row(equal_height=True):
            with gr.Column(scale=5):
                _md(lab, "title")
                _md(lab, "subtitle", elem_classes=["cc-muted"])
            language = lab.add(
                gr.Dropdown(list(LANGUAGES), value="English", label=t(en, "ui_language"), scale=1, min_width=140),
                "ui_language",
            )

        with gr.Tabs():
            # ================================================================ conversation
            with lab.add(gr.Tab(t(en, "tab_chat")), "tab_chat"):
                if not services.llm_available:
                    _md(lab, "chat_no_llm", container=True, padding=True)
                with gr.Row():
                    with gr.Column(scale=3):
                        chatbot = lab.add(gr.Chatbot(label=t(en, "chatbot"), height=360), "chatbot")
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
                                gr.Button(
                                    t(en, "send"),
                                    variant="primary",
                                    scale=1,
                                    min_width=90,
                                    interactive=services.llm_available,
                                ),
                                value="send",
                            )
                        _md(lab, "examples")
                        with gr.Row():
                            ex_buttons = []
                            for sc in SCENARIOS:
                                ex_buttons.append(
                                    lab.add(
                                        gr.Button(sc.text, size="sm", interactive=services.llm_available),
                                        text=lambda lg, sc=sc: sc.text_it if lg == "it" else sc.text,
                                    )
                                )
                        with lab.add(gr.Accordion(t(en, "options"), open=False), "options"):
                            observations = lab.add(gr.Textbox(label=t(en, "observations"), lines=2), "observations")
                            act = opts("activity", ACTIVITIES)
                            chat_declined = lab.add(
                                gr.CheckboxGroup(act(en), label=t(en, "declined")), "declined", choices=act
                            )
                        clear = lab.add(gr.Button(t(en, "clear"), size="sm", variant="secondary"), value="clear")
                    with gr.Column(scale=2):
                        chat_res = _result_panel(lab)
                _trace_panel(lab, chat_res)

            # ================================================================ manual
            with lab.add(gr.Tab(t(en, "tab_manual")), "tab_manual"):
                with gr.Row():
                    with gr.Column(scale=3):
                        _md(lab, "step_situation")
                        with gr.Group():
                            ev_opts = opts("event", cfg.event_ids, event_names)
                            m_event = lab.add(
                                gr.Dropdown(ev_opts(en), value="user_missed_medication", label=t(en, "event")),
                                "event",
                                choices=ev_opts,
                            )
                            with gr.Row():
                                ta_opts = opts("activity", ACTIVITIES, empty=True)
                                m_target = lab.add(
                                    gr.Dropdown(ta_opts(en), value="", label=t(en, "target_activity")),
                                    "target_activity",
                                    choices=ta_opts,
                                )
                                em_opts = opts("emotion", cfg.emotions, empty=True)
                                m_emotion = lab.add(
                                    gr.Dropdown(em_opts(en), value="apprehension", label=t(en, "user_emotion")),
                                    "user_emotion",
                                    choices=em_opts,
                                )
                            act = opts("activity", ACTIVITIES)
                            m_declined = lab.add(
                                gr.CheckboxGroup(act(en), label=t(en, "declined")), "declined", choices=act
                            )

                        _md(lab, "step_appraisal")
                        _md(lab, "goals_help", elem_classes=["cc-muted"])
                        goal_inputs: list[Any] = []
                        with gr.Group():
                            for g in cfg.goals:
                                with gr.Row(equal_height=True):
                                    lab.add(
                                        gr.Markdown(
                                            f"**{choices('goal', [g.id], 'en')[0][0]}**",
                                            elem_classes=["cc-goal"],
                                            min_width=120,
                                        ),
                                        text=lambda lg, g=g: f"**{choices('goal', [g.id], lg)[0][0]}**",
                                    )
                                    goal_inputs.append(radio("value", EFFECTS, NO_EFFECT, "effect", scale=2))
                                    goal_inputs.append(radio("value", DEGREES, "moderate", "degree", scale=2))
                        with gr.Group():
                            with gr.Row():
                                m_prospect = radio("value", ["current", "future"], "current", "prospect")
                                m_likelihood = radio("value", ["low", "medium", "high"], "high", "likelihood")
                            with gr.Row():
                                m_fortune = radio("value", ["neutral", "good", "bad"], "neutral", "user_fortune")
                                m_fortune_deg = radio("value", DEGREES, "moderate", "user_fortune_degree")
                        with gr.Group():
                            m_agent = radio("value", ["environment", "user", "robot"], "environment", "agent")
                            with gr.Row():
                                st_opts = opts("standard", std_ids, std_names)
                                m_upheld = lab.add(
                                    gr.CheckboxGroup(st_opts(en), label=t(en, "upheld")), "upheld", choices=st_opts
                                )
                                m_violated = lab.add(
                                    gr.CheckboxGroup(st_opts(en), label=t(en, "violated")), "violated", choices=st_opts
                                )
                            m_jdeg = radio("value", DEGREES, "moderate", "judgement_degree")

                        _md(lab, "step_run")
                        with gr.Row(equal_height=True):
                            m_use_llm = lab.add(
                                gr.Checkbox(False, label=t(en, "use_llm_manual"), interactive=services.llm_available),
                                "use_llm_manual",
                            )
                            m_run = lab.add(gr.Button(t(en, "run"), variant="primary"), value="run")
                    with gr.Column(scale=2):
                        _md(lab, "comparison")
                        m_cmp = gr.Markdown()
                        man_res = _result_panel(lab)
                _trace_panel(lab, man_res)

            # ================================================================ profile
            with lab.add(gr.Tab(t(en, "tab_profile")), "tab_profile"):
                _md(lab, "profile_intro", elem_classes=["cc-muted"])
                with gr.Row():
                    with gr.Column():
                        _md(lab, "sec_robot")
                        card = gr.Markdown(robot_card(services, base, en), container=True, padding=True)
                        _md(lab, "sec_goals")
                        prio_inputs = []
                        with gr.Row():
                            for g in cfg.goals:
                                pr = opts("value", PRIORITIES)
                                prio_inputs.append(
                                    lab.add(
                                        gr.Dropdown(pr(en), value=g.priority, label=choices("goal", [g.id], en)[0][0]),
                                        choices=pr,
                                        label_fn=lambda lg, g=g: choices("goal", [g.id], lg)[0][0],
                                    )
                                )
                        _md(lab, "sec_states")
                        stt = opts("state", STATE_IDS, STATE_NAMES)
                        p_states = lab.add(gr.CheckboxGroup(stt(en), label=t(en, "states")), "states", choices=stt)
                        p_save_states = lab.add(gr.Button(t(en, "save_states"), size="sm"), value="save_states")
                    with gr.Column():
                        _md(lab, "sec_standards")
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
                        _md(lab, "sec_settings")
                        with gr.Row():
                            p_lang = lab.add(
                                gr.Dropdown(
                                    [("English", "English"), ("Italiano", "Italian")],
                                    value=cfg.language,
                                    label=t(en, "reply_language"),
                                ),
                                "reply_language",
                            )
                            p_short = lab.add(
                                gr.Slider(1, 10, value=cfg.shortlist_size, step=1, label=t(en, "shortlist")),
                                "shortlist",
                            )
                        with gr.Row(equal_height=True):
                            p_llm = lab.add(
                                gr.Checkbox(
                                    services.llm_available,
                                    label=t(en, "llm_choice"),
                                    interactive=services.llm_available,
                                ),
                                "llm_choice",
                            )
                            p_model = lab.add(
                                gr.Textbox(services.default_model or DEFAULT_GEMINI_MODEL, label=t(en, "model")),
                                "model",
                            )
                if services.llm_available:
                    chain = services.llm(services.default_model)
                    lab.add(
                        gr.Markdown(f"{t(en, 'llm_active')}: `{chain.name if chain else '-'}`"),
                        text=lambda lg, c=(chain.name if chain else "-"): f"{t(lg, 'llm_active')}: `{c}`",
                    )
                p_apply = lab.add(gr.Button(t(en, "apply"), variant="primary"), value="apply")
                p_msg = gr.Markdown()
                with lab.add(gr.Accordion(t(en, "interests"), open=False), "interests"):
                    p_interests = gr.Dataframe(
                        value=interests_rows(services, base, en),
                        headers=[t(en, "col_interest"), t(en, "col_strategy")],
                        type="array",
                        interactive=False,
                        show_label=False,
                    )

            # ================================================================ experiences
            with lab.add(gr.Tab(t(en, "tab_experiences")), "tab_experiences"):
                _md(lab, "experiences_intro", elem_classes=["cc-muted"])
                exp_table = lab.add(
                    gr.Dataframe(
                        headers=[t(en, k) for k in ("col_event", "col_strategy", "col_outcome", "col_id")],
                        type="array",
                        interactive=False,
                        label=t(en, "experiences"),
                    ),
                    "experiences",
                )

        # ==================================================================== events

        def on_load() -> tuple[Session, list[str]]:
            s = new_session(services)
            return s, graph_states(services, s)

        demo.load(on_load, outputs=[session, p_states])

        def on_language(choice: str, s: Session | None) -> list[Any]:
            code = LANGUAGES.get(choice, "en")
            s = s or new_session(services)
            reply_lang = REPLY_LANGUAGE[code]
            s.config = s.config.model_copy(update={"language": reply_lang})
            return [
                code,
                s,
                gr.update(placeholder=t(code, "user_text_ph")),
                robot_card(services, s, code),
                gr.update(value=reply_lang),
                gr.update(value=localize_standards(s, code)),
                gr.update(
                    value=interests_rows(services, s, code), headers=[t(code, "col_interest"), t(code, "col_strategy")]
                ),
                gr.update(
                    value=experiences_rows(s, code),
                    headers=[t(code, k) for k in ("col_event", "col_strategy", "col_outcome", "col_id")],
                ),
                *_rendered(s, code),
                *lab.updates(code),
            ]

        def _rendered(s: Session, code: str) -> list[Any]:
            empty = t(code, "result_empty")
            chat = results(s.last_chat, code) if s.last_chat else (empty, "", "", gr.update())
            if s.last_manual:
                turn, baseline = s.last_manual
                manual = (comparison_markdown(turn, baseline, code), *results(turn, code))
            else:
                manual = ("", empty, "", "", gr.update())
            return [*chat[:3], *manual[:4]]

        language.change(
            on_language,
            [language, session],
            [
                lang,
                session,
                user_text,
                card,
                p_lang,
                std_table,
                p_interests,
                exp_table,
                chat_res.summary,
                chat_res.explanation,
                chat_res.trace,
                m_cmp,
                man_res.summary,
                man_res.explanation,
                man_res.trace,
                *lab.components,
            ],
        )

        def results(turn: Any, lng: str) -> tuple[str, str, str, Any]:
            return (
                summary_markdown(turn, lng),
                explanation_text(turn, lng),
                trace_markdown(turn, lng),
                exchanges_json(turn),
            )

        def on_chat(
            text: str, obs: str, declined: list[str], history: list[dict[str, Any]], s: Session, lng: str
        ) -> tuple[Any, ...]:
            history = list(history or [])
            keep = (gr.update(),) * 6
            if not (text or "").strip():
                gr.Warning(t(lng, "msg_empty"))
                return (history, text, *keep, s)
            try:
                turn = chat_turn(services, s, text, obs or "", declined or [])
            except Exception as err:
                gr.Warning(_error_message(err, lng))
                return (history, text, *keep, s)
            s.last_chat = turn
            history += [{"role": "user", "content": text}, {"role": "assistant", "content": turn.reply}]
            shown = gr.update(visible=turn.strategy is not None)
            return (history, "", *results(turn, lng), shown, "", s)

        chat_io = [user_text, observations, chat_declined, chatbot, session, lang]
        chat_out = [
            chatbot,
            user_text,
            chat_res.summary,
            chat_res.explanation,
            chat_res.trace,
            chat_res.json,
            chat_res.feedback,
            chat_res.message,
            session,
        ]
        send.click(on_chat, chat_io, chat_out)
        user_text.submit(on_chat, chat_io, chat_out)
        for i, b in enumerate(ex_buttons):
            sc = SCENARIOS[i]
            b.click(lambda lg, sc=sc: sc.text_it if lg == "it" else sc.text, [lang], [user_text])

        def on_clear(lg: str) -> tuple[Any, ...]:
            return [], t(lg, "result_empty"), "", "", None, gr.update(visible=False)

        clear.click(
            on_clear,
            [lang],
            [chatbot, chat_res.summary, chat_res.explanation, chat_res.trace, chat_res.json, chat_res.feedback],
        )

        def on_manual(*args: Any) -> tuple[Any, ...]:
            (event, target, emotion, declined, *rest) = args
            n = 2 * len(cfg.goals)
            goals_raw, rest = rest[:n], rest[n:]
            (prospect, likelihood, fortune, fortune_deg, agent, upheld, violated, jdeg, use_llm, s, lng) = rest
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
                gr.Warning(_error_message(err, lng))
                return (gr.update(),) * 7 + (s,)
            s.last_manual = (turn, baseline)
            shown = gr.update(visible=turn.strategy is not None)
            return (comparison_markdown(turn, baseline, lng), *results(turn, lng), shown, "", s)

        m_run.click(
            on_manual,
            [
                m_event,
                m_target,
                m_emotion,
                m_declined,
                *goal_inputs,
                m_prospect,
                m_likelihood,
                m_fortune,
                m_fortune_deg,
                m_agent,
                m_upheld,
                m_violated,
                m_jdeg,
                m_use_llm,
                session,
                lang,
            ],
            [
                m_cmp,
                man_res.summary,
                man_res.explanation,
                man_res.trace,
                man_res.json,
                man_res.feedback,
                man_res.message,
                session,
            ],
        )

        def on_feedback(outcome: str, load: str, s: Session, lng: str) -> tuple[str, list[list[str]], Session]:
            try:
                msg = record_feedback(services, s, outcome, load, lng)
            except Exception as err:
                msg = t(lng, "msg_error", error=err)
            return msg, experiences_rows(s, lng), s

        for res in (chat_res, man_res):
            res.save.click(on_feedback, [res.outcome, res.load, session, lang], [res.message, exp_table, session])

        def on_apply(*args: Any) -> tuple[Any, ...]:
            n = len(cfg.goals)
            prios, (rows, states, reply_lang, short, use_llm, model, s, lng) = args[:n], args[n:]
            try:
                apply_profile(services, s, prios, _rows(rows), reply_lang, short, use_llm, model, states or [])
            except Exception as err:
                return t(lng, "msg_error", error=err), gr.update(), gr.update(), s
            std_ids[:] = [x.id for x in s.config.standards]
            std_names.clear()
            std_names.update({x.id: x.description for x in s.config.standards})
            new = choices("standard", std_ids, lng, std_names)
            return t(lng, "msg_profile_applied"), gr.update(choices=new, value=[]), gr.update(choices=new, value=[]), s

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


@dataclass
class _Result:
    summary: Any
    explanation: Any
    outcome: Any
    load: Any
    save: Any
    message: Any
    trace: Any
    json: Any
    feedback: Any


def _result_panel(lab: Labels) -> _Result:
    en = "en"
    _md(lab, "result")
    summary = gr.Markdown(t(en, "result_empty"), container=True, padding=True, elem_classes=["cc-summary"])
    explanation = lab.add(gr.Textbox(label=t(en, "explanation"), lines=4, interactive=False), "explanation")
    with gr.Column(visible=False) as feedback:
        _md(lab, "feedback_title")
        with gr.Group():
            oc = _opts("value", [o.value for o in Outcome])
            outcome = lab.add(gr.Radio(oc(en), value="accepted", label=t(en, "outcome")), "outcome", choices=oc)
            el = _opts("value", [e.value for e in EmotionalLoad])
            load = lab.add(
                gr.Radio(el(en), value="positive", label=t(en, "emotional_load")), "emotional_load", choices=el
            )
        save = lab.add(gr.Button(t(en, "save_feedback"), variant="secondary"), value="save_feedback")
        message = gr.Markdown()
    return _Result(summary, explanation, outcome, load, save, message, None, None, feedback)


def _trace_panel(lab: Labels, res: _Result) -> None:
    """Full-width trace under the two columns: its tables need the room."""
    en = "en"
    with lab.add(gr.Accordion(t(en, "trace"), open=False), "trace"):
        res.trace = gr.Markdown(elem_classes=["cc-trace"])
    with lab.add(gr.Accordion(t(en, "llm_exchanges"), open=False), "llm_exchanges"):
        res.json = gr.JSON()


def _error_message(err: Exception, lang: str) -> str:
    """A readable message for the user, with a clear one for provider outages and limits."""
    if isinstance(err, LLMUnavailableError):
        return t(lang, "msg_llm_quota" if err.kind == "quota" else "msg_llm_busy")
    return t(lang, "msg_error", error=err)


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
    factory: Callable[[str | None], LLMClient] | None = None
    if offline_demo:
        from contextcue.agent.demo import scripted_llm

        demo_llm = scripted_llm()

        def factory(m: str | None) -> LLMClient:
            return demo_llm

    elif llm_from_env() is not None:

        def factory(m: str | None) -> LLMClient:
            llm = llm_from_env(gemini_model=m)
            assert llm is not None
            return llm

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
    app.launch(server_name=args.host, server_port=args.port, share=args.share, theme=make_theme(), css=CSS)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
