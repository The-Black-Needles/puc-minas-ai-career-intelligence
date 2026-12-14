"""AICI-CD-1. Avaliação local de um vocabulário finito, sem inferência por identidade."""
import csv
import hashlib
import io
import json
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from .concepts import (
    ACCEPTANCE, ALTERNATIVES, CLAIMS, LIMITS, MONTHS, OPTIONAL, PHRASES, QUESTIONS, TERRITORIES,
)

DATA = Path(__file__).resolve().parent.parent / "data"
CSV_HASH = "9f1ff12351b4032b5e87e9e5fa8fdbc84537550b3b837aa662e0819bd76225ea"
EX_HASH = "f11bed9c871f670cdfa7a9cfe5a63254cbfec3343ea9f125a00e443d7bed59a5"
PROFILE_HASH = "9ca52a323a1b96a3064a6a17e4d5c738e100eaa97f526ddc29e0d87863efb7c4"
SUPPLEMENT = "P2-161528-v1"
YES, NO, UNKNOWN, CONFLICT = "SUFICIENTE", "CONTRADICAO", "DESCONHECIDO", "CONFLITO"


def _canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _read(name, expected):
    raw = (DATA / name).read_bytes()
    if _sha(raw) != expected:
        raise ValueError(f"Alteração de insumo versionado em {name}")
    return json.loads(raw.decode("utf-8"))


def _scenarios():
    return _read("Perfis_e_Cenarios_041.json", PROFILE_HASH)


def _curation():
    return _read("Procedencia_e_Criterios_J1-AC_041.json", EX_HASH)


def validate_ex1(csv_bytes):
    """Valida bytes, IDs, links, campos originais e todos os segmentos antes de N1."""
    if len(csv_bytes) != 3563 or _sha(csv_bytes) != CSV_HASH:
        raise ValueError("CSV fora da revisão EX1")
    ex = _curation()
    if (ex["version"], ex["source"], ex["artifact"]["sha256"]) != ("EX1", "Jobicy", CSV_HASH):
        raise ValueError("Procedência inválida")
    rows = list(csv.DictReader(io.StringIO(csv_bytes.decode("utf-8"), newline=""), strict=True))
    originals = {r["id"]: r for r in rows}
    entries = {e["id"]: e for e in ex["entries"]}
    if not (len(rows) == len(originals) == len(entries) == len(ex["entries"]) == 11
            and entries.keys() == originals.keys()):
        raise ValueError("Conjunto de IDs divergente")
    count = 0
    for key, entry in entries.items():
        row = originals[key]
        raw = row["evidence"]
        if row["url"] != entry["link"] or _sha(raw.encode()) != entry["evidence_sha256"]:
            raise ValueError("URL ou evidência trocada")
        for i, (seg, quote) in enumerate(zip(entry["segments"], raw.split(" […] "), strict=True), 1):
            if i != seg["position"] or quote != seg["quote"] or not quote:
                raise ValueError("Segmento EX1 inválido")
            count += 1
    if count != 32:
        raise ValueError("EX1 incompleto")
    return entries


@lru_cache(maxsize=1)
def _entries():
    # Em retomada a validação original já foi confirmada na aquisição.
    return {e["id"]: e for e in _curation()["entries"]}


def profiles(version=2):
    if version not in (2, 3):
        raise ValueError("Versão de perfil inválida")
    block = _scenarios()["demonstration"]
    if version == 3:
        old = "lê inglês B2 e declara não atingir C1."
        if not block["facts"]["T3"].endswith(old):
            raise ValueError("Delta sem base compatível")
        block["facts"]["T3"] = block["facts"]["T3"].removesuffix(old) + "lê inglês C1."
    return [dict(id=p, version=version if p == "T" else 2, origin="SYNTHETIC",
                 conditions=block["conditions"],
                 facts={k: v for k, v in block["facts"].items() if k.startswith(p)})
            for p in ("T", "F")]


def _claims(profile):
    claims = defaultdict(list)
    for key, text in sorted(profile["facts"].items()):
        ref = dict(id=key, profile_id=profile["id"], profile_version=profile["version"],
                   text=text, hash=_sha(text.encode()), origin="SYNTHETIC")
        for sentence in text.split("."):
            for predicate, value in CLAIMS.get(sentence.strip(), {}).items():
                claims[predicate].append((value, ref))
    return claims


def _ev(source, quote, position=1):
    return dict(source=source, position=position, quote=quote)


def _phrases(text, source):
    # As aspas tipográficas pertencem ao enunciado da suíte, não à regra.
    for i, match in enumerate(re.finditer(r"[^.]+(?:\.|$)", text), 1):
        quote = match[0].strip()
        phrase = quote.replace("“", "").replace("”", "").strip().rstrip(".")
        if phrase:
            yield phrase, _ev(source, quote, i)


