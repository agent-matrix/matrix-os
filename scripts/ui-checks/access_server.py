"""A dashboard with one saved fake SSH server, for access.cjs. Writes the matching throwaway key to the given file."""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ["MATRIX_TERMINAL_ALLOW_LOCAL"] = "1"
import paramiko  # noqa: E402

from matrix_os import brain_terminal  # noqa: E402
from matrix_os.brain_server import Identities, Ledger, make_server  # noqa: E402
from tests.test_brain_access import ExecSsh  # noqa: E402

key = paramiko.ECDSAKey.generate()
key.write_private_key_file(sys.argv[2])
ssh = ExecSsh(key)
os.environ["MATRIX_BRAIN_IDENTITIES"] = json.dumps({"operator": {"role": "operator", "token": "o" * 40},
                                                 "claude-code": {"role": "engineer", "token": "e" * 40}})
ids = Identities(os.environ["MATRIX_BRAIN_IDENTITIES"])
ledger = Ledger(Path(tempfile.mkdtemp()) / "b.sqlite3", ids)
with ledger.connection() as db:
    db.execute("INSERT INTO servers(id,owner,name,host,port,username,fingerprint) VALUES('s1','operator','Hub','127.0.0.1',?,'ubuntu',?)",
               (ssh.port, brain_terminal.host_key("127.0.0.1", ssh.port)["fingerprint"]))
make_server(ids, ledger, port=int(sys.argv[1])).serve_forever()
