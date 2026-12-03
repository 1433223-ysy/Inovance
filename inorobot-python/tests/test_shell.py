from contextlib import redirect_stderr, redirect_stdout
import csv
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from inorobot import COMMANDS
from inorobot.__main__ import main


class ShellTests(unittest.TestCase):
    def run_commands(self, text, replies):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / ".env"
            config.write_text("INOROBOT_HOST=example.test\nINOROBOT_PORT=3000\n", encoding="utf-8-sig")
            sock = Mock()
            sock.recv.side_effect = [f"##{reply}$$".encode() for reply in replies]
            with (patch.dict("os.environ", {"INOROBOT_PORT": "3001"}, clear=True),
                  patch("socket.create_connection", return_value=sock) as connect,
                  patch("sys.stdin", StringIO(text)), patch("inorobot.shell.sleep"),
                  redirect_stdout(StringIO()), redirect_stderr(StringIO())):
                status = main(["shell", "--env-file", str(config), "--timeout", "2"])
            connect.assert_called_once_with(("example.test", 3001), 2.0)
            return status, [call.args[0][2:-2].decode() for call in sock.sendall.call_args_list]

    def test_session_and_eof_cleanup(self):
        status, sent = self.run_commands("Get_Mode\nAcqPermit\nSet_Vel 1\n",
            ["=1", "ok", "ok", "=1 Ip:test", "=0", "ok", "=0", "=0", "=0", "ok"])
        self.assertEqual(status, 0)
        self.assertEqual(sent, ["Get_Mode", "AcqPermit", "Set_Vel 1", "CurPermit", "Get_DsMode",
                                "Motor OFF", "Get_MotorSts", "Get_DsMode", "Get_MotionSts", "RemovePermit"])

    def test_no_permit_blocks_motion_and_stops_pipe(self):
        self.assertEqual(self.run_commands("AxisJog 1 1\nGet_Mode\n", []), (1, []))

    def test_piped_login_never_consumes_next_command(self):
        self.assertEqual(self.run_commands("UserLogin 2\nGet_Mode\n", []), (1, []))

    def test_csv_matches_dispatch_catalog(self):
        with (Path(__file__).resolve().parents[1] / "cli_commands.csv").open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        expected = [(cn, spec.name) for mode, cn in (("read", "查询"), ("control", "控制"), ("session", "会话"))
                    for spec in COMMANDS.values() if spec.access == mode]
        self.assertEqual([(row["分类"], row["命令"]) for row in rows], expected)
        for row in rows:
            self.assertTrue(row["交互终端语法"].startswith(row["命令"]))
            self.assertTrue(row["功能说明"])
