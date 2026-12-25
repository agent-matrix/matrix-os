"""The Settings page: every service Matrix uses, what it is for, whether it answers and where to manage it.

Names of settings are shown, never their values.
"""
from __future__ import annotations

import os
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from . import brain_knowledge, brain_monitor
from .brain_systems import GITHUB, SPACES


def _turso(works):
    host = urlsplit(os.getenv("TURSO_DATABASE_URL", "")).hostname or ""
    owner = os.getenv("SPACE_ID", "").split("/")[0]
    label = host.split(".")[0]
    known = bool(re.fullmatch(r"[\w-]+", owner)) and label.endswith("-" + owner)   # Turso names hosts database-organization
    name = label[:-len(owner) - 1] if known else label
    state = ["bad", "Not set up"] if not host else ["ok", "Connected"] if works() else ["bad", "Problem"]
    return state, f"Database: {name}" if name else "", "https://app.turso.tech/" + (owner if known else "")


def _qdrant():
    if not brain_knowledge.configured():
        return ["bad", "Not set up"], ""
    try:
        info = brain_knowledge.call("GET", brain_knowledge.collection())
    except brain_knowledge.KnowledgeError:
        return ["bad", "Problem"], ""
    name = os.getenv("QDRANT_COLLECTION", "matrix-knowledge")
    return ["ok", "Connected"], f"Collection: {name}, {info['points_count'] if info else 0:,} passages"


def _langfuse():
    if not brain_monitor.configured():
        return ["bad", "Not set up"], "", "https://langfuse.com"
    project = brain_monitor.project()
    if not project:
        return ["bad", "Problem"], "", brain_monitor.base_url() or "https://langfuse.com"
    return ["ok", "Connected"], "Project: " + project["name"], project["url"]


def overview(database_works):
    """Groups of services. "system" names the live check of the Systems page that covers a service."""
    with ThreadPoolExecutor(max_workers=3) as pool:
        turso, qdrant, langfuse = pool.submit(_turso, database_works), pool.submit(_qdrant), pool.submit(_langfuse)
        (t_state, t_detail, t_url), (q_state, q_detail), (l_state, l_detail, l_url) = (
            turso.result(), qdrant.result(), langfuse.result())
    space = os.getenv("SPACE_ID", "")
    space = f"https://huggingface.co/spaces/{space}" if re.fullmatch(r"[\w.-]+/[\w.-]+", space) else SPACES + "/matrix-os"

    def item(name, about, url, detail="", state=None, system="", settings=()):
        return {"name": name, "about": about, "url": url, "detail": detail, "state": state, "system": system,
                "settings": list(settings)}
    return {"settings_url": space + "/settings", "groups": [
        {"name": "Storage and monitoring", "items": [
            item("Turso", "Keeps this dashboard's tasks, chats and saved servers.", t_url, t_detail, t_state,
                 settings=("TURSO_DATABASE_URL", "TURSO_AUTH_TOKEN")),
            item("Qdrant", "Holds the documents that the chat searches.", "https://cloud.qdrant.io", q_detail, q_state,
                 settings=("QDRANT_URL", "QDRANT_API_KEY")),
            item("Langfuse", "Records each AI answer: model, time and errors, " + (
                "with question and answer." if brain_monitor.stores_text() else "without its text."), l_url, l_detail, l_state,
                 settings=("LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")),
            item("Aiven", "Hosts the PostgreSQL database of the MatrixHub catalog.", "https://console.aiven.io", system="hub"),
        ]},
        {"name": "AI", "items": [
            item("OllaBridge", "Gateway to the AI models. Create and remove its keys here.", "https://api.ollabridge.com/admin",
                 system="ollabridge", settings=("OLLABRIDGE_API_KEY",)),
            item("Matrix AI", "Public chat, and the backup of this dashboard's chat.", SPACES + "/matrix-ai", system="matrix-ai"),
            item("MatrixLab", "Sandboxes for testing servers.", SPACES + "/matrixlab", system="matrixlab"),
        ]},
        {"name": "Hosting and code", "items": [
            item("Oracle Cloud", "The Ubuntu server that runs the Hub API.", "https://cloud.oracle.com", system="hub"),
            item("Vercel", "Hosts www.matrixhub.io.", "https://vercel.com", system="website"),
            item("Cloudflare", "Stands in front of api.matrixhub.io.", "https://dash.cloudflare.com"),
            item("Hugging Face", "Hosts this dashboard. Its settings hold the secrets.", space, settings=("HF_READ_TOKEN",)),
            item("GitHub", "Code, deployments and imports.", GITHUB),
            item("Docker Hub", "Stores the Hub's images.", "https://hub.docker.com/r/ruslanmv/matrix-hub"),
        ]},
    ]}
