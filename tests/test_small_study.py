"""Small-Model Study contracts; no browser or model service required."""
import copy
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/browsergym"))
import small_study as ext


class SmallStudyContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan, cls.models, cls.roster = ext.load()
        cls.tasks = ext.validate(cls.plan, cls.models, cls.roster)
        cls.schedule = ext.schedule(cls.plan, cls.models, cls.tasks)

    def test_registry_contains_only_four_small_checkpoints(self):
        self.assertEqual(self.plan["protocol"], "cdea_small_study")
        self.assertEqual(len(self.models), 4)
        self.assertEqual({m["size"] for m in self.models}, {"small"})
        self.assertEqual({m["family"] for m in self.models},
                         {"qwen3.5", "ministral3", "granite4.1", "xlam2"})
        self.assertEqual(len({m["label"] for m in self.models}), 4)
        self.assertFalse(any("-8b" in m["label"] or "-9b" in m["label"] for m in self.models))

    def test_128_pairs_256_episode_slots(self):
        self.assertEqual(len(self.tasks), 32)
        self.assertEqual(len(self.schedule), 128)
        self.assertEqual(self.schedule, ext.schedule(self.plan, self.models, self.tasks))
        self.assertEqual(sum(x["stratum"] == "bank_information" for x in self.schedule), 20)
        self.assertEqual(len({(x["task_group"],x["task"],x["model_label"]) for x in self.schedule}), 128)
        self.assertTrue(all(x["size"] == "small" for x in self.schedule))
        self.assertTrue(all(set(x["order"]) == {"Baseline","CDEA"} for x in self.schedule))

    def test_main_and_small_use_the_same_controller_controls(self):
        import main as main_study

        engine = ext.experiment_engine
        main_plan = ext.pilot.load_object(main_study.MAIN_PLAN)
        self.assertIs(main_study.experiment_engine, engine)
        self.assertEqual(main_study.METHODS, ("Baseline", "CDEA"))
        self.assertEqual(ext.METHODS, main_study.METHODS)
        self.assertEqual(main_plan["pinned_openapps_commit"], self.plan["pinned_openapps_commit"])
        self.assertEqual(engine.study_controller_parameters(main_plan),
                         engine.study_controller_parameters(self.plan))
        self.assertNotEqual(main_plan["model_labels"], self.plan["model_labels"])
        for field, value in {"headless": False, "bid_click_timeout_ms": 3000}.items():
            drifted = {**self.plan, field: value}
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                ext.validate(drifted, self.models, self.roster)

    def test_reject_main_study_configuration(self):
        for key,value in (("num_ctx", 4096), ("max_steps",30),
                          ("planned_matched_pairs",256), ("planned_episodes",512),
                          ("protocol","cdea_main_v1")):
            bad=copy.deepcopy(self.plan)
            bad[key]=value
            with self.assertRaises(ValueError):
                ext.validate(bad,self.models,self.roster)
        bad_models=copy.deepcopy(self.models)
        bad_models[0]["size"]="large"
        with self.assertRaises(ValueError):
            ext.validate(self.plan,bad_models,self.roster)
        bad_models=copy.deepcopy(self.models)
        bad_models[0]["family"]=bad_models[1]["family"]
        with self.assertRaises(ValueError):
            ext.validate(self.plan,bad_models,self.roster)

    def test_four_checkpoint_identity_gate(self):
        tags=[{"name":m["name"],"digest":"sha256:"+m["label"]} for m in self.models]
        good=ext.identities_for(self.plan,self.models,"http://127.0.0.1:11434",
                                client=lambda url,timeout:{"models":tags})
        self.assertEqual(len(good),4)
        with self.assertRaises(LookupError):
            ext.identities_for(self.plan,self.models,"http://127.0.0.1:11434",
                               client=lambda url,timeout:{"models":tags[:-1]})

    def test_output_keeps_invalid_and_unstarted_slots(self):
        tags=[{"name":m["name"],"digest":"sha256:"+m["label"]} for m in self.models]
        identities=ext.identities_for(self.plan,self.models,"http://127.0.0.1:11434",
                                      client=lambda url,timeout:{"models":tags})
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory)/"small_trial"
            folder.mkdir()
            manifest=ext.manifest(folder.name,self.plan,self.models,self.roster,
                                  self.schedule,identities,"controller-sha")
            self.assertEqual(manifest["planned_pairs"],128)
            self.assertEqual(manifest["planned_episodes"],256)
            ext.pilot.atomic_json(folder/"manifest.json",manifest)
            result=ext.report_outputs(folder,manifest)
            self.assertEqual(result["protocol"],"cdea_small_study")
            self.assertEqual(result["valid_pairs"],0)
            self.assertEqual(result["not_started_pairs"],128)
            self.assertNotIn("interactions",result)
            def count(file):
                with (folder/file).open(newline="",encoding="utf-8-sig") as stream:
                    return len(list(csv.DictReader(stream)))
            self.assertEqual(count("results.csv"),256)
            self.assertEqual(count("pairs.csv"),128)
            self.assertEqual(count("summary.csv"),32)
            (folder/"episodes"/self.schedule[0]["pair_id"]).mkdir(parents=True)
            result=ext.report_outputs(folder,manifest)
            self.assertEqual(result["invalid_pairs"],1)
            self.assertEqual(result["not_started_pairs"],127)

    def test_shared_controller_fingerprints_and_output_paths_match(self):
        import main as main_study

        main_plan = ext.pilot.load_object(main_study.MAIN_PLAN)
        engine = ext.experiment_engine
        self.assertEqual(engine.controller_identity(main_plan),
                         engine.controller_identity(self.plan))
        self.assertEqual(main_study.OUTPUT_ROOT.name, "main_study")
        self.assertEqual(ext.OUTPUT_ROOT.name, "small_model_study")

    def test_dry_run_excludes_large_checkpoints(self):
        self.assertEqual(ext.main(["--dry-run"]),0)


if __name__ == "__main__":
    unittest.main()
