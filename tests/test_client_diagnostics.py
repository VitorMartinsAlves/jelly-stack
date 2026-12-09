import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import client_diagnostics as clients
import log_summary
import dashboard_snapshot


class DiagnosticsTests(unittest.TestCase):
    def test_client_states_and_privacy(self):
        rows = [{"state":"stalledDL","name":"secret-title"},{"state":"error"},{"state":"pausedDL"}]
        result = clients.summarize(rows)
        self.assertEqual((result["total"],result["stalled"],result["errors"],result["paused"]),(3,1,1,1))
        self.assertNotIn("secret", str(result))

    def test_vpn_and_loopback(self):
        services={"deluge":{"network_mode":"service:gluetun"},
                  "gluetun":{"ports":[{"target":8112,"published":"8112","host_ip":"127.0.0.1"}]}}
        self.assertEqual(clients.base_url(services,"deluge"),"http://127.0.0.1:8112")
        services["gluetun"]["ports"][0]["host_ip"]="192.168.1.5"
        with self.assertRaises(ValueError):
            clients.base_url(services,"deluge")

    def test_log_and_snapshot_privacy(self):
        logs=log_summary.classify("ERROR secret-token\nWARNING secret-url\nnormal")
        self.assertEqual(logs,{"sampled_lines":3,"errors":1,"warnings":1})
        snapshot=dashboard_snapshot.sanitize({"logs":{"radarr":{**logs,"raw":"secret-token"}},
            "clients":{"deluge":{"total":1,"title":"secret-title"}}}, {}, now=100)
        self.assertNotIn("secret",str(snapshot))
        self.assertEqual(snapshot["logs"]["radarr"]["errors"],1)
        self.assertEqual(snapshot["clients"]["deluge"]["total"],1)


if __name__=="__main__":
    unittest.main()
