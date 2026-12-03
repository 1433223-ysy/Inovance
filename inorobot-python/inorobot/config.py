"""Connection options for the command-line client."""

import os
from pathlib import Path


def connection_options(args):
    path = Path(args.env_file or ".env")
    settings = {}
    if args.env_file is not None or path.exists():
        for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            key, separator, value = line.partition("=")
            if not separator or not key.strip():
                raise ValueError(f"{path}:{number}: expected KEY=value")
            settings[key.strip()] = value.strip()

    def option(name, default=None):
        explicit = getattr(args, name)
        key = "INOROBOT_" + name.upper()
        return explicit if explicit is not None else os.environ.get(key, settings.get(key, default))

    host = option("host")
    if not host:
        raise ValueError("请在 .env 中设置 INOROBOT_HOST，或指定 --host")
    return dict(host=host, port=int(option("port", 2222)), timeout=float(option("timeout", 5)),
                encoding=option("encoding", "utf-8"))
