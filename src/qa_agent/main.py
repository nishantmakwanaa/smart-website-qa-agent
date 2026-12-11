"""ASGI application entrypoint for uvicorn (`uvicorn qa_agent.main:app`)."""

from qa_agent.api.app import create_app

app = create_app()
