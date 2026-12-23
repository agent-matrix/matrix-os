import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from matrix_os.brain_server import Identities, Ledger, make_server

# Synthetic credentials used only against loopback; never use in deployment.
TOKENS = {"owner": "o"*40, "claude-code": "e"*40, "dot": "q"*40, "other": "x"*40}
ROLES = {"owner": "operator", "claude-code": "engineer", "dot": "verifier", "other": "verifier"}
SPEC = json.dumps({n:{"role":ROLES[n], "token":t} for n,t in TOKENS.items()})
CREATE = {"id":"task-1","event_id":"create-1","goal":"verify the local fixture",
          "target":"example/repo","engineer":"claude-code","verifier":"dot"}
IMPLEMENT = {"event_id":"impl-1","commit":"a"*40,"summary":"local candidate"}
VERIFY = {"event_id":"qa-1","commit":"a"*40,"implementation_event":"impl-1",
          "outcome":"PASS","summary":"local fixture passed"}


class BrainTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "brain.sqlite3"
        self.ids = Identities(SPEC)
        self.ledger = Ledger(self.path, self.ids)
        self.server = make_server(self.ids, self.ledger, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = "http://127.0.0.1:" + str(self.server.server_address[1])

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def call(self, path, actor=None, payload=None):
        headers = {}
        if actor is not None:
            headers["Authorization"] = "Bearer " + TOKENS.get(actor, actor)
        data = None
        if payload is not None:
            data = json.dumps(payload).encode()
            headers["Content-Type"] = "application/json"
        request = Request(self.url+path, data=data, headers=headers)
        try:
            response = urlopen(request, timeout=3)
        except HTTPError as exc:
            response = exc
        with response:
            return response.status, json.loads(response.read())

    def create(self):
        return self.call("/v1/tasks","owner",CREATE)

    def test_locked_and_distinct_keys(self):
        self.assertEqual(Identities().entries, {})
        with self.assertRaises(ValueError):
            Identities(json.dumps({"a":{"role":"operator","token":"a"*40},
                                  "b":{"role":"engineer","token":"a"*40}}))

    def test_health_does_not_expose_tasks_or_identities(self):
        code, result = self.call("/api/health")
        self.assertEqual(code, 200)
        self.assertFalse(result["execution_enabled"])
        self.assertNotIn("owner",json.dumps(result))

    def test_no_execution_or_approval_endpoint(self):
        self.assertEqual(self.call("/api/run","owner",{"goal":"deploy","approve":True})[0],404)
        self.assertEqual(self.call("/v1/tasks","owner",{**CREATE,"approve":True})[0],400)

    def test_authentication(self):
        self.assertEqual(self.call("/v1/tasks")[0],401)
        self.assertEqual(self.call("/v1/tasks","bad")[0],401)

    def test_only_operator_creates(self):
        self.assertEqual(self.call("/v1/tasks","claude-code",CREATE)[0],403)
        self.assertEqual(self.create()[0],200)

    def test_distinct_roles(self):
        self.assertEqual(self.call("/v1/tasks","owner",
                                   {**CREATE,"verifier":"claude-code"})[0],400)

    def test_happy_path_and_persistence(self):
        self.assertEqual(self.create()[0],200)
        self.assertEqual(self.call("/v1/tasks/task-1/implementation","claude-code",IMPLEMENT)[1]["status"],"awaiting_qa")
        self.assertEqual(self.call("/v1/tasks/task-1/verification","dot",VERIFY)[1]["status"],"qa_passed")
        reopened = Ledger(self.path,self.ids)
        data = reopened.read(("owner","operator"),"task-1")
        self.assertEqual(data["status"],"qa_passed")
        self.assertEqual(len(data["events"]),3)
        self.assertEqual(data["evidence_trust"],"participant-reported")

    def test_participant_visibility(self):
        self.create()
        self.assertEqual(self.call("/v1/tasks/task-1","other")[0],404)
        self.assertEqual(self.call("/v1/tasks","other")[1]["tasks"],[])
        self.assertEqual(len(self.call("/v1/tasks","dot")[1]["tasks"]),1)

    def test_engineer_cannot_verify_self(self):
        self.create()
        self.call("/v1/tasks/task-1/implementation","claude-code",IMPLEMENT)
        self.assertEqual(self.call("/v1/tasks/task-1/verification","claude-code",VERIFY)[0],403)
        self.assertEqual(self.call("/v1/tasks/task-1/verification","other",VERIFY)[0],404)

    def test_wrong_commit_and_stale_verification(self):
        self.create()
        self.call("/v1/tasks/task-1/implementation","claude-code",IMPLEMENT)
        self.assertEqual(self.call("/v1/tasks/task-1/verification","dot",{**VERIFY,"commit":"b"*40})[0],409)
        self.assertEqual(self.call("/v1/tasks/task-1/verification","dot",{**VERIFY,"outcome":"FAIL"})[1]["status"],"needs_repair")
        self.call("/v1/tasks/task-1/implementation","claude-code",{**IMPLEMENT,"event_id":"impl-2","commit":"b"*40})
        self.assertEqual(self.call("/v1/tasks/task-1/verification","dot",{**VERIFY,"event_id":"qa-2"})[0],409)
        self.assertEqual(self.call("/v1/tasks/task-1/verification","dot",{**VERIFY,"event_id":"qa-3","commit":"b"*40,"implementation_event":"impl-2"})[1]["status"],"qa_passed")

    def test_idempotent_event_and_conflict(self):
        self.create()
        self.assertTrue(self.create()[1]["duplicate"])
        self.call("/v1/tasks/task-1/implementation","claude-code",IMPLEMENT)
        self.assertTrue(self.call("/v1/tasks/task-1/implementation","claude-code",IMPLEMENT)[1]["duplicate"])
        self.assertEqual(self.call("/v1/tasks/task-1/implementation","claude-code",{**IMPLEMENT,"summary":"different"})[0],409)
        self.assertEqual(len(self.call("/v1/tasks/task-1","owner")[1]["events"]),2)

    def test_blocked_and_cancel(self):
        self.create()
        self.call("/v1/tasks/task-1/implementation","claude-code",IMPLEMENT)
        self.assertEqual(self.call("/v1/tasks/task-1/verification","dot",{**VERIFY,"outcome":"BLOCKED"})[1]["status"],"qa_blocked")
        self.assertEqual(self.call("/v1/tasks/task-1/cancel","dot",{"event_id":"c","summary":"stop"})[0],403)
        self.assertEqual(self.call("/v1/tasks/task-1/cancel","owner",{"event_id":"c","summary":"stop"})[1]["status"],"cancelled")

    def test_invalid_commit(self):
        self.create()
        self.assertEqual(self.call("/v1/tasks/task-1/implementation","claude-code",{**IMPLEMENT,"commit":"abc123"})[0],400)


# Private HF Spaces use `Authorization` for the caller's HF token, so the
# gateway token can travel in `X-Matrix-Token` instead.
def _raw(self, path, headers):
    try:
        return urlopen(Request(self.url + path, headers=headers), timeout=3).status
    except HTTPError as exc:
        return exc.code


def _test_x_matrix_token_authenticates_alongside_a_foreign_bearer(self):
    headers = {"Authorization": "Bearer hf_platform_token_not_for_the_gateway",
               "X-Matrix-Token": TOKENS["owner"]}
    self.assertEqual(_raw(self, "/v1/tasks", headers), 200)


def _test_bad_x_matrix_token_is_rejected_even_with_a_valid_bearer(self):
    headers = {"Authorization": "Bearer " + TOKENS["owner"], "X-Matrix-Token": "wrong"}
    self.assertEqual(_raw(self, "/v1/tasks", headers), 401)


def _test_empty_x_matrix_token_is_rejected(self):
    self.assertEqual(_raw(self, "/v1/tasks", {"X-Matrix-Token": ""}), 401)


def _test_bearer_alone_still_works(self):
    self.assertEqual(_raw(self, "/v1/tasks", {"Authorization": "Bearer " + TOKENS["owner"]}), 200)


for _t in (_test_x_matrix_token_authenticates_alongside_a_foreign_bearer,
           _test_bad_x_matrix_token_is_rejected_even_with_a_valid_bearer,
           _test_empty_x_matrix_token_is_rejected, _test_bearer_alone_still_works):
    setattr(BrainTest, _t.__name__[1:], _t)
del _t


if __name__ == "__main__":
    unittest.main()
