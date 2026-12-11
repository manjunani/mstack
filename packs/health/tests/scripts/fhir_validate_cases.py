#!/usr/bin/env python3
"""Run fhir-validate's script on small made-up FHIR R4 JSON files and compare each exit code with the expected one.

  fhir_validate_cases.py <path to packs/health> <parent folder>

A NEW folder <parent>/health-fhir-validate/ is made (the run refuses if it exists) and filled with resources,
bundles and NDJSON files built here. Each case prints one line: ok or BAD, the label and the exit code. A case
can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits
the exit code. The last line is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong.
All people, ids and values are made up. No network.
"""
import argparse
import copy
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}

PATIENT = {"resourceType": "Patient", "id": "pat-1", "name": [{"family": "Testperson", "given": ["Sample"]}],
           "gender": "female", "birthDate": "1980-01-01"}
OBS = {"resourceType": "Observation", "id": "obs-1", "status": "final",
       "code": {"coding": [{"system": "http://loinc.org", "code": "8867-4", "display": "Heart rate"}]},
       "subject": {"reference": "Patient/pat-1"}, "effectiveDateTime": "2026-11-02T09:30:00Z",
       "valueQuantity": {"value": 72, "unit": "beats/minute", "system": "http://unitsofmeasure.org", "code": "/min"}}
COND = {"resourceType": "Condition", "id": "cond-1",
        "code": {"coding": [{"system": "http://hl7.org/fhir/sid/icd-10-cm", "code": "E11.9"}]},
        "subject": {"reference": "Patient/pat-1"}, "recordedDate": "2026-11-02"}
UUID_P = "urn:uuid:0b6f1a52-6d1e-4c2a-9a0e-3f5b2c1d4e01"


def obs(**over):
    o = copy.deepcopy(OBS)
    for k, v in over.items():
        if v is None:
            o.pop(k, None)
        else:
            o[k] = v
    return o


def bundle(btype, *resources, full=None):
    entries = []
    for i, r in enumerate(resources):
        fu = (full[i] if full else f"http://example.org/fhir/{r['resourceType']}/{r.get('id', i)}")
        entries.append({"fullUrl": fu, "resource": r})
    return {"resourceType": "Bundle", "id": "b-1", "type": btype, "entry": entries}


def put(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2) if not isinstance(doc, str) else doc, encoding="utf-8")
    return path


