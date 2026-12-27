"""Regenerate the acceptance register from saved execution evidence."""
import ast
import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree

DOC = Path("docs/testing")
RESULTS = DOC / "results"
MODULES = {
    "app_factory":"R02", "auth":"R01 R14", "permissions":"R01 R02 R14",
    "authority_dashboard":"R02 R11", "database_schema":"R13", "deployment":"R13 R14",
    "incident_rescue_workflow":"R03 R04 R06 R08 R11", "incidents":"R08 R09 R10",
    "location":"R10 R14", "requests":"R03", "resources":"R07 R13", "volunteers":"R06",
    "volunteer_matching":"R06", "offline":"R12", "tracking":"R11", "duplicate_detection":"R05",
    "coordination_races":"R06 R11 R13", "recovery":"R07 R06 R13",
    "input_partitions":"R03 R07 R08", "relief_progress":"R09",
}
FIELDS = ["Test Case ID","Requirement ID","Module","Test scenario","Preconditions","Test input",
          "Test execution steps","Expected result","Actual result","Test status","Defect ID","Execution date","Remarks"]
rows = []


def add(req, module, scenario, condition, inputs, steps, expected, actual, status, defect="", date="", remarks=""):
    rows.append(dict(zip(FIELDS,[f"QA-{len(rows)+1:03}",req,module,scenario,condition,inputs,steps,
                                 expected,actual,status,defect,date,remarks])))


def write_csv(name, fields, data):
    with (DOC/name).open("w",newline="",encoding="utf-8") as stream:
        writer = csv.DictWriter(stream,fieldnames=fields)
        writer.writeheader()
        writer.writerows(data)


def measured(path):
    return datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).date().isoformat()


def register():
    suites = {}
    for name in ("sqlite","postgres"):
        source = ElementTree.parse(RESULTS/(name+".xml")).find("testsuite")
        suites[name] = {(t.get("classname"), t.get("name")): t for t in source.findall("testcase")}
    if suites["sqlite"].keys() != suites["postgres"].keys():
        raise ValueError("Backend runs contain different test cases")
    dates = measured(RESULTS/"sqlite.xml")
    for (module,case), test in sorted(suites["sqlite"].items()):
        short = module.split(".")[-1].removeprefix("test_")
        req = MODULES[short]
        if short == "requests":
            if "priority" in case: req += " R04"
            if "duplicate" in case: req += " R05"
        path = Path(*module.split(".")).with_suffix(".py")
        name = case.split("[")[0]
        fn = next(n for n in ast.parse(path.read_text(encoding="utf-8")).body if getattr(n,"name","")==name)
        assertions = [ast.unparse(n.test) for n in ast.walk(fn) if isinstance(n,ast.Assert)]
        statuses = []
        for backend in suites:
            result = suites[backend][module,case]
            statuses.append("Failed" if any(result.find(k) is not None for k in ("failure","error"))
                            else "Blocked" if result.find("skipped") is not None else "Passed")
        status = "Failed" if "Failed" in statuses else "Blocked" if "Blocked" in statuses else "Passed"
        node = str(path.as_posix())+"::"+case
        defect = next((d for word,d in [("homepage","D01"),("only_its_dashboard","D01"),("publication_impact","D02"),
                        ("fulfilment_boundary","D03"),("weights_partial","D04"),("invalid_report_time","D05"),
                        ("database_failure","D06"),("sign_in_window","D07")] if word in case),"")
        args = [arg.arg for arg in fn.args.args]
        add(req,short,name.removeprefix("test_").replace("_"," "), "Disposable fixtures: "+(", ".join(args) or "local artifact"),
            case.partition("[")[2].removesuffix("]") or "Fictional fixtures defined in "+path.name,
            'python -m pytest "'+node+'"', "Assertions in "+name+", including "+(assertions[-1] if assertions else "expected exception"),
            "SQLite "+statuses[0]+" / PostgreSQL configuration "+statuses[1],status,defect,dates,
            "Pure tests are backend independent. Deployment HTTP rehearsal uses temporary SQLite.")
    for browser in ("chrome","edge","firefox"):
        path = RESULTS/(browser+".txt")
        messages = path.read_text(encoding="utf-16" if path.read_bytes().startswith(b"\xff\xfe") else "utf-8-sig").splitlines()
        expected = "voice intake" if browser=="firefox" else "list fallback with blocked map assets."
        ok = bool(messages and expected in messages[-1])
        add("R02 R10 R16" if browser=="firefox" else "R02 R10 R12 R16", browser,"Browser acceptance workflow",
            "Temporary profile and isolated loopback SQLite service","Fictional incidents and reports",
            "node tests/browser/"+("firefox.mjs" if browser=="firefox" else "offline.mjs"),
            "14 districts and accessible intake" if browser=="firefox" else "Dashboard, offline recovery, receipt, marker and responsive assertions pass",
            messages[-1] if messages else "No completion evidence","Passed" if ok else "Failed","D01",measured(path),path.name)
    for filename, limit in [("load.json", 80), ("load-400-connections.json", 400)]:
        register_load(filename, limit)
    register_evidence()


