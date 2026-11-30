"""Regression checks for isolated portable recovery records."""
from pathlib import Path
import json
import subprocess
import sys

import pytest

from scripts import portable_workspace as workspace


@pytest.fixture
def recovery_workspace(tmp_path, monkeypatch):
    root = tmp_path / "portable"
    files = {
        "backup/slam-abc-reliability.bundle": b"bundle fixture",
        "backup/evidence/results.zip": b"frozen evidence",
        "environment/python311/python.exe": b"python fixture",
        "environment/git/cmd/git.exe": b"git fixture",
        "environment/wheelhouse/dependency.whl": b"wheel fixture",
    }
    rows = []
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        rows.append({"path": name, "bytes": len(content), "sha256": workspace.digest(path)})
    commit = "a" * 40
    manifest = root / "verification/WORKSPACE_MANIFEST.json"
    manifest.parent.mkdir()
    manifest.write_text(json.dumps({
        "schema": "slam-abc-portable-workspace-1", "commit": commit, "files": rows,
    }), encoding="utf-8")
    (manifest.parent / "SHA256SUMS.txt").write_text(
        workspace.digest(manifest) + "  verification/WORKSPACE_MANIFEST.json\n",
        encoding="utf-8",
    )
    historical = {
        root / "verification/RESTORE_TEST.json": b'{"status":"historical"}\n',
        root / "verification/restore-test/environment.log": b"historical environment\n",
        root / "verification/restore-test/tests.xml": b"<historical-tests />\n",
    }
    for path, content in historical.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    state = {"root": root, "commit": commit, "calls": [], "fail_on": None,
             "historical": historical}

    def command(args, environment, **kwargs):
        args = [str(value) for value in args]
        state["calls"].append({"args": args, "cwd": kwargs.get("cwd")})
        log = kwargs.get("stdout")
        if log is not None:
            log.write("fixture output: " + " ".join(args) + "\n")
            log.flush()
        if state["fail_on"] in args:
            raise subprocess.CalledProcessError(7, args)
        if args[1] == "clone":
            (Path(args[-1]) / "release/assets").mkdir(parents=True)
        if Path(args[1]).name == "setup_v11_workspace.py":
            destination = Path(args[args.index("--root") + 1])
            python = destination / ".venv-v10/Scripts/python.exe"
            python.parent.mkdir(parents=True)
            python.write_bytes(b"restored python fixture")
        for value in args:
            if value.startswith("--junitxml="):
                Path(value.split("=", 1)[1]).write_text("<testsuite />", encoding="utf-8")
        return subprocess.CompletedProcess(args, 0)

    def checkout_head(args, **kwargs):
        assert args[-2:] == ["rev-parse", "HEAD"]
        return commit + "\n"

    monkeypatch.setattr(workspace, "call", command)
    monkeypatch.setattr(workspace.subprocess, "check_output", checkout_head)
    return state


def run_records(root):
    return sorted((root / "verification/restore-runs").glob("*/receipt.json"))


def file_bytes(directory):
    return {path.relative_to(directory).as_posix(): path.read_bytes()
            for path in directory.rglob("*") if path.is_file()}


@pytest.mark.parametrize("checks", [False, True])
def test_repeated_restore_cli_preserves_historical_and_prior_run_evidence(
        recovery_workspace, monkeypatch, capsys, checks):
    state = recovery_workspace
    root = state["root"]
    frozen_time = workspace.time.gmtime(0)
    monkeypatch.setattr(workspace.time, "gmtime", lambda: frozen_time)

    def invoke(number):
        args = ["portable_workspace.py", "restore", "--workspace-root", str(root),
                "--destination", str(root / ("checkout-" + str(number)))]
        if checks:
            args.append("--checks")
        monkeypatch.setattr(sys, "argv", args)
        workspace.main()

    invoke(1)
    first = run_records(root)[0]
    first_run_bytes = file_bytes(first.parent)
    invoke(2)
    records = run_records(root)
    assert len(records) == 2
    assert len({path.parent for path in records}) == 2
    assert file_bytes(first.parent) == first_run_bytes
    assert all(path.read_bytes() == content for path, content in state["historical"].items())
    output = capsys.readouterr().out
    for path in records:
        receipt = json.loads(path.read_text(encoding="utf-8"))
        assert receipt["status"] == ("restored_and_verified" if checks else "restored")
        assert receipt["checks_requested"] is checks
        assert receipt["full_tests_and_audits"] is checks
        assert Path(receipt["receipt_path"]) == path
        assert Path(receipt["log_directory"]) == path.parent
        assert str(path) in output
        assert all(Path(log).parent == path.parent and Path(log).is_file()
                   for log in receipt["logs"].values())


def test_checked_restore_runs_report_verification(recovery_workspace):
    state = recovery_workspace
    destination = state["root"] / "checked"
    result = workspace.restore(state["root"], destination, True)
    report_calls = [item for item in state["calls"]
                    if "scripts/verify_report_artifacts.py" in item["args"]]
    assert len(report_calls) == 1
    assert report_calls[0]["cwd"] == destination
    assert report_calls[0]["args"][0] == str(destination / ".venv-v10/Scripts/python.exe")
    assert "reports" in result["completed_steps"]
    assert "scripts/verify_report_artifacts.py" in Path(result["logs"]["reports"]).read_text()
    assert (Path(result["log_directory"]) / "tests.xml").is_file()
    assert result["status"] == "restored_and_verified"
    assert json.loads(Path(result["receipt_path"]).read_text(encoding="utf-8")) == result


def test_report_failure_is_preserved_and_propagated(recovery_workspace):
    state = recovery_workspace
    root = state["root"]
    state["fail_on"] = "scripts/verify_report_artifacts.py"
    with pytest.raises(subprocess.CalledProcessError) as caught:
        workspace.restore(root, root / "failed-checkout", True)
    assert caught.value.returncode == 7
    receipt_path, = run_records(root)
    result = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert result["status"] == "failed"
    assert result["stage"] == "reports"
    assert result["error_type"] == "CalledProcessError"
    assert result["full_tests_and_audits"] is False
    assert "environment" in result["completed_steps"]
    assert "reports" not in result["completed_steps"]
    assert "fixture output" in Path(result["logs"]["reports"]).read_text()
    assert not any("pytest" in item["args"] or "scripts/audit_v11_phase2.py" in item["args"]
                   or "scripts/audit_v11_heads.py" in item["args"]
                   for item in state["calls"])
    failed_run_bytes = file_bytes(receipt_path.parent)
    state["fail_on"] = None
    workspace.restore(root, root / "later-checkout", True)
    assert len(run_records(root)) == 2
    assert file_bytes(receipt_path.parent) == failed_run_bytes
    assert all(path.read_bytes() == content for path, content in state["historical"].items())


def test_restore_input_failure_leaves_receipt(recovery_workspace):
    state = recovery_workspace
    root = state["root"]
    (root / "backup/slam-abc-reliability.bundle").write_bytes(b"changed bundle")
    with pytest.raises(ValueError, match="Restore input differs"):
        workspace.restore(root, root / "rejected-checkout", True)
    receipt_path, = run_records(root)
    result = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert result["status"] == "failed"
    assert result["stage"] == "restore-inputs"
    assert result["error_type"] == "ValueError"
    assert result["logs"] == {}
    assert state["calls"] == []
    assert not (root / "rejected-checkout").exists()