def _segments(row):
    entry = _entries().get(row["id"])
    if (not entry or entry["link"] != row["url"]
            or entry["evidence_sha256"] != _sha(row["evidence"].encode())):
        raise ValueError("Evidência sem associação EX1 válida")
    return [(s["concept"], s["kind"], _ev("EX1", s["quote"], s["position"]))
            for s in entry["segments"]]


@lru_cache(maxsize=1)
def _supplement():
    return _curation()["supplement"]


def verify_evidence(row, ev, plan):
    """Reconstitui uma referência individual de C3 sem confiar no texto do relatório."""
    if not isinstance(ev, dict) or type(ev.get("position")) is not int:
        return False
    if plan["source"] == "SIM" and plan["X"] == "SIM1" and plan["U"] == "SEM":
        return any(ev == ref for _, ref in _phrases(row["evidence"], "SIM1"))
    if plan["source"] != "Jobicy" or plan["X"] != "EX1" or plan["U"] not in ("SEM", SUPPLEMENT):
        return False
    try:
        segments = _segments(row)
    except ValueError:
        return False
    if ev.get("source") == "jobGeo":
        return ev == _ev("jobGeo", ", ".join(row["jobGeo"] or []))
    if ev.get("source") == SUPPLEMENT:
        return (plan["U"] == SUPPLEMENT and _supplement()["id"] == row["id"]
                and ev == _ev(SUPPLEMENT, _canonical(_supplement())))
    return any(ev == ref for _, _, ref in segments)


def _or_state(states):
    if YES in states:
        return YES
    if CONFLICT in states:
        return CONFLICT
    if UNKNOWN in states or not states:
        return UNKNOWN
    return NO


def _atom(claims, key, test=bool):
    values = claims.get(key, [])
    outcomes = {test(value) for value, _ in values}
    if len(outcomes) > 1:
        return CONFLICT
    return (YES if True in outcomes else NO) if outcomes else UNKNOWN


def _decision(criteria):
    if any(c["kind"] == "obrigatorio" and c["state"] == NO for c in criteria):
        return "INCOMPATIVEL"
    if any(c["kind"] in {"obrigatorio", "material", "sinal"} and c["state"] != YES
           for c in criteria):
        return "REVISAR"
    return "PRIORIZAR"


