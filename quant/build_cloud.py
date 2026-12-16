"""Build a cloud-init payload from an explicit public file list."""
import base64
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = {
    "observe.py": "/opt/hugs-observer/observe.py",
    "hugs-observer.service": "/etc/systemd/system/hugs-observer.service",
    "hugs-observer.timer": "/etc/systemd/system/hugs-observer.timer",
}


def payload():
    files = []
    for name, dest in FILES.items():
        body = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
        files.append({"path": dest, "permissions": "0644", "owner": "root:root",
                      "encoding": "b64", "content": base64.b64encode(body).decode()})
    commands = [
        ["systemctl", "daemon-reload"],
        ["systemctl", "enable", "--now", "hugs-observer.timer"],
    ]
    return b"#cloud-config\n"+json.dumps({"write_files":files,"runcmd":commands},indent=2).encode()+b"\n"


if __name__ == "__main__":
    data = payload()
    if len(data) > 15000:
        raise ValueError("payload too large")
    Path("observer-cloud.yaml").write_bytes(data)
    print(len(data), "bytes")
