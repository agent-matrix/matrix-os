# Run the Living Matrix pilot end to end

One approved call of the pinned `hello` tool, checked independently, then one seeded failure repaired with a person's approval. Everything runs on one machine, on loopback. It is off by default and is not a deployment. The public Matrix OS Space does not run it.

## What really happens

| Step | Component | What it does |
|---|---|---|
| 1 | Matrix OS | Builds the one fixed plan. No goal or command is accepted from a request |
| 2 | Guardian | Grants it only after recording the person who approved, and authorizes the exact task twice |
| 3 | Treasury | Reserves one unit, lets the worker claim it once and settles the confirmed usage |
| 4 | Architect | Compiles the graph under that grant, records it and verifies it again before dispatch |
| 5 | Runtime | Keeps the durable workflow record |
| 6 | Hive driver | Admits the task after reading every authority itself. Native Hive dispatch stays disabled |
| 7 | MatrixLab | Makes the single call without network, keeps a private record and judges it |
| 8 | Matrix OS | Decides the verdict, settles, traces the run in Langfuse and waits for a person |

A pass is a calibration of the pinned fixture. It never marks a release as tested or publishable.

## Start the services

Check out the sibling repositories at `ultimate`, build Runtime with `go build -o bin/matrix-runtime ./cmd/matrix-runtime`, and create a Python 3.11 or 3.12 environment with `fastapi uvicorn jsonschema pyyaml requests structlog opentelemetry-api opentelemetry-sdk opentelemetry-exporter-otlp pydantic-settings httpx sse-starlette mcp==1.12.4 pydantic==2.13.5`. Then set the variables named at the top of [`scripts/pilot_stack.py`](../scripts/pilot_stack.py) and run

```sh
python scripts/pilot_stack.py --dir /private/pilot
```

It writes `/private/pilot/pilot.env` with a separate random token for each service. Create `/private/pilot/STOP` to refuse new work at once.

## Approve a run

In a second terminal, load that file and use either the dashboard or the command line.

```sh
set -a; . /private/pilot/pilot.env; set +a
python -m matrix_os pilot describe
python -m matrix_os pilot run --reviewer YOUR_NAME
python -m matrix_os pilot accept RUN_ID --reviewer YOUR_NAME
python -m matrix_os pilot export RUN_ID
```

In the dashboard, open **Runs** as the operator. Your sign-in name is recorded as the reviewer. If a reply is lost, the run says **Needs reconciliation**. `python -m matrix_os pilot resume RUN_ID` reads the durable records again and never repeats the call.

## Break it on purpose and repair it

[`scripts/repair_demo.py`](../scripts/repair_demo.py) works on a private copy of hello-mcp. It seeds a wrong greeting, lets Maintainer count two separate failures, asks Matrix AI for a one-line fix, and passes it through GitPilot's scope check, SelfRepair's gate and LangReplay's verdict. Then it stops.

```sh
python scripts/repair_demo.py propose --consent-by YOUR_NAME
python scripts/repair_demo.py finish
```

Between the two commands, approve or reject the exact patch on the **Runs** page. `finish` applies an approved patch to the private copy and checks it again. Nothing is pushed.

## Show the result in the Hub and on the website

On the same machine, [matrixhub-db](https://github.com/agent-matrix/matrixhub-db/blob/ultimate/docs/snapshot-reconciliation.md) can load an exported, accepted run into a local database. The Hub then reports `evidence.status: verified` for that exact release, and the docs chat shows it. This is a local review. Production shows no calibration.

## Limits

- The plan is fixed, so this does not show model planning.
- The observer and the oracle are separate from the worker, but share one MatrixLab process.
- The seeded copy is checked with hello-mcp's own harness, because MatrixLab accepts only the pinned original.
- Consent is the name given on the command line. Nothing proves who typed it.
- All services trust one machine and its user.

## Langfuse

With `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` set, each run is sent as one trace named `matrix-os pilot run`, with a span for every step. It holds identifiers, states and timings, never the reviewer's name, tokens or tool text.

## Checks

`python -m pytest -q tests/test_pilot.py` uses stand-in services. Set `MATRIX_HELLO_ROOT`, `PILOT_PYTHON`, `REPAIR_PYTHON` and `REPAIR_PYTHONPATH` to run the real repair chain too. `node scripts/ui-checks/runs.cjs` drives the page against a running stack.