class Assessment:
    def __init__(self, profile, plan):
        self.profile = profile
        self.plan = plan
        self.claims = _claims(profile)
        self.criteria = []

    def add(self, code, kind, state, evidence, reason, question=None, keys=(),
            operator="comprova", value=True, unit=None, scope=None):
        refs = {r["id"]: r for k in keys for _, r in self.claims.get(k, [])}
        if state in (CONFLICT, UNKNOWN) and not question:
            question = QUESTIONS.get(code, f"Que evidência confirma {code.replace('_', ' ')}?")
        self.criteria.append(dict(
            code=code, kind=kind, state=state, evidence=evidence, reason=reason,
            question=question, facts=[refs[k] for k in sorted(refs)], rule=self.plan["G"],
            version=self.plan["X"], operator=operator, value=value, unit=unit, scope=scope or code,
        ))

    def check(self, code, kind, evidence):
        """Compara predicados de prática sem elevar curso a experiência profissional."""
        keys, operator, value, unit = (code,), "comprova", True, None
        test = bool
        if code in MONTHS:
            key, value = MONTHS[code]
            keys, operator, unit = (key,), ">=", "meses"
            test = lambda months: months >= value
        elif code in TERRITORIES:
            keys, operator, value = ("residencia",), "pertence", list(TERRITORIES[code])
            test = lambda country: country in value
        elif code in ALTERNATIVES:
            keys = ALTERNATIVES[code]
            operator, value = "OU", list(keys)
        elif code == "janela_utc":
            value, operator, unit = 4, "sobreposicao >= 4 com [14,19] UTC", "horas"
            test = lambda window: max(0, min(19, window[1]) - max(14, window[0])) >= value
        elif code == "ingles":
            operator, value = ">=", "B2"
            test = lambda level: level >= 2
        elif code == "orquestracao_equivalente":
            # A negação da categoria inteira cobre todos os seus exemplos.
            keys = ("orquestracao_profissional", "airflow_profissional", "prefect_profissional")
            operator, value = "equivalente profissional", list(keys)

        states = [_atom(self.claims, k, test) for k in keys]
        state = _or_state(states)
        if code == "orquestracao_equivalente" and states[0] in (NO, CONFLICT):
            state = CONFLICT if YES in states else states[0]
        label = code.replace("_", " ")
        detail = {
            YES: "Há comprovação no escopo aceito",
            NO: "O fato declarado exclui o requisito",
            CONFLICT: "Há declarações incompatíveis",
            UNKNOWN: "Falta comprovação no escopo exigido",
        }[state]
        reason = f"{detail} para {label}."
        if code in MONTHS:
            months = [str(n) for n, _ in self.claims.get(keys[0], [])]
            reason += f" Mínimo de {value} meses."
            if months:
                reason += f" Duração declarada em meses — {', '.join(months)}."
        elif code in TERRITORIES and self.claims.get("residencia"):
            residence = self.claims["residencia"][0][0]
            reason += f" Residência declarada no {residence}."
        elif code == "janela_utc" and self.claims.get("janela_utc"):
            start, end = self.claims["janela_utc"][0][0]
            hours = max(0, min(19, end) - max(14, start))
            reason += f" Sobreposição de {hours} horas para um mínimo de quatro em UTC."
        elif code == "orquestracao_equivalente" and state == YES and states[2] == YES:
            reason += " Prefect remunerado satisfaz a equivalência profissional sem comprovar Airflow."
        elif code == "orquestracao_equivalente" and state == NO:
            reason += " O perfil declara zero ano profissional de orquestração."
        elif code in ALTERNATIVES and state == UNKNOWN:
            reason += " Basta comprovar uma das duas alternativas."
        if state == UNKNOWN and code == "agente_rest_python":
            # Referências de contexto, acrescentadas só depois da comparação relacional.
            keys = (*keys, "agente_ferramenta", "rest", "python")
            reason = ("Falta uma declaração de que o agente usou uma ferramenta REST em Python. "
                      "Competências separadas, mesmo no mesmo laboratório, não provam a integração.")
        if state == UNKNOWN and code in LIMITS:
            context, explanation = LIMITS[code]
            if self.claims.get(context):
                keys = (*keys, context)
                reason += " " + explanation
        question = None
        if state == UNKNOWN and code in MONTHS:
            question = f"Há pelo menos {value} meses de prática em {keys[0].replace('_', ' ')}?"
        if state == UNKNOWN and code == "janela_utc":
            question = "É possível trabalhar pelo menos quatro horas entre 14h e 19h UTC?"
        self.add(code, kind, state, evidence, reason, question, keys, operator, value, unit)

    def salary_gap(self, evidence):
        mandatory = self.plan["G"] == "G2" or _atom(self.claims, "exige_faixa") in (YES, CONFLICT)
        self.add("remuneracao", "material" if mandatory else "fato", UNKNOWN, evidence,
                 "Faixa ausente. " + ("É preciso confirmá-la antes de priorizar." if mandatory
                                      else "A política aceita a lacuna na triagem."),
                 "Qual a faixa, moeda e periodicidade?", ("exige_faixa",), "informada")

    def incomplete(self, evidence):
        self.add("escopo", "material", UNKNOWN, evidence, "Os requisitos estão incompletos.",
                 "Quais são os demais requisitos e restrições?", operator="exaustivo")

    def result(self):
        criteria = sorted(self.criteria, key=lambda c: c["code"])
        return dict(decision=_decision(criteria), criteria=criteria, profile_id=self.profile["id"],
                    profile_version=self.profile["version"],
                    fact_hash=_sha(_canonical(self.profile["facts"]).encode()),
                    versions={k: self.plan[k] for k in ("G", "E", "X", "U")})


def _territory_signal(a, refs):
    a.add("territorio_norte_america_nao_exclusivo", "sinal", CONFLICT, refs,
          "Anywhere é amplo e a descrição destaca a América do Norte sem exclusividade.",
          "É possível trabalhar a partir do Brasil?", ("residencia",), "confirmar cobertura")


