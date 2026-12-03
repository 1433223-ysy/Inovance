"""Use UI Automation patterns exposed by a specific running RobotLab installation."""

import json
import os
from pathlib import Path
import subprocess


class Desktop:
    def __init__(self, install, pid):
        self.exe = str((Path(install) / "RobotLab.exe").resolve(strict=True))
        self.pid = int(pid)

    def elements(self, **selector):
        return self._request("list", selector)

    def legacy_elements(self):
        """Inspect MSAA elements in the main window, including windowless child controls."""
        return self._request("legacy_list", {})

    def legacy_invoke(self, item):
        """Invoke an inspected element, rechecking process, name, role and default action."""
        return self._request("legacy_invoke", {}, item)

    def act(self, action, *, value=None, **selector):
        if action not in {"invoke", "select", "expand", "collapse", "set_value", "toggle"}:
            raise ValueError("Unknown UI Automation action")
        if not any(selector.get(k) for k in ("name", "automation_id")):
            raise ValueError("Select a named control or automation_id")
        if action == "set_value" and not isinstance(value, str):
            raise ValueError("set_value requires a string")
        return self._request(action, selector, value)

    def _request(self, action, selector, value=None):
        if os.name != "nt":
            raise OSError("RobotLab desktop integration requires Windows")
        if selector.keys() - {"name", "automation_id", "control_type", "window"}:
            raise ValueError("Unknown selector field")
        request = {"exe": self.exe, "pid": self.pid, "action": action,
                   "selector": selector, "value": value}
        script = Path(__file__).with_name("desktop.ps1")
        shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        try:
            result = subprocess.run([str(shell), "-NoProfile", "-NonInteractive", "-File", str(script)],
                                    input=json.dumps(request), encoding="utf-8", capture_output=True,
                                    timeout=30)
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError(f"Desktop {action} timed out; check window state before repeating") from exc
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or "UI Automation failed")
        return json.loads(result.stdout)
