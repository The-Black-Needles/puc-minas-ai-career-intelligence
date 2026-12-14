"""Invariantes sintéticos, sem tabela de vereditos por vaga ou cenário."""
import csv
import hashlib
import json
import unittest
from unittest.mock import patch

from aici.concepts import PHRASES
from aici.evaluate import (
    CONFLICT, DATA, NO, SUPPLEMENT, UNKNOWN, YES, _decision, _or_state,
    evaluate, profiles, regression, validate_ex1, verify_evidence,
)

SIM = dict(source="SIM", G="G1", E="E1", X="SIM1", U="SEM")
HIST = dict(SIM, source="Jobicy", X="EX1")


def trial(text, person, plan=SIM):
    return evaluate(dict(id="S900", jobTitle="Outro", evidence=text), person, plan)


class EvaluationTests(unittest.TestCase):
    def test_profile_delta(self):
        old, stable = profiles()
        new, same = profiles(3)
        self.assertEqual(stable, same)
        self.assertEqual([k for k in old["facts"] if old["facts"][k] != new["facts"][k]], ["T3"])
        self.assertEqual(new["version"], 3)
        self.assertNotIn("B2", new["facts"]["T3"])
        self.assertNotIn("não atingir", new["facts"]["T3"])
        self.assertIn("lê inglês C1.", new["facts"]["T3"])

    def test_identity_is_not_evidence(self):
        text = "Remoto no Brasil. SQL required. Rust desejável."
        p = profiles()[0]
        original = trial(text, p)
        changed = evaluate(dict(id="S902", jobTitle="Título incompatível", evidence=text), p, SIM)
        self.assertEqual(original, changed)
        clone = dict(p, id="Pessoa", facts={str(i): t for i, t in enumerate(p["facts"].values())})
        self.assertEqual(trial(text, clone)["decision"], original["decision"])
        self.assertEqual(original["decision"], "PRIORIZAR")
        self.assertEqual(trial(text, clone, dict(SIM, G="G2"))["decision"], "REVISAR")
        self.assertEqual(trial(text + " Texto não previsto.", p)["decision"], "REVISAR")

    def test_missing_is_not_denied(self):
        text = "Remoto no Brasil. Criar agente com ferramenta. Rust desejável. Cláusula inédita."
        t, f = profiles()
        self.assertEqual(trial(text, f)["decision"], "INCOMPATIVEL")
        del f["facts"]["F2"]
        self.assertEqual(trial(text, f)["decision"], "REVISAR")
        t["facts"]["extra"] = "Nunca construiu agentes."
        result = trial(text, t)
        self.assertEqual(result["decision"], "REVISAR")
        conflict = next(c for c in result["criteria"] if c["state"] == CONFLICT)
        self.assertEqual(len(conflict["facts"]), 2)
        self.assertTrue(conflict["question"])

    def test_integration_requires_one_explicit_statement(self):
        relation = "agente_rest_python"
        task = next(phrase for phrase, codes in PHRASES.items() if relation in codes)
        text = f"Remoto no Brasil. {task}. Aceita-se laboratório."
        separate = next(p for p in profiles() if trial("Remoto no Brasil. Criar agente com ferramenta.",
                                                     p)["decision"] == "PRIORIZAR")
        person = dict(separate, id="Outro", facts={str(i): v for i, v in enumerate(separate["facts"].values())})
        for facts in (person["facts"], {"junto": " ".join(person["facts"].values())}):
            result = trial(text, dict(person, facts=facts))
            criteria = {c["code"]: c for c in result["criteria"]}
            self.assertEqual(result["decision"], "REVISAR")
            self.assertEqual(criteria[relation]["state"], UNKNOWN)
            self.assertTrue(criteria[relation]["question"])
            for part in ("agente_ferramenta", "rest", "python"):
                self.assertEqual(criteria[part]["state"], YES)
        positive = "Em Python, criei um agente que seleciona e chama uma ferramenta REST."
        linked = dict(person, facts={**person["facts"], "prova": positive})
        result = trial(text, linked)
        self.assertEqual(result["decision"], "PRIORIZAR")
        proof = next(c for c in result["criteria"] if c["code"] == relation)
        self.assertEqual([f["text"] for f in proof["facts"]], [positive])
        denial = "Nunca integrei um agente a uma ferramenta REST em Python."
        denied = dict(person, facts={**person["facts"], "registro": denial})
        self.assertEqual(trial(text, denied)["decision"], "INCOMPATIVEL")

    def test_precedence(self):
        self.assertEqual(_or_state([NO, NO]), NO)
        self.assertEqual(_or_state([NO, UNKNOWN]), UNKNOWN)
        self.assertEqual(_or_state([NO, CONFLICT, UNKNOWN]), CONFLICT)
        self.assertEqual(_or_state([CONFLICT, YES]), YES)
        criteria = [dict(kind="material", state=NO), dict(kind="obrigatorio", state=CONFLICT)]
        self.assertEqual(_decision(criteria), "REVISAR")
        self.assertEqual(_decision(criteria + [dict(kind="obrigatorio", state=NO)]), "INCOMPATIVEL")

    def test_regression_coverage(self):
        results = regression()
        self.assertEqual(results, regression())
        self.assertEqual(len({(r["id"], r["profile_id"]) for r in results}), 24)
        for r in results:
            for c in r["criteria"]:
                self.assertNotEqual(c["code"], "inedito")
                if c["state"] in (CONFLICT, UNKNOWN):
                    self.assertTrue(c["question"])
                for fact in c["facts"]:
                    self.assertEqual(r["profile_id"], fact["profile_id"])

    def test_ex1_integrity(self):
        raw = (DATA / "J1-AC.csv").read_bytes()
        entries = validate_ex1(raw)
        self.assertEqual(sum(len(e["segments"]) for e in entries.values()), 32)
        with self.assertRaises(ValueError):
            validate_ex1(raw + b"\n")
        for key, bad in (("position", 0), ("quote", "troca")):
            ex = json.loads((DATA / "Procedencia_e_Criterios_J1-AC_041.json").read_bytes())
            ex["entries"][0]["segments"][0][key] = bad
            with patch("aici.evaluate._curation", return_value=ex), self.assertRaises(ValueError):
                validate_ex1(raw)

    def test_references_and_supplement(self):
        with (DATA / "J1-AC.csv").open(encoding="utf-8") as file:
            rows = list(csv.DictReader(file))
        delta = 0
        for row in rows:
            row["jobGeo"] = sorted(set(x.strip() for x in row["jobGeo"].split(",")))
            profile = profiles()[0]
            base = evaluate(row, profile, HIST)
            alt_plan = dict(HIST, U=SUPPLEMENT)
            alt = evaluate(row, profile, alt_plan)
            delta += int(base["criteria"] != alt["criteria"])
            for result, plan in ((base, HIST), (alt, alt_plan)):
                for c in result["criteria"]:
                    for ev in c["evidence"]:
                        self.assertTrue(verify_evidence(row, ev, plan))
                        self.assertFalse(verify_evidence(row, dict(ev, position=-1), plan))
                        if ev["source"] == SUPPLEMENT:
                            self.assertFalse(verify_evidence(row, ev, HIST))
                    for fact in c["facts"]:
                        original = profile["facts"][fact["id"]]
                        self.assertEqual(fact["text"], original)
                        self.assertEqual(fact["hash"], hashlib.sha256(original.encode()).hexdigest())
            with self.assertRaises(ValueError):
                evaluate(dict(row, evidence=row["evidence"] + "!"), profile, HIST)
        self.assertEqual(delta, 1)

    def test_sim_isolation(self):
        with self.assertRaises(ValueError):
            trial("", profiles()[0], dict(SIM, U=SUPPLEMENT))
        row = dict(evidence="Remoto no Brasil. SQL required.")
        for c in evaluate(row, profiles()[0], SIM)["criteria"]:
            for ev in c["evidence"]:
                self.assertTrue(verify_evidence(row, ev, SIM))
                self.assertFalse(verify_evidence(row, dict(ev, quote="outra"), SIM))
        self.assertFalse(verify_evidence(row, {"position": 1}, SIM))
