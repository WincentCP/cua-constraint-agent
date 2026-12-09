"""Audit the generated CDEA observation archive."""
import argparse,json
from pathlib import Path
from package_observation import audit_package

def main():
 p=argparse.ArgumentParser(description=__doc__); p.add_argument("package",nargs="?",type=Path,default=Path("CDEA_Observation_Package.zip")); a=p.parse_args()
 print(json.dumps(audit_package(a.package),indent=2)); return 0
if __name__=="__main__": raise SystemExit(main())
