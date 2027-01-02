"""The deploy script sends only tracked files and reports a failed start. No network."""
import importlib.util
import sys
import types
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "deploy_space.py"


@pytest.fixture
def deploy(monkeypatch):
    spec = importlib.util.spec_from_file_location("deploy_space", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module.time, "sleep", lambda _s: None)
    monkeypatch.setenv("HF_TOKEN", "hf_placeholder")
    monkeypatch.setenv("HF_SPACE", "example/demo")
    done = types.SimpleNamespace(stage="RUNNING", sent={})

    class Api:
        def __init__(self, token):
            pass

        def space_info(self, _space):
            return types.SimpleNamespace(sha="old")

        def list_repo_files(self, _space, repo_type):
            return ["README.md", ".gitattributes", "removed.py"]

        def upload_folder(self, folder_path, **kwargs):
            done.sent = {**kwargs, "files": {p.relative_to(folder_path).as_posix() for p in Path(folder_path).rglob("*")}}
            return types.SimpleNamespace(oid="new")

        def get_space_runtime(self, _space):
            return types.SimpleNamespace(stage=done.stage, raw={"sha": "new"})

    hub = types.ModuleType("huggingface_hub")
    hub.HfApi = Api
    errors = types.ModuleType("huggingface_hub.errors")
    errors.HfHubHTTPError = type("HfHubHTTPError", (Exception,), {})
    monkeypatch.setitem(sys.modules, "huggingface_hub", hub)
    monkeypatch.setitem(sys.modules, "huggingface_hub.errors", errors)
    return module, done


def test_sends_tracked_files_and_removes_old_ones(deploy, monkeypatch):
    module, done = deploy

    def refuse(request, timeout):
        raise module.urllib.error.HTTPError(request.full_url, 404, "private", {}, None)
    monkeypatch.setattr(module.urllib.request, "urlopen", refuse)
    module.main()
    assert done.sent["delete_patterns"] == ["removed.py"] and done.sent["parent_commit"] == "old"
    assert "Dockerfile" in done.sent["files"] and not any(f.startswith(".git/") for f in done.sent["files"])


def test_a_failed_start_or_a_missing_token_fails_the_job(deploy, monkeypatch):
    module, done = deploy
    done.stage = "BUILD_ERROR"
    with pytest.raises(SystemExit):
        module.main()
    monkeypatch.delenv("HF_TOKEN")
    done.sent = {}
    with pytest.raises(SystemExit):
        module.main()
    assert not done.sent
