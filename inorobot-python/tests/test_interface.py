import socket
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from inorobot import COMMANDS, Client, ControllerError, ExchangeError, ProtocolError
from inorobot.local import project_files


class EthernetTests(unittest.TestCase):
    def setUp(self):
        self.sock = Mock(spec=socket.socket)
        with patch("socket.create_connection", return_value=self.sock):
            self.client = Client("fixture").connect()
        self.addCleanup(self.client.close)

    def test_split_delimiters(self):
        self.sock.recv.side_effect = [b"#", b"#=1", b"$", b"$"]
        self.assertEqual(self.client.query("Get_Mode"), "=1")
        self.sock.sendall.assert_called_once_with(b"@@Get_Mode$$")

    def test_controller_rejection_then_query(self):
        self.sock.recv.side_effect = [b"##e3:illegal value$$", b"##=0$$"]
        with self.assertRaises(ControllerError) as raised:
            self.client.query("Get_DI", -1)
        self.assertEqual(raised.exception.code, 3)
        self.assertFalse(self.client.digital_input(0))

    def test_ambiguous_write_is_never_replayed(self):
        self.sock.recv.side_effect = [b"##ok$$", socket.timeout()]
        self.client.acquire()
        with self.assertRaises(ExchangeError):
            self.client.set_digital_output(7, True)
        self.sock.close.assert_called_once()
        with self.assertRaises(PermissionError):
            self.client.set_digital_output(7, True)
        self.assertEqual(self.sock.sendall.call_count, 2)

    def test_control_lifecycle(self):
        self.sock.recv.return_value = b"##ok$$"
        with self.assertRaises(PermissionError):
            self.client.set_program_running(False)
        self.client.acquire()
        self.client.move_to_global_point(2, 3, 0)
        self.client.release()
        wires = [c.args[0] for c in self.sock.sendall.call_args_list]
        self.assertEqual(wires, [b"@@AcqPermit$$", b"@@MovJGP GP2 3 0$$", b"@@RemovePermit$$"])
        with self.assertRaises(PermissionError):
            self.client.set_program_running(False)

    def test_bad_frames_close(self):
        self.sock.recv.return_value = b"##=1$$##=2$$"
        with self.assertRaises(ExchangeError):
            self.client.query("Get_Mode")
        self.sock.close.assert_called_once()

    def test_eof(self):
        self.sock.recv.side_effect = [b"##=0", b""]
        with self.assertRaises(ExchangeError):
            self.client.query("Get_DI", 0)

    def test_positions(self):
        self.sock.recv.side_effect = [b"##=1,2,3,4,5,6,0,0; 0,0,0,0,0,0$$",
                                     b"##=10,20,30,0,0,0; 0,-1,0,1; 0,0,0,0,0,0$$",
                                     b"##=1,2;0,0$$"]
        self.assertEqual(self.client.joints().joint_slots[:6], (1, 2, 3, 4, 5, 6))
        self.assertEqual(self.client.pose().arm, (0, -1, 0, 1))
        with self.assertRaises(ProtocolError):
            self.client.joints()

    def test_reject_locally(self):
        for argument in ["1$$@@Get_Mode", "0\n", "a" * 129, float("nan"), True]:
            with self.subTest(argument=argument), self.assertRaises((TypeError, ValueError)):
                self.client.query("Get_DI", argument)
        with self.assertRaises(ValueError):
            self.client.query("Motor", "ON")
        with self.assertRaises(ValueError):
            self.client.move_to_global_point(0, 101, 0)
        self.sock.sendall.assert_not_called()

    def test_concurrent_queries(self):
        from time import sleep
        pending = []

        def send(packet):
            self.assertFalse(pending)
            pending.append(packet)
            sleep(0.003)

        self.sock.sendall.side_effect = send
        self.sock.recv.side_effect = lambda _: b"##=" + pending.pop()[9:-2] + b"$$"
        with ThreadPoolExecutor(4) as pool:
            replies = list(pool.map(lambda i: self.client.query("Get_DI", i), range(8)))
        self.assertEqual(replies, [f"={i}" for i in range(8)])

    def test_catalog(self):
        self.assertEqual(len(COMMANDS), 271)
        self.assertEqual(sum(len(c.manual_rows) for c in COMMANDS.values()), 282)
        self.assertEqual(COMMANDS["MovJGP"].manual_rows, (31, 34))


class ProjectTests(unittest.TestCase):
    def test_exported_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Data").mkdir()
            for file in ("shop.prj", "main.pro", "Data/P.pts", "Data/Labels.jsn"):
                (root / file).touch()
            self.assertEqual(project_files(root / "shop.prj"),
                             {"project": "shop.prj", "programs": ["main.pro"],
                              "points": ["Data/P.pts"], "data": ["Data/Labels.jsn"]})