def _historical(a, row):
    segments = _segments(row)
    quotes = {code: ref for code, _, ref in segments}
    geo = _ev("jobGeo", ", ".join(row["jobGeo"] or []))
    a.incomplete([])
    if "territorio_norte_america_nao_exclusivo" in quotes:
        _territory_signal(a, [geo, quotes["territorio_norte_america_nao_exclusivo"]])
    if "sem_presenca" in quotes and "encontros_presenciais" in quotes:
        a.add("modalidade", "sinal", CONFLICT,
              [quotes["sem_presenca"], quotes["encontros_presenciais"]],
              "A indicação de ausência de presença diverge das semanas presenciais.",
              "Os encontros presenciais são obrigatórios? Onde e com que frequência?",
              ("remoto",), "compatibilidade")
    else:
        a.add("modalidade", "material", UNKNOWN, [geo],
              "O território elegível não comprova modalidade nem autorização.",
              "A empresa aceita trabalho integralmente remoto a partir do Brasil?",
              ("remoto",), "compatibilidade")
    if "janela_pst" in quotes and "janela_ct" in quotes:
        a.add("jornada", "sinal", CONFLICT, [quotes["janela_pst"], quotes["janela_ct"]],
              "O mesmo horário foi expresso em dois fusos distintos.",
              "Qual fuso vale e qual é a sobreposição mínima?", operator="confirmar fuso")
    if "tarifa_usd_hora_5.20" not in quotes:
        a.salary_gap([])
    for code, kind, ref in segments:
        if code in {"territorio_norte_america_nao_exclusivo", "sem_presenca",
                    "encontros_presenciais", "janela_pst", "janela_ct"}:
            continue
        if kind in ("atividade", "contexto"):
            a.add(code, kind, YES, [ref], "Trecho catalogado sem inferir pré-requisito.",
                  operator="documenta", value=ref["quote"], scope="texto da fonte")
        elif code == "tarifa_usd_hora_5.20":
            if a.plan["U"] == SUPPLEMENT and _supplement()["id"] == row["id"]:
                a.add(code, kind, CONFLICT, [ref, _ev(SUPPLEMENT, _canonical(_supplement()))],
                      "O CSV registra USD 5,20/h e o suplemento de P2 registra USD 5,00/h.",
                      "Qual é a tarifa correta?", operator="comparar",
                      value=["5.20", "5.00"], unit="USD/h")
            else:
                a.add(code, kind, YES, [ref], "Tarifa histórica declarada sem comparação pessoal.",
                      operator="=", value="5.20", unit="USD/h")
        elif code == "horas_semanais_15_20":
            a.add(code, kind, YES, [ref], "Estimativa semanal, sem inferir disponibilidade.",
                  operator="intervalo", value=[15, 20], unit="horas/semana")
        else:
            a.check(code, kind, [ref])


def _scenario(a, text, default=None):
    source = a.plan["X"]
    found = defaultdict(list)
    for phrase, ref in _phrases(text, source):
        for concept in PHRASES.get(phrase, ("inedito",)):
            found[concept].append(ref)
    assumptions = [_ev(source, default)] if default else []
    if default and "incompleto" not in found:
        if "remoto" not in found:
            found["remoto"] = assumptions
        if not found.keys() & TERRITORIES.keys():
            found["residencia_brasil"] = assumptions
    elif not default and not {"remoto", "residencia_brasil"} <= found.keys():
        a.add("modalidade", "material", UNKNOWN, [], "Faltam condições explícitas da simulação.",
              "Há trabalho remoto a partir do Brasil?")
    if "incompleto" in found or not (found.keys() - ACCEPTANCE - OPTIONAL - {
            "remoto", "residencia_brasil", "sem_salario", "inedito"}):
        a.incomplete(found.get("incompleto", []))
    if source == "V1" and "sem_salario" not in found:
        a.add("remuneracao", "fato", YES, assumptions,
              "A suíte pressupõe remuneração suficiente.", operator="informada")
    else:
        a.salary_gap(found.get("sem_salario", []))
    practice = [ev for k in sorted(ACCEPTANCE) for ev in found.get(k, [])]
    for code, refs in found.items():
        if code in ACCEPTANCE or code in ("incompleto", "sem_salario"):
            continue
        if code == "territorio_norte_america_nao_exclusivo":
            _territory_signal(a, refs)
        elif code == "inedito":
            a.add(code, "material", UNKNOWN, refs, "Trecho fora do vocabulário da suíte.",
                  "Qual é o sentido e a obrigatoriedade desse trecho?", operator="revisar")
        else:
            kind = "desejavel" if code in OPTIONAL else "obrigatorio"
            context = [] if code == "remoto" or code in TERRITORIES else practice
            a.check(code, kind, refs + context)


def evaluate(row, profile, plan):
    if plan["G"] not in ("G1", "G2") or plan["E"] != "E1":
        raise ValueError("Especificação desconhecida")
    a = Assessment(profile, plan)
    if (plan["source"], plan["X"]) == ("Jobicy", "EX1") and plan["U"] in ("SEM", SUPPLEMENT):
        _historical(a, row)
    elif (plan["source"], plan["X"], plan["U"]) == ("SIM", "SIM1", "SEM"):
        _scenario(a, row["evidence"])
    else:
        raise ValueError("Origem, extrator ou suplemento incompatível")
    return a.result()


def regression():
    scenarios = _scenarios()
    people = {p["id"]: p for p in profiles()}
    for key in ("A", "B"):
        sentences = scenarios["historical"][key].split(". ")
        facts = {f"{key}{i}": s.removesuffix(".") + "." for i, s in enumerate(sentences, 1)}
        people[key] = dict(id=key, version=1, facts=facts, origin="SYNTHETIC")
    results = []
    for case in scenarios["cases"]:
        suite = case["id"][0]
        plan = dict(source=f"REG-{suite}", G="G1", E="E1", X=suite+"1", U="SEM")
        for key in case["profiles"]:
            a = Assessment(people[key], plan)
            _scenario(a, case["text"], scenarios["defaults"][suite])
            results.append(dict(id=case["id"], text=case["text"], suite=plan["source"], **a.result()))
    return results
