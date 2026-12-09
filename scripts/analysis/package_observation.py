"""Create and audit a single evidence-preserving CDEA observation package."""
from __future__ import annotations
import argparse, csv, hashlib, json, shutil, tempfile, zipfile
from pathlib import Path, PurePosixPath

METHODS=("Baseline","CDEA")
STUDIES={
 "main":("Main Study","cdea_main_v1","main_id"),
 "small":("Small-Model Study","cdea_small_study","study_id"),
}
def digest(data: bytes)->str: return hashlib.sha256(data).hexdigest()
def canonical(obj: dict)->str:
 return digest(json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode())
def readj(path):
 obj=json.loads(path.read_text(encoding="utf-8"))
 if not isinstance(obj,dict): raise ValueError(f"Expected JSON object: {path}")
 return obj
def safe_path(value):
 p=PurePosixPath(str(value).replace("\\","/"))
 if p.is_absolute() or ".." in p.parts or not p.parts: raise ValueError(f"Unsafe path: {value}")
 return Path(*p.parts)
def validate(source:Path,role:str):
 folder,protocol,idfield=STUDIES[role]; source=source.resolve()
 if not source.is_dir(): raise FileNotFoundError(source)
 for lock in (".main_running.lock",".small_study_running.lock",".pilot_running.lock"):
  if (source/lock).exists(): raise RuntimeError(f"Study is still running: {source}")
 for name in ("manifest.json","model_digests.json","analysis.json","pairs.csv","results.csv","summary.csv"):
  if not (source/name).is_file(): raise FileNotFoundError(source/name)
 m=readj(source/"manifest.json")
 if m.get("protocol")!=protocol or m.get("planned_pairs")!=128 or m.get("planned_episodes")!=256:
  raise ValueError(f"{role} protocol or planned counts mismatch")
 slots=m.get("pairs",[]); ids=[x.get("pair_id") for x in slots]
 if len(slots)!=128 or ids!=[f"pair_{i:03d}" for i in range(1,129)]: raise ValueError(f"{role} frozen schedule mismatch")
 tasks={(x.get("task_group"),x.get("task")) for x in slots}
 if len(tasks)!=32: raise ValueError(f"{role} must cover 32 tasks")
 for field in ("controller_git_commit","openapps_git_commit"):
  if not isinstance(m.get(field),str) or len(m[field])!=40: raise ValueError(f"{role} missing {field}")
 settings=m.get("shared_parameters")
 if not isinstance(settings,dict) or m.get("controller_settings_sha256")!=canonical(settings):
  raise ValueError(f"{role} controller settings hash mismatch")
 sh=m.get("controller_source_hashes")
 if not isinstance(sh,dict) or not sh or m.get("controller_source_sha256")!=canonical(sh):
  raise ValueError(f"{role} controller source hash mismatch")
 if not isinstance(m.get("taskset_sha256"),str) or len(m["taskset_sha256"])!=64: raise ValueError(f"{role} taskset hash missing")
 names=m.get("model_names",{}); digests=m.get("model_checkpoint_digests",{}); locks=readj(source/"model_digests.json")
 if len(names)!=4 or set(names)!=set(digests) or set(names)!=set(locks): raise ValueError(f"{role} requires four locked model identities")
 for label in names:
  if locks[label].get("name")!=names[label] or locks[label].get("digest")!=digests[label] or not digests[label]: raise ValueError(f"{role} model digest mismatch: {label}")
 if role=="small" and (len(m.get("models",[]))!=4 or any(x.get("size")!="small" for x in m["models"])):
  raise ValueError("Small-Model Study requires four Small checkpoints")
 def rows(file):
  with (source/file).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
 pairs,eps=rows("pairs.csv"),rows("results.csv")
 if len(pairs)!=128 or len(eps)!=256 or {x.get("pair_id") for x in pairs}!=set(ids): raise ValueError(f"{role} CSV row counts or pair IDs mismatch")
 indexed={}
 for row in eps:
  key=(row.get("pair_id"),row.get("method"))
  if key in indexed or key[0] not in set(ids) or key[1] not in METHODS: raise ValueError(f"{role} invalid episode index: {key}")
  indexed[key]=row
 if len(indexed)!=256: raise ValueError(f"{role} needs two episode rows per pair")
 for slot in slots:
  pair=source/"episodes"/slot["pair_id"]; report=readj(pair/"pair.json")
  if report.get("controller_git_commit")!=m["controller_git_commit"] or report.get("controller_settings_sha256")!=m["controller_settings_sha256"]: raise ValueError("Pair controller provenance mismatch")
  for method in METHODS:
   row=indexed[(slot["pair_id"],method)]; rel=safe_path(row.get("episode_artifact",""))
   ep_path=source/rel
   if not ep_path.is_file(): raise FileNotFoundError(ep_path)
   ep=readj(ep_path)
   for key,value in (("method",method),("task",slot["task"]),("task_group",slot["task_group"]),("controller_git_commit",m["controller_git_commit"]),("controller_settings_sha256",m["controller_settings_sha256"]),("model_digest",digests[slot["model_label"]])):
    if ep.get(key)!=value: raise ValueError(f"Episode {slot['pair_id']}/{method} {key} mismatch")
   snap=pair/method/"state_snapshot.json"; snapj=readj(snap)
   if snapj.get("pair_id")!=slot["pair_id"] or snapj.get("method")!=method: raise ValueError(f"Snapshot mismatch: {snap}")
   server=pair/method/"server"
   for required in (server/"launcher.json",server/"server.log",server/"databases"):
    if not required.exists(): raise FileNotFoundError(required)
 return {"source":source,"manifest":m,"tasks":sorted([list(x) for x in tasks]),"model_names":names,"digests":digests}
