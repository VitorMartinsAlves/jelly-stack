"""Host-agent operation boundary; no real Docker calls in unit tests."""
from contextlib import nullcontext
import importlib.util
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "dashboard")]
from admin_protocol import encode, receive, valid_restart
from authentication import parse_verifier, make_verifier

spec = importlib.util.spec_from_file_location("dashboard_agent", ROOT / "scripts/dashboard-agent.py")
agent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agent)


class AgentTests(unittest.TestCase):
    def test_protocol(self):
        value = {"action":"restart","service":"radarr","password":"test-password-123","confirm":True}
        self.assertTrue(valid_restart(value))
        for service in ("dashboard","gluetun","deluge","qbittorrent","--help","../../radarr"):
            self.assertFalse(valid_restart({**value,"service":service}))
        self.assertFalse(valid_restart({**value,"confirm":1}))
        self.assertFalse(valid_restart({**value,"command":"anything"}))
        left,right=socket.socketpair()
        with left,right:
            left.sendall(encode(value))
            self.assertEqual(receive(right),value)

    def test_independent_auth_lock_and_cooldown(self):
        verifier=parse_verifier(make_verifier("test-password-123"))
        value={"action":"restart","service":"radarr","password":"test-password-123","confirm":True}
        now=[100]
        instance=agent.Agent(clock=lambda:now[0])
        with patch.object(agent,"enabled",return_value=True), patch.object(agent,"load_verifier",return_value=verifier), patch.object(agent,"exclusive",return_value=nullcontext()), patch.object(agent,"audit") as audit, patch.object(agent,"restart",return_value="ok") as restart:
            self.assertEqual(instance.handle({**value,"password":"wrong-password"}),"denied")
            restart.assert_not_called()
            self.assertEqual(instance.handle(value),"ok")
            self.assertEqual(instance.handle(value),"limited")
            restart.assert_called_once_with(instance.root,"radarr")
            self.assertEqual([c.args[2] for c in audit.call_args_list],["started","ok"])
            self.assertNotIn(value["password"],str(audit.call_args_list))
            now[0]+=61
            with patch.object(agent,"exclusive",side_effect=BlockingIOError):
                self.assertEqual(instance.handle(value),"busy")
            with patch.object(agent,"audit",side_effect=OSError):
                self.assertEqual(instance.handle(value),"unavailable")
            restart.assert_called_once()

    def test_exact_container_identity(self):
        import json
        record={"Name":"/jelly-radarr","Id":"a"*64,"State":{"Running":True},
                "Config":{"Labels":{"com.docker.compose.project":"jelly-stack","com.docker.compose.service":"radarr"}}}
        with patch.object(agent,"command",side_effect=["radarr\n",json.dumps([record]),""]) as cmd:
            self.assertEqual(agent.restart(ROOT,"radarr"),"ok")
            self.assertEqual(cmd.call_args_list[-1].args[1],["docker","restart","--time","15","a"*64])
        record["Config"]["Labels"]["com.docker.compose.project"]="other"
        with patch.object(agent,"command",side_effect=["radarr\n",json.dumps([record])]) as cmd:
            self.assertEqual(agent.restart(ROOT,"radarr"),"unavailable")
            self.assertEqual(cmd.call_count,2)


if __name__=="__main__":
    unittest.main()
