"""Compile the research sources in an installed MT5 terminal and prepare a single test."""
import argparse
from hashlib import sha256
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from mql5.compare_trace import compare

SOURCE = Path(__file__).resolve().parent


def installed_data(installation):
    if (installation / "MQL5").is_dir():
        return installation
    matches = []
    for origin in (Path(os.environ["APPDATA"]) / "MetaQuotes" / "Terminal").glob("*/origin.txt"):
        if Path(origin.read_text(encoding="utf-16").strip()).resolve() == installation:
            matches.append(origin.parent)
    if len(matches) != 1:
        raise ValueError("Specify the terminal's File > Open Data Folder with --data-dir")
    return matches[0]


def run(installation, prepare_native=False, capital=10000.0, data_dir=None):
    if not math.isfinite(capital) or capital <= 0:
        raise ValueError("Capital must be positive and finite")
    installation = installation.resolve()
    data = data_dir.resolve() if data_dir else installed_data(installation)
    if not (data / "MQL5").is_dir():
        raise ValueError("Expected terminal data directory containing MQL5")
    parent = SOURCE.parent / "local"
    parent.mkdir(exist_ok=True)
    evidence = Path(tempfile.mkdtemp(prefix="tester-", dir=parent))
    print(f"Local evidence: {evidence}", flush=True)
    namespace = "ResearchRange-" + evidence.name
    hidden = subprocess.STARTUPINFO()
    hidden.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    hidden.wShowWindow = subprocess.SW_HIDE
    editor = installation / "MetaEditor64.exe"
    portable = " /portable" if data == installation else ""
    sources = [("Experts", "RangeWindow")]
    if prepare_native:
        sources.extend([("Scripts", "ImportFixture"), ("Scripts", "SeedPrehistory")])
    for category, name in sources:
        folder = data / "MQL5" / category / namespace
        folder.mkdir(parents=True, exist_ok=True)
        source = folder / (name + ".mq5")
        shutil.copy2(SOURCE / source.name, source)
        shutil.copy2(SOURCE / "synthetic.csv", folder)
        log = evidence / (name + ".log")
        subprocess.run(f'"{editor}"{portable} /compile:"{source}" /log:"{log}"',
                       executable=editor, startupinfo=hidden, timeout=120)
        result = log.read_text(encoding="utf-16").strip().splitlines()[-1]
        print(name, result, flush=True)
        if "Result: 0 errors, 0 warnings" not in result or not source.with_suffix(".ex5").exists():
            raise RuntimeError("Compilation failed")
    settings = (SOURCE / "synthetic.ini").read_text().replace(
        "Expert=RangeWindow", f"Expert={namespace}\\RangeWindow")
    if prepare_native:
        for name, ini in [("ImportFixture", "import.ini"), ("SeedPrehistory", "prehistory.ini")]:
            setup = (SOURCE / "import.ini").read_text().replace(
                "Script=ImportFixture", f"Script={namespace}\\{name}")
            (evidence / ini).write_text(setup)
        settings = (settings.replace("Symbol=EURUSD", "Symbol=SYNTH_RANGE_V01")
                    .replace("Model=3", "Model=4").replace("Period=M15", "Period=M1"))
    params = data / "MQL5" / "Profiles" / "Tester"
    params.mkdir(parents=True, exist_ok=True)
    (params / (namespace + ".set")).write_text(
        f"ReplayEmbedded={str(not prepare_native).lower()}\nStartingCapital={capital}\n")
    settings = settings.replace("[Tester]", f"[Tester]\nExpertParameters={namespace}.set")
    ini = evidence / "synthetic.ini"
    ini.write_text(settings)
    if prepare_native:
        print("Native configuration ready. See docs/NATIVE_TESTER.md.")
        return
    # Automatic shutdown is suitable only for a separate, stopped portable installation.
    if data != installation:
        print("Math configuration ready. Run synthetic.ini on the dedicated terminal.")
        return
    journal_dir = data / "Tester" / "logs"
    offsets = {p: p.stat().st_size for p in journal_dir.glob("*.log")}
    exe = installation / "terminal64.exe"
    subprocess.run(f'"{exe}" /portable /config:"{ini}"', executable=exe, cwd=installation,
                   startupinfo=hidden, timeout=120, check=True)
    lines = []
    for p in sorted(journal_dir.glob("*.log")):
        with p.open("rb") as stream:
            stream.seek(offsets.get(p, 0))
            lines.extend(stream.read().decode("utf-16-le").splitlines())
    events = compare(lines, capital)
    digest = sha256((SOURCE / "synthetic.csv").read_bytes()).hexdigest()
    print(f"{events} synthetic events matched; fixture SHA-256 {digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installation", type=Path)
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--prepare-native", action="store_true")
    parser.add_argument("--capital", type=float, default=10000)
    args = parser.parse_args()
    run(args.installation, args.prepare_native, args.capital, args.data_dir)
