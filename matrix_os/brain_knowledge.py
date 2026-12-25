"""Knowledge engine for the dashboard: Matrix Knowledge reads the sources, Qdrant searches them.

Sources are public GitHub repositories, websites and single pages. Their text
is cut into passages and stored in one Qdrant collection. Qdrant builds the
search vectors itself: keywords always (BM25 runs inside Qdrant), and meaning
too when the cluster offers Qdrant's inference service.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import sqlite3
import threading
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from . import brain_terminal

try:
    import httpx
    from matrix_knowledge import sources as readers
    from matrix_knowledge.chunker import chunk_file
except ImportError:  # the gateway also runs without the knowledge extra
    readers = None

KINDS = ("github", "website", "page")
MODEL, SIZE = "sentence-transformers/all-minilm-l6-v2", 384
WORDS = "qdrant/bm25"
MAX_PASSAGES = 20_000        # per source; a free cluster has 1 GB of memory
MAX_SECONDS = 1800
BATCH = 32
TIMEOUT = 60


class KnowledgeError(Exception):
    """A message for the operator; never contains the API key."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def configured():
    return bool(readers and os.getenv("QDRANT_URL") and os.getenv("QDRANT_API_KEY"))


def collection():
    return "/collections/" + quote(os.getenv("QDRANT_COLLECTION", "matrix-knowledge"), safe="")


def call(method, path, body=None):
    """One Qdrant request. Returns its result, or None for 404."""
    if not configured():
        raise KnowledgeError("The knowledge engine is not connected yet.", 409)
    request = Request(os.environ["QDRANT_URL"].strip().rstrip("/") + path, method=method,
                      data=None if body is None else json.dumps(body).encode(),
                      headers={"api-key": os.environ["QDRANT_API_KEY"].strip(), "Content-Type": "application/json",
                               "User-Agent": "matrix-os-dashboard/1.0"})
    try:
        with urlopen(request, timeout=TIMEOUT) as resp:
            return json.loads(resp.read(20_000_000))["result"]
    except HTTPError as exc:
        with exc:
            detail = exc.read(2000).decode(errors="replace")
        if exc.code == 404 and method == "GET":
            return None
        if exc.code in (401, 403):
            raise KnowledgeError("Qdrant refused the API key. Check QDRANT_API_KEY.", 502) from None
        try:
            detail = json.loads(detail)["status"]["error"]
        except (ValueError, KeyError, TypeError):
            detail = f"HTTP {exc.code}"
        raise KnowledgeError(f"Qdrant answered with an error: {str(detail)[:300]}", 502) from None
    except (URLError, OSError, ValueError, KeyError):
        raise KnowledgeError("Qdrant can't be reached. A free cluster is suspended after a week without use; "
                             "check it in the Qdrant console.", 502) from None


def check_source(kind, value):
    """The value in its standard form, or KnowledgeError."""
    value = value.strip()
    if kind == "github":
        value = re.sub(r"^https://github\.com/", "", value).strip("/").removesuffix(".git")
        if not re.fullmatch(r"[\w-]+(/[\w.-]+)?", value) or value.endswith(("/.", "/..")):
            raise KnowledgeError("Write a GitHub repository as owner/name, or an owner alone for all their public repositories.")
        return value
    if kind not in KINDS:
        raise KnowledgeError("Unknown kind of source.")
    parts = urlsplit(value if "://" in value else "https://" + value)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.port not in (None, 443):
        raise KnowledgeError("Use a public https address.")
    try:
        brain_terminal.resolve(parts.hostname, 443)
    except brain_terminal.TerminalError:
        raise KnowledgeError("That address could not be found, or it is private.") from None
    if kind == "website":
        return "https://" + parts.netloc
    return parts._replace(fragment="").geturl()


def documents(client, kind, value):
    if kind == "github":
        return readers.repositories(client, value)
    return readers.pages(client, value, single=kind == "page")


