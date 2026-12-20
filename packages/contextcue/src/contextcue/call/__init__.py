"""A hands-free voice call with the robot, in the browser.

One page: start the call, talk, and the robot answers out loud, sentence by
sentence; talk over it and it stops to listen. Each utterance goes through
:func:`contextcue.ui.session.call_turn`, the same session, engine and feedback as
the Gradio interface, which is mounted next to it as the operator's console.

Like the server and the interface, an adapter: the core never imports it.
"""

from contextcue.call.server import create_app, main, split_sentences

__all__ = ["create_app", "main", "split_sentences"]
