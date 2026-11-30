from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "VSignal.app/Contents/Resources"


def test_reference_profile_is_isolated_and_starts_without_trading(tmp_path):
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location("reference_profile", ROOT / "reference_profile.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    source = tmp_path / "source"
    source.mkdir()
    for name in ("terminal64.exe", "MetaEditor64.exe"):
        (source / name).write_bytes(name.encode())
    expert = tmp_path / "VSignalReference.ex5"
    expert.write_bytes(b"compiled-reference")
    support = tmp_path / "VSignal"
    support.mkdir()
    root = tmp_path / "VSignal-Reference-MT5"
    wine_template = tmp_path / "compiler-only"
    (wine_template / "prefix/drive_c/windows").mkdir(parents=True)
    (wine_template / "vsignal-compiler-only.marker").write_text("compiler only")
    module.prepare(source, expert, root, support, wine_template)
    assert (root / "terminal/MQL5/Experts/VSignalReference.ex5").read_bytes() == expert.read_bytes()
    assert not (root / "terminal/MQL5/Files/VSignalReferenceOnly.marker").exists()
    assert not list(root.rglob("*.dat"))
    startup = (root / "wine-prefix/drive_c/vsignal-reference.ini").read_text()
    assert "AllowLiveTrading=0" in startup and "AllowDllImport=0" in startup
    assert "Login=" not in startup and "Password=" not in startup
    sandbox = (root / "sandbox.sb").read_text()
    assert str(support) in sandbox and "deny file-read" in sandbox
    app = root / "ReferenceTerminal.app"
    assert (app / "Contents/MacOS/ReferenceTerminal").stat().st_mode & 0o111
    assert "com.vsignal.reference-mt5" in (app / "Contents/Info.plist").read_text()
    launcher = (root / "launch-reference.command").read_text()
    assert "chart_symbol=$(awk" in launcher
    assert "Symbol=%s" in launcher
    assert "AllowLiveTrading=0" in launcher
    subprocess.run(["zsh", "-n", str(root / "launch-reference.command")], check=True)


def test_reference_profile_rejects_unmarked_wine_template(tmp_path):
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location("reference_profile", ROOT / "reference_profile.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    source = tmp_path / "source"
    source.mkdir()
    for name in ("terminal64.exe", "MetaEditor64.exe"):
        (source / name).write_bytes(b"program")
    expert = tmp_path / "VSignalReference.ex5"
    expert.write_bytes(b"expert")
    support = tmp_path / "VSignal"
    support.mkdir()
    wine_template = tmp_path / "not-a-template"
    (wine_template / "prefix/drive_c/windows").mkdir(parents=True)
    try:
        module.prepare(source, expert, tmp_path / "VSignal-Reference-MT5", support, wine_template)
    except module.Refused:
        pass
    else:
        raise AssertionError("unmarked Wine prefix accepted")
