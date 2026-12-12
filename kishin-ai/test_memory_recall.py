"""Customer memory route regression checks. No provider requests."""
import ast,re,pathlib,unittest
ROOT=pathlib.Path(__file__).resolve().parent
def load():
 tree=ast.parse((ROOT/"start-preview.py").read_text())
 nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ("topic_words","explicit_memory_recall")]
 ns={"re":re};exec(compile(ast.Module(body=nodes,type_ignores=[]),"<memory-route>","exec"),ns)
 return ns["explicit_memory_recall"]
class Memory(unittest.TestCase):
 def test_exact_recall(self):
  self.assertIn("silver crescent moon",load()("what fictional QA makeup preference did i explicitly save in memory?".replace("save","saved"),["Fictional QA preference: silver crescent moon makeup."]))
 def test_actual_prompt(self):
  self.assertIn("silver crescent moon",load()("what fictional QA makeup preference did i explicitly save in memory?",["Fictional QA preference: silver crescent moon makeup."]))
 def test_no_memory(self):
  self.assertIn("don't have any",load()("what did i save in memory?",[]))
 def test_not_owner_or_unrelated(self):
  f=load();self.assertIsNone(f("what is your model memory?",["unrelated"]));self.assertIsNone(f("show my saved memories",None));self.assertIsNone(f("what is a gothic look?",["secret"]))
 def test_relevance(self):
  result=load()("what makeup preference did i save in memory?",["Fictional QA preference: silver crescent moon makeup.","favorite snack: pretzels"])
  self.assertIn("silver",result);self.assertNotIn("pretzels",result)
if __name__=="__main__":unittest.main()
