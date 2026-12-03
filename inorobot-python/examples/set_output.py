"""Write and read back one explicitly selected RC-owned output with motors disabled."""

import argparse
from getpass import getpass

from inorobot import Client


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host")
    parser.add_argument("index", type=int)
    parser.add_argument("state", choices=["on", "off"])
    parser.add_argument("--user-level", type=int, choices=range(4))
    args = parser.parse_args()
    if args.index < 0:
        parser.error("index must be non-negative")
    with Client(args.host) as robot:
        if robot.query("Get_MotorSts") != "=0" or robot.query("Get_DOCfg", args.index) != "=1":
            raise SystemExit("This example requires disabled motors and an RC-owned output")
        if robot.query("CurCtrlDev") != "=2":
            raise SystemExit("Remote Ethernet control has not been selected on the controller")
        if args.user_level is not None:
            robot.login(args.user_level, getpass("Controller password: "))
        robot.acquire()
        try:
            robot.set_digital_output(args.index, args.state == "on")
            readback = robot.query("Get_DO", args.index)
            expected = "=1" if args.state == "on" else "=0"
            if readback != expected:
                raise RuntimeError(f"DO{args.index} readback {readback!r}, expected {expected!r}")
            print(f"DO{args.index} {readback}")
        finally:
            # A lost reply closes the connection. Never reconnect to repeat a write.
            if robot.connected:
                robot.release()
                if args.user_level is not None:
                    robot.logout()


if __name__ == "__main__":
    main()