def checksums(folder):
 rows=[]
 for p in sorted(x for x in folder.rglob("*") if x.is_file() and x.name!="checksums.sha256"):
  rows.append(f"{digest(p.read_bytes())}  {p.relative_to(folder).as_posix()}")
 (folder/"checksums.sha256").write_text("\n".join(rows)+"\n",encoding="utf-8")
def verify_checksums(z,prefix):
 name=prefix+"checksums.sha256"; lines=z.read(name).decode().splitlines()
 for line in lines:
  h,rel=line.split("  ",1)
  if digest(z.read(prefix+rel))!=h: raise ValueError("Checksum mismatch: "+rel)
 return len(lines)
def audit_package(path:Path):
 with zipfile.ZipFile(path) as z:
  if z.testzip() is not None: raise ValueError("ZIP integrity failure")
  names=z.namelist(); root="CDEA_Observation_Package/"
  if names.count(root+"README.md")!=1 or sum(n.endswith("README.md") for n in names)!=1: raise ValueError("Expected exactly one root README")
  if any(n.endswith(".ipynb") for n in names): raise ValueError("Notebook must not be packaged")
  root_count=verify_checksums(z,root); manifests={}; counts={}
  for role,(folder,protocol,idfield) in STUDIES.items():
   prefix=root+folder+"/"; m=readj_bytes(z.read(prefix+"manifest.json"))
   if m.get("protocol")!=protocol: raise ValueError("Protocol mismatch")
   pairs=list(csv.DictReader(z.read(prefix+"pairs.csv").decode("utf-8-sig").splitlines()))
   eps=list(csv.DictReader(z.read(prefix+"results.csv").decode("utf-8-sig").splitlines()))
   if len(pairs)!=128 or len(eps)!=256 or len([n for n in names if n.startswith(prefix+"episodes/") and n.endswith("/pair.json")])!=128 or len([n for n in names if n.startswith(prefix+"episodes/") and n.endswith("/episode/episode.json")])!=256: raise ValueError("Packaged artifact counts mismatch")
   counts[role]={"pairs":len(pairs),"episodes":len(eps),"checksums":verify_checksums(z,prefix)}
   manifests[role]=m
  a,b=manifests["main"],manifests["small"]
  for field in ("controller_git_commit","openapps_git_commit","controller_settings_sha256","controller_source_sha256","controller_source_hashes","shared_parameters","taskset_sha256"):
   if a.get(field)!=b.get(field): raise ValueError("Cross-study provenance mismatch: "+field)
  if {(x["task_group"],x["task"]) for x in a["pairs"]}!={(x["task_group"],x["task"]) for x in b["pairs"]}: raise ValueError("Task roster mismatch")
  return {"zip_integrity":"pass","root_checksums":root_count,"studies":counts,"controller_commit":a["controller_git_commit"],"openapps_commit":a["openapps_git_commit"],"readmes":1,"notebooks":0}
