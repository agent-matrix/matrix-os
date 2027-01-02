#!/usr/bin/env python3
"""Send this commit's tracked files to the Hugging Face Space and wait until it runs.

Used by .github/workflows/integration.yml after the tests. Needs HF_TOKEN and HF_SPACE.
Only files in Git are sent. The Space's settings, secrets and database are not touched.
"""
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

WAIT_SECONDS = 12 * 60
KEEP = {".gitattributes"}   # written by Hugging Face


def stop(message):
    print(f"::error::{message}")
    sys.exit(1)


def main():
    token, space = os.environ.get("HF_TOKEN", ""), os.environ.get("HF_SPACE", "")
    if not token:
        stop("The secret HF_TOKEN is missing. Add it under Settings > Secrets and variables > Actions: "
             "a Hugging Face token that can write to the Space. Then run this job again.")
    from huggingface_hub import HfApi
    from huggingface_hub.errors import HfHubHTTPError

    root = Path(__file__).resolve().parents[1]
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True).stdout.strip()
    archive = subprocess.run(["git", "archive", "HEAD"], cwd=root, check=True, capture_output=True).stdout
    api = HfApi(token=token)
    with tempfile.TemporaryDirectory() as folder:
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(folder, filter="data")
        try:
            head = api.space_info(space).sha
            there = set(api.list_repo_files(space, repo_type="space"))
            here = {p.relative_to(folder).as_posix() for p in Path(folder).rglob("*") if p.is_file()}
            gone = sorted(there - here - KEEP)
            new = api.upload_folder(folder_path=folder, repo_id=space, repo_type="space", parent_commit=head,
                                    commit_message=f"Deploy {commit[:7]}", delete_patterns=gone or None).oid
        except HfHubHTTPError as exc:
            code = exc.response.status_code if exc.response is not None else "?"
            stop(f"Hugging Face refused the upload ({code}). Check that HF_TOKEN can write to {space}.")
    print(f"sent {commit[:7]} as {new[:8]}, {len(gone)} old files removed")

    end = time.time() + WAIT_SECONDS
    while time.time() < end:
        time.sleep(10)
        runtime = api.get_space_runtime(space)
        running = (runtime.raw or {}).get("sha")
        if runtime.stage in ("BUILD_ERROR", "RUNTIME_ERROR", "CONFIG_ERROR"):
            stop(f"The Space did not start: {runtime.stage}. Open its logs on Hugging Face.")
        if runtime.stage in ("PAUSED", "SLEEPING"):
            print(f"the Space is {runtime.stage.lower()}; it starts with the new version when it is opened")
            return
        if runtime.stage == "RUNNING" and running == new:
            request = urllib.request.Request("https://" + space.replace("/", "-").lower() + ".hf.space/api/health",
                                             headers={"Authorization": "Bearer " + token})
            try:
                with urllib.request.urlopen(request, timeout=30) as reply:
                    if json.loads(reply.read()).get("status") == "ready":
                        print("the Space runs the new version and answers")
                        return
            except urllib.error.HTTPError as exc:
                if exc.code in (401, 403, 404):   # this token may write to the Space without opening it
                    print("the Space runs the new version")
                    return
            except (urllib.error.URLError, OSError, ValueError):
                pass   # it may need a few more seconds
    stop("The Space did not run the new version in time. Open its logs on Hugging Face.")


if __name__ == "__main__":
    main()
