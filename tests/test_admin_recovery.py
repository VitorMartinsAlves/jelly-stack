import sys
from pathlib import Path
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"scripts"),str(ROOT/"dashboard")]
import admin_recovery
from admin_protocol import valid_recovery

class RecoveryTests(unittest.TestCase):
    def test_allowlist(self):
        data={"action":"restore","service":"snapshot-20261208T000000Z-123","password":"test-password-123","confirm":True}
        self.assertTrue(valid_recovery(data))
        self.assertFalse(valid_recovery({**data,"service":"../../etc"}))
        self.assertFalse(valid_recovery({**data,"confirm":False}))
        self.assertFalse(valid_recovery({**data,"action":"shell"}))
        self.assertEqual(admin_recovery.args_for(ROOT,"backup",""),["bash","scripts/backup.sh"])
        self.assertEqual(admin_recovery.args_for(ROOT,"update",""),["bash","update.sh"])
        with self.assertRaises(ValueError):admin_recovery.args_for(ROOT,"restore","../config")
    def test_recovery_child(self):
        job={"action":"backup","target":"","operation":"test"}
        with patch.object(admin_recovery,"publish") as publish,patch.object(admin_recovery.subprocess,"run") as run:
            run.return_value.returncode=0
            audit=[]
            admin_recovery.execute(ROOT,job,{},audit.append)
            self.assertEqual(audit,["ok"])
            self.assertEqual(publish.call_args.args[1]["result"],"ok")
            self.assertEqual(run.call_args.args[0],["bash","scripts/backup.sh"])

if __name__=="__main__":unittest.main()
