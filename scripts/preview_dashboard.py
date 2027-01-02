#!/usr/bin/env python3
"""The dashboard with sample data, for work on the page: python scripts/preview_dashboard.py [port]

Sign in with forty times the letter o (operator), e (engineer) or q (verifier).
Nothing real is read or written, except that Systems shows live status and Chat
asks the public Matrix AI (or MATRIX_AI_URL, or OllaBridge when its key is set). SAMPLE_ACTIVITY=1 fills AI activity.
"""
import json
import os
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from matrix_os import brain_monitor
from matrix_os.brain_server import Identities, Ledger, make_server
os.environ["MATRIX_BRAIN_IDENTITIES"]=json.dumps({"operator":{"role":"operator","token":"o"*40},"claude-code":{"role":"engineer","token":"e"*40},"dot":{"role":"verifier","token":"q"*40}})
ids=Identities(os.environ["MATRIX_BRAIN_IDENTITIES"])
OP,EN,VE=("operator","operator"),("claude-code","engineer"),("dot","verifier")
db=Path(tempfile.mkdtemp())/"b.sqlite3"; L=Ledger(db,ids)
def task(i,goal,target,*steps):
    L.create(OP,{"id":i,"event_id":"c-"+i,"goal":goal,"target":target,"engineer":"claude-code","verifier":"dot"})
    for n,(k,o) in enumerate(steps):
        if k=="implementation": L.update(EN,i,k,{"event_id":f"i{n}-{i}","commit":"2dbeb8a1"*5,"summary":"Merge and publish now happen in one step. 15 tests pass."}); last=f"i{n}-{i}"
        else: L.update(VE,i,k,{"event_id":f"v{n}-{i}","commit":"2dbeb8a1"*5,"implementation_event":last,"outcome":o,"summary":"Four race scenarios run at this commit."})
task("race-031","Fix the race between two dashboard refreshes","agent-matrix/matrix-hub",("implementation",0),("verification","PASS"))
task("hub-search","Make catalog search answer within the 3 second limit","agent-matrix/matrix-hub, branch ultimate",("implementation",0))
task("xss","<img src=x onerror=document.title='pwned'> Check that labels are shown as text","example/repo",("implementation",0),("verification","FAIL"))
task("todo","Write the release notes","agent-matrix/matrix-hub")

if os.environ.get("SAMPLE_ACTIVITY"):
    import datetime
    now=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    fake={"configured":True,"traces":1284,"generations":1500,"errors":18,"error_rate":0.012,"latency_ms":{"p50":840,"p95":3100,"basis":"model calls"},"tokens":412000,"cost_usd":1.27,"truncated":False,"langfuse_url":"https://us.cloud.langfuse.com","generated_at":now,"recent":[{"trace_id":"t%d"%k,"name":"POST /v1/chat","start":now,"ms":900+k*200,"errors":1 if k==2 else 0,"models":["sample-model-a"],"url":"https://us.cloud.langfuse.com/x"} for k in range(6)],"models":[{"model":"sample-model-a","calls":1100},{"model":"sample-model-b","calls":400}]}
    brain_monitor.snapshot=lambda *a,**k:fake
port = int(sys.argv[1]) if len(sys.argv) > 1 else 7861
print(f"http://127.0.0.1:{port}  token: {'o' * 40}", flush=True)
make_server(ids, L, port=port).serve_forever()
