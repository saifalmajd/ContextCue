"""Gradio interface for ContextCue (``pip install "contextcue[ui]"``, then ``contextcue-ui``).

The behaviour lives in :mod:`contextcue.ui.session`, which does not import
Gradio, so it can be tested and reused (for example by a voice front end).
The core never imports this package.
"""
