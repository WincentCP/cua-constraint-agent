import unittest
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts/analysis"))
import package_observation as package

class PackageContracts(unittest.TestCase):
 def test_hash_is_order_independent(self):
  self.assertEqual(package.canonical({"a":1,"b":2}),package.canonical({"b":2,"a":1}))
 def test_safe_path_rejects_traversal(self):
  with self.assertRaises(ValueError): package.safe_path("../outside")
 def test_study_names_and_counts_are_frozen(self):
  self.assertEqual(package.STUDIES["main"][0],"Main Study")
  self.assertEqual(package.STUDIES["small"][0],"Small-Model Study")
  self.assertEqual(package.METHODS,("Baseline","CDEA"))
if __name__=="__main__": unittest.main()
