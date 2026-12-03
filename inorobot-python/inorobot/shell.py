"""Line-oriented commands sharing one controller connection."""

from getpass import getpass
import shlex
import sys
from time import monotonic, sleep

from .catalog import COMMANDS
from .client import ControllerError


def finish_control(client):
    """Stop the data stream, disable drives and verify before releasing ownership."""
    if client.query("CurPermit").partition(" ")[0] != "=1":
        raise RuntimeError("无法确认本连接仍持有许可，请在现场核对控制柜")
    if client.query("Get_DsMode") != "=0":
        if client.control("Dsmode", "OFF").strip().lower() != "ok":
            raise RuntimeError("控制柜未确认退出数据流")
    # An accepted Motor ON can precede Get_MotorSts=1. Always issue OFF here.
    if client.control("Motor", "OFF").strip().lower() != "ok":
        raise RuntimeError("控制柜未确认去使能指令")
    sleep(0.35)
    deadline = monotonic() + 5
    while monotonic() < deadline:
        if (client.query("Get_MotorSts") == "=0" and client.query("Get_DsMode") == "=0"
                and client.query("Get_MotionSts") == "=0"):
            client.release()
            return
        sleep(0.1)
    raise RuntimeError("停止状态未确认，请在现场核对控制柜")


def dispatch(client, words):
    name, *args = words
    spec = COMMANDS.get(name)
    if spec is None:
        raise ValueError(f"未知命令 {name}，输入 help 查看用法")
    if spec.access == "read":
        return client.query(name, *args)
    if spec.access == "control":
        return client.control(name, *args)
    if name == "UserLogin":
        if len(args) != 1:
            raise ValueError("用法 UserLogin <0..3>，随后输入密码")
        if not sys.stdin.isatty():
            raise ValueError("请在交互终端中输入 UserLogin 和密码")
        client.login(int(args[0]), getpass("控制柜密码: "))
    elif args:
        raise ValueError(f"{name} 不接受参数")
    elif name == "AcqPermit":
        client.acquire()
    elif name == "RemovePermit":
        if client.has_permit:
            finish_control(client)
        else:
            raise ValueError("本连接尚未取得控制许可")
    else:
        client.logout()
    return "ok"


def run_shell(client):
    print(f"已连接 {client.host}:{client.port}。输入 help 查看用法，exit 退出。", flush=True)
    try:
        while True:
            try:
                line = input("inorobot> " if sys.stdin.isatty() else "")
            except EOFError:
                break
            try:
                words = shlex.split(line)
                if not words:
                    continue
                if words == ["exit"]:
                    break
                if words[0] == "help":
                    if len(words) == 1:
                        print("按厂家命令名输入。help <关键词> 查目录；Get_Mode 查询；AcqPermit 申请许可；"
                              "RemovePermit 停止并释放；exit 退出。完整用法见 cli_commands.csv。")
                    else:
                        for cmd in COMMANDS.values():
                            if words[1].casefold() in cmd.name.casefold():
                                print(cmd.access, cmd.name, "附录 2", *cmd.manual_rows)
                    continue
                print(dispatch(client, words), flush=True)
            except (ControllerError, PermissionError, ValueError) as exc:
                print(exc, file=sys.stderr, flush=True)
                if not sys.stdin.isatty():
                    return 1
    except KeyboardInterrupt:
        print("会话中断", file=sys.stderr)
        return 130
    finally:
        if client.connected and client.has_permit:
            finish_control(client)
    return 0
