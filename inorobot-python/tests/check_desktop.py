from pathlib import Path
import os
import subprocess
import tempfile
import time
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inorobot.desktop import Desktop

def check(root, exe):
    process = subprocess.Popen([str(exe)])
    try:
        ui = Desktop(root, process.pid)
        deadline = time.monotonic() + 12
        while True:
            try:
                rows = ui.elements(name="Fixture action", control_type="Button")
                if rows:
                    break
            except RuntimeError:
                if time.monotonic() >= deadline:
                    raise
            if time.monotonic() >= deadline:
                raise RuntimeError("Fixture button not found")
            time.sleep(.3)
        assert len(rows) == 1
        ui.act("invoke", name="Fixture action", control_type="Button")
        assert len(ui.elements(name="Fixture completed", control_type="Button")) == 1
        legacy = [i for i in ui.legacy_elements() if i["Name"] == "Fixture completed" and i["DefaultAction"]]
        if not legacy:
            raise AssertionError("MSAA default action missing")
        ui.legacy_invoke(legacy[0])
        assert len(ui.elements(name="Fixture repeated", control_type="Button")) == 1
        print("Independent WPF fixture: UIA and MSAA invocation and state readback passed")
    finally:
        process.terminate()
        process.wait(timeout=5)


if __name__ == "__main__":
    framework = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        exe = root / "RobotLab.exe"
        references = ["PresentationFramework", "PresentationCore", "WindowsBase"]
        subprocess.run([str(framework / "csc.exe"), "/nologo", "/target:winexe",
                        "/reference:System.Xaml.dll", *(f"/reference:{framework}/WPF/{r}.dll" for r in references),
                        f"/out:{exe}", str(Path(__file__).with_name("DesktopFixture.cs").resolve())], check=True)
        check(root, exe)