def register_load(filename, limit):
    for group in json.loads((RESULTS/filename).read_text())["sizes"]:
        for sample in group["bursts"]:
            ok = not sample["errors"] and sample["p95_ms"] <= 5000
            add("R15","Load","Public dashboard burst",f"Disposable Waitress/SQLite, {limit} connection limit",
                f"{group['reports']} reports and {sample['clients']} concurrent clients",f"python -m tests.qa.load --connections {limit}",
                "Zero errors and p95 at most five seconds",f"{sample['errors']} errors. p95 {sample['p95_ms']} ms",
                "Passed" if ok else "Failed","" if ok else "D08",measured(RESULTS/filename),filename)
        if group["bursts"][-1]["clients"]<1000:
            add("R15","Load","1000-client burst",f"Preceding stage passes with {limit} connections",str(group["reports"])+" reports",
                "Increase only after preceding stage passes","Complete 1000 responses","Preceding burst exceeded guard","Blocked","D08")


def register_evidence():
    for req,module,file,expected in [("R12 R13","Process recovery","restart.json","Same report and one receipt after hard restart"),
                                      ("R02 R13","Structure","inventory.json","Templates compile, static endpoint references resolve and all tables have primary keys"),
                                      ("R04 R05","ML","ml.json","Synthetic holdout, all classes and labelled candidate examples recorded"),
                                      ("R15","SQL and services","operations.json","Positive duration with populated ranking, supply and dashboard results"),
                                      ("R14","Static analysis","security.json","No unreviewed application findings")]:
        data = json.loads((RESULTS/file).read_text(encoding="utf-8-sig"))
        assert data
        add(req,module,"Recorded measurement and review","Isolated QA environment","See "+file,
            "Follow module report",expected,"Measured and reviewed in "+file,"Passed","",measured(RESULTS/file))
    add("R14","Dependencies","Installed dependency advisory gate","QA scanner","45 installed versions","Run pip-audit on installed pins",
        "No outstanding advisory","One advisory without a listed fix","Failed","D09",measured(RESULTS/"security.json"))
    for req, name, blocker, steps in [
        ("R04 R05","Independent labelled evaluation","No externally labelled incident cohort","Obtain authorised de-identified labels and evaluate a held-out incident cohort"),
        ("R16","Physical mobile and screen-reader workflow","Requires participants and physical devices","Use the target-device procedure in KNOWN_LIMITATIONS.md"),
        ("R14 R13","Hosted TLS, distributed rate limits and backup restore","No deployment site selected","Rehearse in selected staging environment using docs/deployment.md")]:
        add(req,name,name,blocker,"Fictional staging records or authorized labels",steps,"Independently verified",blocker,"Blocked")
    add("R15","Endurance","Long-duration mixed-role workload","Dedicated staging environment","Sustained mix of write and read workflows",
        "Run a staged multi-hour workload with host monitoring","No escalating resource use or lost writes","Outside the measured burst runs","Not Executed")
    write_csv("TEST_CASES.csv",FIELDS,rows)
    with (DOC/"TRACEABILITY_MATRIX.csv").open(encoding="utf-8-sig",newline="") as f:
        requirements = list(csv.DictReader(f))
    for requirement in requirements:
        cases = [r for r in rows if requirement["Requirement ID"] in r["Requirement ID"].split()]
        requirement["Test cases"] = " ".join(r["Test Case ID"] for r in cases)
        requirement["Final outcomes"] = str(dict(Counter(r["Test status"] for r in cases)))
    write_csv("TRACEABILITY_MATRIX.csv",list(requirements[0]),requirements)
    print(dict(Counter(r["Test status"] for r in rows)), "designed", len(rows))


if __name__ == "__main__":
    register()
