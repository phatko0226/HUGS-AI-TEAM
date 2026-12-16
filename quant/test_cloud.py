import base64,json,unittest
from pathlib import Path
import build_cloud as b


class ConfigChecks(unittest.TestCase):
    def test_payload(self):
        raw=b.payload()
        self.assertLess(len(raw),15000)
        self.assertTrue(raw.startswith(b"#cloud-config\n"))
        conf=json.loads(raw.split(b"\n",1)[1])
        self.assertEqual(len(conf["write_files"]),3)
        self.assertEqual(set(x["path"] for x in conf["write_files"]),set(b.FILES.values()))
        for x in conf["write_files"]:
            self.assertEqual(x["permissions"],"0644")
            self.assertEqual(base64.b64decode(x["content"]),
                             (b.ROOT/Path(x["path"]).name).read_bytes().replace(b"\r\n",b"\n"))
        self.assertEqual(conf["runcmd"][-1],["systemctl","enable","--now","hugs-observer.timer"])
