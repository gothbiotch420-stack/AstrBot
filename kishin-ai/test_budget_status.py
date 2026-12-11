"""Offline coverage of owner budget display."""
import ast
import pathlib
import unittest
from unittest.mock import Mock
ROOT=pathlib.Path(__file__).resolve().parent

def status(calls, durable):
    tree=ast.parse((ROOT/"start-preview.py").read_text())
    node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="effective_model_budget")
    ns={"calls":calls,"credit_rpc":Mock(return_value=durable)}
    exec(compile(ast.Module(body=[node],type_ignores=[]),"<budget-status>","exec"),ns)
    return ns["effective_model_budget"](100000)

class OwnerBudget(unittest.TestCase):
    def test_durable_lower(self):
        self.assertEqual(status([],{"remaining":3,"limit":20,"seconds_until_slot":0})["remaining"],3)
    def test_local_lower(self):
        self.assertEqual(status([99999]*19,{"remaining":8,"limit":20,"seconds_until_slot":0})["remaining"],1)
    def test_restart_does_not_restore_budget(self):
        data=status([],{"remaining":0,"limit":20,"seconds_until_slot":1800})
        self.assertEqual((data["remaining"],data["seconds_until_slot"]),(0,1800))
    def test_invalid_response(self):
        with self.assertRaises(RuntimeError):
            status([],{"remaining":99,"limit":20,"seconds_until_slot":0})

if __name__=="__main__":
    unittest.main()
