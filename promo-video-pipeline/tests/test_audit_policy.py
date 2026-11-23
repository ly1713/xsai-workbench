"""OPS-03/04: a reduced audit must not report pass=true."""

import importlib.util
from pathlib import Path


def _auditor():
    path = Path(__file__).resolve().parents[1] / "scripts" / "audit_video.py"
    spec = importlib.util.spec_from_file_location("audit_video_canonical", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _report(**extra):
    report = {"verdict": {"ok": True}, "motion": {}, "audio": {}, "spec": {}}
    report.update(extra)
    return report


def test_skipped_optional_check_fails_by_default():
    a = _auditor()
    report = _report()
    a.apply_check_policy(report, required="motion,audio,spec", allow_skipped=False)
    assert report["pass"] is False
    assert "beats" in report["checks"]["failed_or_skipped"]


def test_explicit_skip_opt_out_allows_optional_checks():
    a = _auditor()
    report = _report()
    a.apply_check_policy(report, required="motion,audio,spec", allow_skipped=True)
    assert report["pass"] is True
    assert report["checks"]["skipped"]


def test_missing_required_check_fails_even_when_optional_skips_allowed():
    a = _auditor()
    report = _report()
    a.apply_check_policy(report, required="motion,audio,spec,playback", allow_skipped=True)
    assert report["pass"] is False
    assert report["checks"]["missing_required"] == ["playback"]


def test_all_checks_present_and_passing():
    a = _auditor()
    report = _report(beats={}, scale={}, countup={}, playback={}, typing={})
    a.apply_check_policy(report, required="motion,audio,spec", allow_skipped=False)
    assert report["pass"] is True
    assert report["checks"]["skipped"] == []


def test_unknown_required_check_name_is_not_silently_accepted():
    """A typo in --required-checks must not create a vacuous pass."""
    a = _auditor()
    report = _report(beats={}, scale={}, countup={}, playback={}, typing={})
    a.apply_check_policy(report, required="motion,audio,spec,playbak", allow_skipped=True)
    assert report["pass"] is False
    assert report["checks"]["unknown_required"] == ["playbak"]


def test_wrapper_and_canonical_share_cli_contract():
    root = Path(__file__).resolve().parents[2]
    wrapper = (root / "promo-video" / "scripts" / "audit_video.py").read_text()
    canonical = (root / "promo-video-pipeline" / "scripts" / "audit_video.py").read_text()
    assert "runpy.run_path" in wrapper
    assert "--required-checks" in canonical
    assert "--allow-skipped" in canonical