def readj_bytes(data):
 x=json.loads(data)
 if not isinstance(x,dict): raise ValueError("Expected JSON object")
 return x
def build(main_dir,small_dir,output):
 a=validate(Path(main_dir),"main"); b=validate(Path(small_dir),"small")
 for field in ("controller_git_commit","openapps_git_commit","controller_settings_sha256","controller_source_sha256","controller_source_hashes","shared_parameters","taskset_sha256"):
  if a["manifest"].get(field)!=b["manifest"].get(field): raise ValueError("Main/Small controller mismatch: "+field)
 if a["tasks"]!=b["tasks"]: raise ValueError("Main/Small taskset mismatch")
 output=Path(output).resolve(); output.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(dir=output.parent) as temp:
  root=Path(temp)/"CDEA_Observation_Package"; root.mkdir()
  for role,study in (("main",a),("small",b)):
   folder=STUDIES[role][0]; dest=root/folder
   shutil.copytree(study["source"],dest,ignore=shutil.ignore_patterns("*.tmp","*.pyc","__pycache__",".main_running.lock",".small_study_running.lock","checksums.sha256","model_registry.json"))
   models=[]
   for label,name in study["model_names"].items():
    meta=next((x for x in study["manifest"].get("models",[]) if x.get("label")==label),{})
    models.append({"label":label,"name":name,"digest":study["digests"][label],"size":meta.get("size","large"),"family":meta.get("family")})
   (dest/"model_registry.json").write_text(json.dumps({"models":models},indent=2)+"\n")
   checksums(dest)
  (root/"controller_reference.json").write_text(json.dumps({"repository":"WincentCP/cua-constraint-agent","commit":a["manifest"]["controller_git_commit"],"shared_settings_sha256":a["manifest"]["controller_settings_sha256"],"shared_source_sha256":a["manifest"]["controller_source_sha256"],"openapps_commit":a["manifest"]["openapps_git_commit"]},indent=2)+"\n")
  (root/"shared_controller_settings.json").write_text(json.dumps(a["manifest"]["shared_parameters"],indent=2)+"\n")
  (root/"source_references.json").write_text(json.dumps({"controller_source_hashes":a["manifest"]["controller_source_hashes"],"main_plan_sha256":a["manifest"].get("main_plan_sha256"),"small_plan_sha256":b["manifest"].get("plan_sha256"),"taskset_sha256":a["manifest"]["taskset_sha256"]},indent=2)+"\n")
  (root/"README.md").write_text(f"""# CDEA Observation Package

Main Study: 32 tasks, four large-model checkpoints, 128 matched pairs and 256 episode records.

Small-Model Study: the same 32 tasks, four small-model checkpoints, 128 matched pairs and 256 episode records.

Shared controller commit: {a['manifest']['controller_git_commit']}
Shared OpenApps commit: {a['manifest']['openapps_git_commit']}
Shared settings SHA-256: {a['manifest']['controller_settings_sha256']}

Each study preserves manifests, model registries and digest locks, CSV/JSON
reports, pair reports, episode traces, BrowserGym observations, state snapshots,
launcher records, server logs and captured database directories. The archive
contains one root README and excludes notebooks and unrelated analysis output.

Synthetic offline CI fixtures are not included in this observation package.
Invalid attempts remain recorded; missing episodes are never fabricated.
""",encoding="utf-8")
  checksums(root)
  with zipfile.ZipFile(output,"w",zipfile.ZIP_DEFLATED,compresslevel=6) as z:
   for p in sorted(x for x in root.rglob("*") if x.is_file()):
    name="CDEA_Observation_Package/"+p.relative_to(root).as_posix()
    info=zipfile.ZipInfo(name,(1980,1,1,0,0,0)); info.compress_type=zipfile.ZIP_DEFLATED; info.external_attr=0o100644<<16
    z.writestr(info,p.read_bytes())
 return {"output":str(output),"audit":audit_package(output)}
def main():
 p=argparse.ArgumentParser(description=__doc__); p.add_argument("--main-dir",required=True,type=Path); p.add_argument("--small-dir",required=True,type=Path); p.add_argument("--output",type=Path,default=Path("CDEA_Observation_Package.zip")); a=p.parse_args()
 print(json.dumps(build(a.main_dir,a.small_dir,a.output),indent=2)); return 0
if __name__=="__main__": raise SystemExit(main())
