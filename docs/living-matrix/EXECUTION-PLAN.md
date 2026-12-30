# Execution and acceptance

[Architecture](MASTER-ARCHITECTURE.md) · Proposed v1.0

## Gate sequence

The first deliverable is a contract, not all of LM-001. A dependency on LM-001 means its **A** fixture and identity rules. Closing **B** requires the integration checks below. This avoids a cycle. Wave numbers are review groups. Resolve dependencies within each wave according to the [map](REPOSITORY-MAP.md). No more than two active implementation workstreams for the pilot.

| Gate | Candidate work | Exit evidence |
|---|---|---|
| A · contract | LM-001 fixture and LM-015 enrollment policy | Schema-valid nominal example, rejected mutations, no implied production authority |
| B · first run | LM-002/003/004/007/008/009, LM-046 → LM-010, LM-016 → LM-014 → LM-006 | Policy and budget denial, isolated success, restart without duplicate effects, proof failure and recorded settlement |
| C · maintain | LM-047 and one consented candidate, LM-044 → LM-043 → LM-011 | Reproduced defect, bounded draft, independent replay, operator pause, approved retest |
| D · deliver | LM-023 → LM-024 → LM-025 → LM-041 → LM-042 | Clean offline export, tenant isolation, rollback demonstration and explicit approval boundary |
| E · scale | LM-012 after LM-026, then LM-032 experiment | Held-out paired results, resource totals, safety outcomes and a documented stop decision |

For each gate publish redacted evidence at a fixed revision. Operator sign-off is required before release. If a dependency is pending, a labeled stub may test the consumer only. A stub never closes an integration gate. Use the pinned public revision in [LM-046](https://github.com/ruslanmv/hello-mcp/pull/1) for the first stdio check.

## Repeatable local check

From the repository root with its Python dependencies installed, run the following offline. The fixture uses a fixed simulated clock. The values for grants, digests and evidence are illustrative.

```sh
python3 - <<'PY'
import copy, json
from pathlib import Path
from jsonschema import Draft202012Validator
from matrix_os.protocol_v2 import assert_transition, InvalidTransition
records = json.loads(Path("docs/living-matrix/fixtures/hello.json").read_text())
assert set(records) == {"run-envelope-v2","plan-ir-v2","policy-grant","budget-grant","work-graph-v1","evidence-bundle-v2"}
for name, record in records.items():
    schema = json.loads(Path("contracts", name + ".schema.json").read_text())
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    validator.validate(record)
    invalid = copy.deepcopy(record)
    del invalid[schema["required"][0]]
    assert not validator.is_valid(invalid)
step = records["plan-ir-v2"]["steps"][0]
node = records["work-graph-v1"]["nodes"][0]
proof = records["evidence-bundle-v2"]
assert step["capability"] == node["capability"] in records["policy-grant"]["allowed_capabilities"]
assert step["step_id"] == node["node_id"] == proof["step_evidence"][0]["step_id"]
assert all(step[key] == value for key, value in node["proof"].items())
assert proof["run_id"] == records["run-envelope-v2"]["run_id"]
assert {v["plan_id"] for v in records.values() if "plan_id" in v} == {"p1"}
stages = "created observing remembering discovering deliberating governing funding simulating compiling executing verifying evaluating learning completed".split()
for a,b in zip(stages,stages[1:]):
    assert_transition(a,b)
for a,b in [("completed","executing"),("executing","completed"),("governing","executing")]:
    try:
        assert_transition(a,b)
    except InvalidTransition:
        continue
    raise AssertionError((a,b))
print("fixture and stage checks passed")
PY
```

## Integration tests still required

- Revoke a grant between compile and submit. Assert zero worker effects and a reconciled reservation.
- Deliver the same receipt before and after restart. Assert one effect and one charge. A stale completion cannot reopen a cancelled run.
- A missing artifact, mismatched digest, empty checks or incomplete step coverage cannot become a pass even when structurally valid. Test a valid fail, an unknown verdict and a forged self-review.
- Restore a previous approved fixture and prove the same read succeeds without the new adapter. Run existing local-kernel and command tests separately. Preserve logs of unrun gates.