class Engine:
    """Sources in the ledger's database, passages in Qdrant. One source is read at a time."""

    def __init__(self, ledger):
        self.connection = ledger.connection
        self.busy = threading.Lock()
        self.current = None      # id of the source being read
        self.meaning = None      # does this cluster offer the meaning model?

    def _sources(self):
        with self.connection() as db:
            rows = db.execute("SELECT id,kind,value,status,note,documents,passages,synced_at "
                              "FROM knowledge_sources ORDER BY value").fetchall()
        out = []
        for r in rows:
            row = {k: r[k] for k in ("id", "kind", "value", "status", "note", "documents", "passages", "synced_at")}
            if row["status"] == "reading" and row["id"] != self.current:
                row.update(status="failed", note="Reading was interrupted by a restart. Read it again.")
            out.append(row)
        return out

    def _source(self, source_id):
        for row in self._sources():
            if row["id"] == source_id:
                return row
        raise KnowledgeError("That source no longer exists.", 404)

    def _set(self, source_id, **values):
        with self.connection() as db:
            db.execute(f"UPDATE knowledge_sources SET {','.join(k + '=?' for k in values)} WHERE id=?",
                       (*values.values(), source_id))

    def overview(self):
        out = {"configured": configured(), "available": readers is not None, "sources": self._sources(),
               "passages": None, "meaning": self.meaning, "problem": ""}
        if out["configured"]:
            try:
                info = call("GET", collection())
                out["passages"] = info["points_count"] if info else 0
                if info and self.meaning is None:
                    out["meaning"] = self._has_meaning()
            except KnowledgeError as exc:
                out["problem"] = str(exc)
        return out

    def add(self, kind, value):
        if not configured():
            raise KnowledgeError("The knowledge engine is not connected yet.", 409)
        value = check_source(kind, value)
        source_id = secrets.token_hex(8)
        with self.connection() as db:
            if db.execute("SELECT id FROM knowledge_sources WHERE kind=? AND value=?", (kind, value)).fetchone():
                raise KnowledgeError("That source is already in the list.", 409)
            db.execute("INSERT INTO knowledge_sources(id,kind,value,status) VALUES(?,?,?,'new')", (source_id, kind, value))
        try:
            self.read(source_id)
        except KnowledgeError as exc:   # another source is being read: this one can be read afterwards
            self._set(source_id, note=str(exc))
        return {"id": source_id}

    def remove(self, source_id):
        self._source(source_id)
        if self.current == source_id:
            raise KnowledgeError("This source is being read. Remove it when that has finished.", 409)
        if call("GET", collection()):
            self._delete({"must": [{"key": "source", "match": {"value": source_id}}]})
        with self.connection() as db:
            db.execute("DELETE FROM knowledge_sources WHERE id=?", (source_id,))
        return {"removed": True}

    def read(self, source_id):
        """Read a source again in the background."""
        source = self._source(source_id)
        if not self.busy.acquire(blocking=False):
            raise KnowledgeError("Another source is being read. Read this one when it has finished.", 409)
        try:
            self._prepare()
            self._set(source_id, status="reading", note="")
            self.current = source_id
            threading.Thread(target=self._run, args=(source,), daemon=True).start()
        except BaseException:
            self.current = None
            self.busy.release()
            raise
        return {"reading": True}

    def _run(self, source):
        try:
            result = self._read(source)
        except KnowledgeError as exc:
            result = {"status": "failed", "note": str(exc)}
        except Exception as exc:  # a source can fail in many ways; the operator sees which
            result = {"status": "failed", "note": f"The source could not be read ({type(exc).__name__}: {str(exc)[:200]})."}
        try:
            self._set(source["id"], **result)
        except (sqlite3.Error, OSError):
            pass   # shown as interrupted, which is true: the result is unknown
        finally:
            self.current = None
            self.busy.release()

    def _prepare(self):
        if not call("GET", collection()):
            call("PUT", collection(), {"vectors": {"meaning": {"size": SIZE, "distance": "Cosine", "on_disk": True}},
                                       "sparse_vectors": {"words": {"modifier": "idf"}}, "on_disk_payload": True})
            for field in ("source", "run"):
                call("PUT", collection() + "/index?wait=true", {"field_name": field, "field_schema": "keyword"})
        self.meaning = self._has_meaning()

    def _has_meaning(self):
        try:
            call("POST", collection() + "/points/query",
                 {"query": {"text": "test", "model": MODEL}, "using": "meaning", "limit": 1})
            return True
        except KnowledgeError as exc:
            if re.search("inference|model", str(exc), re.I):
                return False
            raise

    def _delete(self, where):
        call("POST", collection() + "/points/delete?wait=true", {"filter": where})

    def _read(self, source):
        run, batch, docs, passages, skipped, keep, full = secrets.token_hex(6), [], 0, 0, [], False, False
        end = time.monotonic() + MAX_SECONDS

        def flush():
            if batch:
                call("PUT", collection() + "/points?wait=true", {"points": batch})
                batch.clear()
        with httpx.Client(timeout=30, headers={"User-Agent": "matrix-knowledge"}) as client:
            for title, url, body in documents(client, source["kind"], source["value"]):
                if isinstance(body, readers.Skip):
                    skipped.append(f"{title}: {body.reason}")
                    keep = keep or body.keep
                    continue
                pieces = [c for c in chunk_file(url, body, chunk_lines=20, overlap=3) if c.text.strip()]
                if passages + len(pieces) > MAX_PASSAGES or time.monotonic() > end:
                    full = True
                    break
                docs += bool(pieces)
                for piece in pieces:
                    text = f"{title}\n{piece.text}"[:8000]
                    vector = {"words": {"text": text, "model": WORDS}}
                    if self.meaning:
                        vector["meaning"] = {"text": text, "model": MODEL}
                    batch.append({"id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{source['id']} {url} {piece.start_line}")),
                                  "vector": vector,
                                  "payload": {"source": source["id"], "run": run, "title": title, "url": url,
                                              "text": piece.text[:8000]}})
                    passages += 1
                    if len(batch) == BATCH:
                        flush()
            flush()
        if not docs:
            raise KnowledgeError("No readable text was found. " + "; ".join(skipped[:2])[:300])
        notes = []
        if full:
            notes.append(f"Only the first {passages:,} passages were read: this source is too large.")
        if keep:
            notes.append("Some parts could not be read; their earlier version was kept.")
        else:   # everything this run did not see is gone from the source
            self._delete({"must": [{"key": "source", "match": {"value": source["id"]}}],
                          "must_not": [{"key": "run", "match": {"value": run}}]})
        if skipped:
            notes.append(f"{len(skipped)} skipped, for example {skipped[0][:200]}.")
        return {"status": "ready", "note": " ".join(notes), "documents": docs, "passages": passages,
                "synced_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}

    def search(self, question, limit=5):
        if not call("GET", collection()):
            return []
        if self.meaning is None:
            self.meaning = self._has_meaning()
        words = {"query": {"text": question, "model": WORDS}, "using": "words"}
        body = {**words, "limit": limit * 4}
        if self.meaning:
            body = {"prefetch": [{**words, "limit": 20},
                                 {"query": {"text": question, "model": MODEL}, "using": "meaning", "limit": 20}],
                    "query": {"fusion": "rrf"}, "limit": limit * 4}
        hits, seen = [], set()
        for point in call("POST", collection() + "/points/query", {**body, "with_payload": True})["points"]:
            found = point["payload"]
            if found["url"] not in seen:   # the best passage of each document
                seen.add(found["url"])
                hits.append({k: found[k] for k in ("title", "url", "text")})
        return hits[:limit]
