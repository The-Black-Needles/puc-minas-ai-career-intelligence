"""Valida a preparação de C3 em memória. A prova de commit exige PostgreSQL."""
import unittest
from datetime import datetime
from copy import deepcopy
from unittest.mock import patch
from uuid import uuid4

from aici import source, store
from aici.evaluate import evaluate


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.plan = p = source.plan("SIM", 1)
        self.run = run = uuid4()
        self.app = dict(s="SIM", step=1, seq=1, creator=run, effects={}, kind="DADOS")
        parts = [source.parse(p, name, source.acquire(p, name)) for name in p["parts"]]
        state, [row], _ = source.reconcile(parts)
        self.assertEqual(state, "OK")
        self.targets = []
        for profile in p["profiles"]:
            result = evaluate(row, profile, p)
            self.targets.append(dict(
                s="SIM", k=row["id"], n=1, p=profile["id"], v=profile["version"],
                g=p["G"], e=p["E"], x=p["X"], u=p["U"], state="FEITO", result=result,
                digest=store._digest(result), profile=profile, fact_hash=store._digest(profile["facts"]),
                data=row, seq=1, cut_seq=1, url=row["url"], part=row["part"], attempt=1, run=run,
                sha256=p["parts"][row["part"]]["sha256"], line=row["line"], line_hash=row["line_hash"],
                captured_at=datetime.fromisoformat(p["captured_at"]), producer=run,
            ))

    def reports(self):
        return store._reports(self.targets, self.plan, self.app, self.run)

    def test_profile_isolation(self):
        reports = self.reports()
        self.assertEqual(set(reports), {"OP", "F:2", "T:2"})
        self.assertEqual(reports["OP"]["new"], 2)
        self.assertNotIn("items", reports["OP"])
        for scope in ("T:2", "F:2"):
            [item] = reports[scope]["items"]
            self.assertEqual(item["q"]["p"], scope[0])
            self.assertEqual(item["profile_version"], item["q"]["v"])

    def test_swapped_fact_even_after_rehash(self):
        a, b = self.targets
        destination = next(c for c in a["result"]["criteria"] if c["facts"])
        foreign = next(c for c in b["result"]["criteria"] if c["facts"])
        destination["facts"][0] = foreign["facts"][0]
        a["digest"] = store._digest(a["result"])
        with self.assertRaisesRegex(ValueError, "Fato"):
            self.reports()

    def test_tampered_evidence_even_after_rehash(self):
        a = self.targets[0]
        ev = next(c for c in a["result"]["criteria"] if c["evidence"])
        ev["evidence"][0]["quote"] += "!"
        a["digest"] = store._digest(a["result"])
        with self.assertRaisesRegex(ValueError, "fonte"):
            self.reports()

    def test_missing_profile_and_unfinished_target(self):
        one = self.targets.pop()
        with self.assertRaises(ValueError):
            self.reports()
        self.targets.append(one)
        one["state"] = "PENDENTE"
        with self.assertRaises(ValueError):
            self.reports()

    def test_config_preserves_capture(self):
        before = source.plan("CFG", 2)
        after = source.plan("CFG", 3)
        self.assertEqual(store._capture(before), store._capture(after))
        self.assertNotEqual(store._digest(before), store._digest(after))

    def test_terminal_partition_accounting(self):
        for series, duplicates, conflicts, invalid in (
            ("DUP", 1, 0, 0), ("CLASH", 0, 2, 0), ("BAD", 0, 0, 1)
        ):
            p = source.plan(series, 2)
            attempts = [dict(effective=False, state="UNAVAILABLE", meta=dict(rows=0))]
            for name in p["parts"]:
                attempts.append(dict(effective=True, **source.parse(p, name, source.acquire(p, name))))
            lines = sum(attempt["meta"]["rows"] for attempt in attempts)
            proof = store._p1(dict(expected=len(p["parts"]), attempts=attempts, lines=lines))
            self.assertEqual(proof["duplicates"], duplicates)
            self.assertEqual(proof["conflicting_lines"], conflicts)
            self.assertEqual(proof["invalid_lines"], invalid)
            self.assertEqual(proof["unavailable"], 0)
            self.assertEqual(proof["missing"], 0)
            self.assertEqual(proof["unclassified"], 0)

    def test_valid_quotes_swapped_between_criteria(self):
        target = self.targets[0]
        a, b = next((a, b) for a in target["result"]["criteria"]
                    for b in target["result"]["criteria"]
                    if a["evidence"] and b["evidence"] and a["evidence"] != b["evidence"])
        a["evidence"], b["evidence"] = b["evidence"], a["evidence"]
        target["digest"] = store._digest(target["result"])
        with self.assertRaisesRegex(ValueError, "canônica"):
            self.reports()

    def test_free_text_and_extra_field_after_rehash(self):
        target, other = self.targets
        copied = next(iter(other["profile"]["facts"].values()))
        for field in ("reason", "extra"):
            mutated = deepcopy(target)
            mutated["result"]["criteria"][0][field] = copied
            mutated["digest"] = store._digest(mutated["result"])
            with self.assertRaisesRegex(ValueError, "canônica"):
                store._verify(mutated, self.plan)

    def test_reuse_requires_approved_q_without_new_evaluation(self):
        frozen = deepcopy(self.reports())
        for target in self.targets:
            approved = frozen[f'{target["p"]}:{target["v"]}']
            target.update(state="REUSADO", step=2, origin_step=1,
                          approved=approved, approved_hash=store._digest(approved))
        self.app.update(step=2, kind="CONFIG")
        with patch("aici.evaluate.evaluate", side_effect=AssertionError("recálculo indevido")):
            self.assertEqual(self.reports()["OP"]["reused"], 2)
            target = self.targets[0]
            target["result"]["criteria"][0]["reason"] += "!"
            target["digest"] = store._digest(target["result"])
            with self.assertRaisesRegex(ValueError, "reutilizada"):
                self.reports()
            target["approved"] = None
            with self.assertRaisesRegex(ValueError, "produtor"):
                self.reports()