def case(label, script, argv, want, has=(), lacks=()):
    out = subprocess.run([sys.executable, str(script)] + [str(a) for a in argv], capture_output=True, text=True)
    text = out.stdout + out.stderr
    lines = [ln for ln in out.stdout.strip().splitlines() if ln.strip()]
    last = lines[-1] if lines else ""
    problems = []
    if out.returncode != want:
        problems.append(f"exit {out.returncode}, expected {want}")
    if argv and argv[0] != "--help":
        fits = {0: last.startswith("RESULT pass"), 1: last.startswith("RESULT fail"),
                2: last.startswith("RESULT not verified") or last.startswith("blocked:")}
        if not fits.get(out.returncode, False):
            problems.append(f"last line does not fit exit {out.returncode}: {last!r}")
    for h in has:
        if h not in text:
            problems.append(f"missing text {h!r}")
    for h in lacks:
        if h in text:
            problems.append(f"unexpected text {h!r}")
    RESULTS["run"] += 1
    if problems:
        RESULTS["wrong"] += 1
        print(f"BAD {label}: {'; '.join(problems)}")
        print("    " + "\n    ".join(text.strip().splitlines()[-12:]))
    else:
        print(f"ok  {label} (exit {out.returncode})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "fhir-validate" / "scripts" / "fhir_validate.py").resolve()
    work = args.parent / "health-fhir-validate"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "references"])

    f = put(work / "good-bundle.json", bundle("collection", PATIENT, OBS, COND))
    case("good collection bundle passes", script, [f], 0, has=["RESULT pass", "Resources checked: 4"],
         lacks=["FAIL", "1980-01-01", "Testperson"])

    f = put(work / "single.json", PATIENT)
    case("single patient passes", script, [f], 0, has=["RESULT pass: 1 resource"])

    f = put(work / "no-type.json", {"id": "x-1", "status": "final"})
    case("missing resourceType fails", script, [f], 1, has=["no resourceType"])

    f = put(work / "bad-json.json", "{\"resourceType\": \"Patient\", ")
    case("invalid JSON fails", script, [f], 1, has=["not valid JSON"])

    f = put(work / "no-status.json", obs(status=None))
    case("missing required status fails", script, [f], 1, has=["Observation.status is missing"])

    mr = {"resourceType": "MedicationRequest", "id": "mr-1", "status": "active", "intent": "order",
          "subject": {"reference": "Patient/pat-1"}}
    f = put(work / "mr-no-med.json", mr)
    case("missing choice element fails", script, [f], 1, has=["MedicationRequest.medication[x] is missing"])
    mr2 = dict(mr, medicationCodeableConcept={"coding": [{"system": "http://www.nlm.nih.gov/research/umls/rxnorm",
                                                          "code": "197361"}]})
    f = put(work / "mr-ok.json", mr2)
    case("choice element met by medicationCodeableConcept", script, [f], 0)

    f = put(work / "bad-status.json", obs(status="done"))
    case("status outside the required value set fails", script, [f], 1, has=["Observation.status is 'done'"])

    f = put(work / "bad-gender.json", dict(PATIENT, gender="F"))
    case("gender outside the value set fails", script, [f], 1, has=["Patient.gender is 'F'"])

    f = put(work / "www-loinc.json", obs(code={"coding": [{"system": "http://www.loinc.org", "code": "8867-4"}]}))
    case("wrong LOINC URL fails with the right one", script, [f], 1, has=["use 'http://loinc.org'"])

    f = put(work / "oid-snomed.json", obs(code={"coding": [{"system": "urn:oid:2.16.840.1.113883.6.96",
                                                             "code": "364075005"}]}))
    case("SNOMED OID fails with the URL", script, [f], 1, has=["use 'http://snomed.info/sct'"])

    f = put(work / "not-uri.json", obs(code={"coding": [{"system": "local-codes", "code": "HR"}]}))
    case("non-URI system fails", script, [f], 1, has=["is not an absolute URI"])

    f = put(work / "bad-loinc.json", obs(code={"coding": [{"system": "http://loinc.org", "code": "88674"}]}))
    case("malformed LOINC code fails", script, [f], 1, has=["'88674' is not a well-formed LOINC code"])

    f = put(work / "icd9.json", dict(COND, code={"coding": [{"system": "http://hl7.org/fhir/sid/icd-10-cm",
                                                             "code": "250.00"}]}))
    case("ICD-9 style code under ICD-10-CM fails", script, [f], 1, has=["not a well-formed ICD-10-CM code"])

    f = put(work / "space-code.json", obs(code={"coding": [{"system": "http://loinc.org", "code": "8867-4 "}]}))
    case("code with trailing space fails", script, [f], 1, has=["not a valid FHIR code"])

    f = put(work / "unknown-system.json", obs(code={"coding": [{"system": "http://example.org/codes", "code": "HR"}]}))
    case("unknown system is a warning, still passes", script, [f], 0,
         has=["WARN code system http://example.org/codes is not in the rules file"])

    f = put(work / "bad-birthdate.json", dict(PATIENT, birthDate="01/02/1980"))
    case("bad birthDate fails without printing it", script, [f], 1, has=["not a FHIR date", "value not shown"],
         lacks=["01/02/1980"])

    f = put(work / "bad-datetime.json", obs(effectiveDateTime="2026-11-02T09:30"))
    case("dateTime without seconds and zone fails", script, [f], 1, has=["not a FHIR dateTime"])

    f = put(work / "bad-id.json", dict(PATIENT, id="pat_1"))
    case("id with underscore fails", script, [f], 1, has=["id is not a FHIR id"])

    f = put(work / "unresolved.json", bundle("collection", PATIENT, obs(subject={"reference": "Patient/pat-9"})))
    case("unresolved reference in a collection fails", script, [f], 1,
         has=["Patient/pat-9 does not resolve to any entry"])

    f = put(work / "uuid-ok.json", bundle("transaction", {k: v for k, v in PATIENT.items() if k != "id"},
                                          obs(subject={"reference": UUID_P}),
                                          full=[UUID_P, "urn:uuid:0b6f1a52-6d1e-4c2a-9a0e-3f5b2c1d4e02"]))
    case("urn:uuid reference resolves by fullUrl", script, [f], 0)

    f = put(work / "uuid-missing.json", bundle("transaction", PATIENT,
                                               obs(subject={"reference": "urn:uuid:0b6f1a52-6d1e-4c2a-9a0e-3f5b2c1d4e99"})))
    case("unresolved urn:uuid fails even in a transaction", script, [f], 1, has=["does not resolve to any entry"])

    f = put(work / "txn-relative.json", bundle("transaction", obs(subject={"reference": "Patient/pat-7"})))
    case("unresolved relative ref in a transaction is not verified", script, [f], 2,
         has=["NOT VERIFIED", "server may hold it"])
    case("--strict-refs makes it fail", script, [f, "--strict-refs"], 1, has=["Patient/pat-7 does not resolve"])

    f = put(work / "external.json", bundle("collection", obs(subject={"reference": "https://fhir.example.org/Patient/p1"})))
    case("absolute reference outside the bundle is not verified", script, [f], 2, has=["not fetched"])

    cref = {"reference": "Patient?identifier=http://example.org/mrn|TEST-0042"}
    f = put(work / "txn-conditional.json", bundle("transaction", obs(subject=cref)))
    case("conditional reference in a transaction is not verified, query hidden", script, [f], 2,
         has=["conditional reference Patient?..."], lacks=["TEST-0042", "FAIL"])
    f = put(work / "coll-conditional.json", bundle("collection", obs(subject=cref)))
    case("conditional reference in a collection fails, query hidden", script, [f], 1,
         has=["is not a valid reference"], lacks=["TEST-0042"])

    f = put(work / "malformed-ref.json", bundle("collection", PATIENT, obs(subject={"reference": "pat-1"})))
    case("malformed reference fails", script, [f], 1, has=["'pat-1' is not a valid reference"])

    dup = bundle("collection", PATIENT, OBS, full=["http://example.org/fhir/Patient/pat-1",
                                                    "http://example.org/fhir/Patient/pat-1"])
    f = put(work / "dup-fullurl.json", dup)
    case("repeated fullUrl fails", script, [f], 1, has=["repeats entry[0]"])

    contained = obs(subject={"reference": "#p1"},
                    contained=[{"resourceType": "Patient", "id": "p1", "gender": "male"}])
    f = put(work / "contained-ok.json", contained)
    case("#id resolves to contained", script, [f], 0)
    f = put(work / "contained-bad.json", obs(subject={"reference": "#p2"},
                                             contained=[{"resourceType": "Patient", "id": "p1"}]))
    case("#id with no contained match fails", script, [f], 1, has=["does not match a contained resource"])

    f = put(work / "bad-bundle-type.json", dict(bundle("collection", PATIENT), type="list"))
    case("Bundle.type outside the value set fails", script, [f], 1, has=["Bundle.type is 'list'"])

    claim = {"resourceType": "Claim", "id": "c-1", "status": "active"}
    f = put(work / "claim.json", claim)
    case("resource type with no rules is not verified", script, [f], 2, has=["no rules for Claim"])

    nd = work / "bulk.ndjson"
    nd.write_text(json.dumps(PATIENT) + "\n" + json.dumps(obs(status=None)) + "\n", encoding="utf-8")
    case("ndjson lines are checked", script, [nd], 1, has=["bulk.ndjson line 2", "Observation.status is missing"])

    folder = work / "folder"
    put(folder / "a.json", PATIENT)
    put(folder / "b.json", OBS)
    put(folder / "notes.txt", "not fhir")
    case("folder of good files passes", script, [folder], 0, has=["Checking 2 file(s)"])

    empty = work / "empty"
    empty.mkdir()
    case("empty folder is blocked", script, [empty], 2, has=["blocked: no FHIR JSON files"])
    case("missing path is blocked", script, [work / "nope.json"], 2, has=["does not exist"])

    xml = work / "xmlonly"
    put(xml / "patient.xml", "<Patient xmlns=\"http://hl7.org/fhir\"/>")
    case("XML is blocked", script, [xml], 2, has=["blocked: FHIR XML is not read"])

    mixed = work / "mixed"
    put(mixed / "a.json", PATIENT)
    put(mixed / "b.xml", "<Patient xmlns=\"http://hl7.org/fhir\"/>")
    case("XML beside JSON is not verified, not skipped", script, [mixed], 2, has=["b.xml: FHIR XML is not read"])

    badrules = put(work / "rules-bad.json", "{ nope")
    case("unreadable rules file is blocked", script, [work / "single.json", "--rules", badrules], 2,
         has=["blocked: rules file unreadable"])

    before = (work / "unresolved.json").read_text()
    case("input is not changed", script, [work / "unresolved.json"], 1)
    if (work / "unresolved.json").read_text() != before:
        RESULTS["run"] += 1
        RESULTS["wrong"] += 1
        print("BAD input file changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
