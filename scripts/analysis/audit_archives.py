"""Read legacy-compatible study archives and audit the observation package."""
import argparse,csv,hashlib,io,json,zipfile
from pathlib import Path
PROTOCOLS={"main":{"cdea_main_v1"},"small":{"cdea_small_study"}}
METHODS={"Baseline","CDEA"}
def read_source(path:Path,role:str)->dict:
 if not path.is_file(): raise FileNotFoundError(path)
 with zipfile.ZipFile(path) as z:
  if z.testzip() is not None: raise ValueError(f"Corrupt ZIP: {path}")
  matches=[n for n in z.namelist() if n.endswith("manifest.json") and n.count("/")<=1]
  if len(matches)!=1: raise ValueError("Archive must contain exactly one manifest.json")
  prefix=matches[0][:-len("manifest.json")]; manifest=json.loads(z.read(matches[0]))
  protocol=manifest.get("protocol")
  if protocol not in PROTOCOLS[role]: raise ValueError(f"Unsupported {role} protocol: {protocol}")
  def rows(name): return list(csv.DictReader(io.StringIO(z.read(prefix+name).decode("utf-8-sig"))))
  pairs,episodes=rows("pairs.csv"),rows("results.csv")
 if int(manifest.get("planned_pairs",-1))!=128 or len(pairs)!=128 or len(manifest.get("pairs",[]))!=128: raise ValueError(f"{role} pair count must be 128")
 if int(manifest.get("planned_episodes",-1))!=256 or len(episodes)!=256: raise ValueError(f"{role} episode count must be 256")
 ids=[x.get("pair_id") for x in pairs]; roster=[x.get("pair_id") for x in manifest["pairs"]]
 if len(set(ids))!=128 or set(ids)!=set(roster): raise ValueError(f"{role} pair IDs mismatch")
 slots=[(x.get("pair_id"),x.get("method")) for x in episodes]
 if len(set(slots))!=256 or any(p not in set(ids) or m not in METHODS for p,m in slots): raise ValueError(f"{role} episode IDs/methods mismatch")
 eps={slot:ep for slot,ep in zip(slots,episodes)}; valid_pairs=0
 for pair in pairs:
  valid=str(pair.get("paired_valid","")).lower() in {"true","1"}
  if role=="small" and pair.get("size")!="small": raise ValueError("Small-Model Study must contain only small checkpoints")
  if valid:
   valid_pairs+=1
   for method,key in (("Baseline","baseline_success"),("CDEA","cdea_success")):
    ep=eps[(pair["pair_id"],method)]
    expected=str(pair.get(key,"")).lower(); recorded=str(ep.get("paired_analysis_success","")).lower()
    if expected not in {"true","false","1","0"} or recorded!=expected: raise ValueError(f"Pair/episode result mismatch: {pair['pair_id']}/{method}")
    official=str(ep.get("official_success_raw","")).lower()
    if official and official!=recorded: raise ValueError(f"Official reward mismatch: {pair['pair_id']}/{method}")
 tasks={(x.get("task_group"),x.get("task")) for x in pairs}; models={x.get("model_label") for x in pairs}
 if len(tasks)!=32 or len(models)!=4: raise ValueError(f"{role} roster must contain 32 tasks and four models")
 return {"archive":path.name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"protocol":protocol,"planned_pairs":128,"planned_episodes":256,"valid_pairs":valid_pairs,"task_ids":sorted(tasks),"checkpoints":sorted(models)}
def audit(main_path:Path,small_path:Path)->dict:
 main=read_source(main_path,"main"); small=read_source(small_path,"small")
 if main["task_ids"]!=small["task_ids"]: raise ValueError("Main Study and Small-Model Study tasksets differ")
 return {"main":{k:v for k,v in main.items() if k!="task_ids"},"small":{k:v for k,v in small.items() if k!="task_ids"},"unique_tasks":32,"selected_pairs_total":256,"scope":"Archive consistency check; not an independent runtime attestation."}
def main_cli():
 from package_observation import audit_package
 p=argparse.ArgumentParser(description=__doc__); p.add_argument("package",nargs="?",type=Path); p.add_argument("--main",type=Path); p.add_argument("--small",type=Path); a=p.parse_args()
 if a.package: report=audit_package(a.package)
 elif a.main and a.small: report=audit(a.main,a.small)
 else: p.error("Supply a package ZIP or both --main and --small archives")
 print(json.dumps(report,ensure_ascii=False,indent=2)); return 0
if __name__=="__main__": raise SystemExit(main_cli())
