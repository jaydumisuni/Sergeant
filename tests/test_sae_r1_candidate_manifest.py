from __future__ import annotations

import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs/95-sae-r1-rust-canonical-identity-candidate-manifest.json"


def assert_preserved_historical_blob(expected: str) -> None:
    # Frozen candidate manifests bind historical source bytes, not the live
    # implementation file after legitimate downstream evolution. Verify the
    # exact immutable Git blob remains recoverable from this clone.
    subprocess.check_call(["git", "cat-file", "-e", f"{expected}^{{blob}}"], cwd=ROOT)


def test_sae_r1_candidate_binds_proven_dependencies_and_independent_implementations() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest["node"] == "SAE-R1"
    assert manifest["lifecycle_state"] == "CANDIDATE"
    assert set(manifest["proof_requires"]) == {"SAE-10", "SAE-20", "SAE-40"}
    for record in manifest["proven_dependency_records"]:
        assert json.loads((ROOT / record).read_text(encoding="utf-8"))["lifecycle_state"] == "PROVEN"
    for expected in manifest["content_blobs"].values():
        assert_preserved_historical_blob(expected)
    assert manifest["independence"] == {
        "shared_implementation": False,
        "shared_frozen_specification_vectors": True,
        "rust_third_party_dependencies": False,
        "python_and_rust_both_checked_against_exact_frozen_bytes": True,
        "focused_python_proofs_executed_by_rust_workflow": True,
    }
    assert manifest["hostile_review_findings_closed_by_candidate"] == [
        "both_encoders_checked_against_exact_frozen_bytes_and_ids",
        "workflow_triggers_and_executes_focused_python_proofs",
    ]
    cargo = (ROOT / "rust/sergeant-assurance-identity/Cargo.toml").read_text(encoding="utf-8")
    assert cargo.strip().endswith("[dependencies]")
    rust = (ROOT / "rust/sergeant-assurance-identity/src/lib.rs").read_text(encoding="utf-8").lower()
    assert "use pyo" not in rust
    assert "pyo3" not in rust
    assert "std::process" not in rust
    assert "command::new" not in rust
    assert manifest["produces_now"] == []
    assert manifest["produces_if_proven"] == ["QUALIFIED_RUST_IDENTITY_FOUNDATION"]
