import re
from collections import defaultdict


def resources(module):
    yield from module.get("resources", [])
    for child in module.get("child_modules", []):
        yield from resources(child)


def without_index(address):
    return re.sub(r"\[[^\]]*\]", "", address)


def links(plan, kind, attribute):
    planned = list(resources(plan["planned_values"]["root_module"]))
    written = {item["address"]: item for item in plan["configuration"]["root_module"].get("resources", [])}
    names = {item["values"].get("bucket"): item["address"] for item in planned if item["type"] == "aws_s3_bucket"}
    found = defaultdict(list)
    for item in planned:
        if item["type"] != kind:
            continue
        expression = written.get(without_index(item["address"]), {}).get("expressions", {}).get(attribute, {})
        parents = set(expression.get("references", []))
        literal = names.get(item["values"].get(attribute))
        if literal:
            parents.add(literal)
        for parent in parents:
            found[parent].append(item["address"])
    return found


def evidence_for(check, address, plan, findings):
    targets = [address]
    if "through" in check:
        targets = links(plan, check["resource"], check["through"])[address]
    return [
        item for item in findings
        if item["tool"] == check["tool"] and item["check"] == check["id"] and item["resource"] in targets
    ]


def evaluate(controls, plan, findings):
    dots = []
    for item in resources(plan["planned_values"]["root_module"]):
        if item["mode"] != "managed":
            continue
        for control in controls:
            if control["applies_to"] != item["type"]:
                continue
            evidence = [evidence_for(check, item["address"], plan, findings) for check in control["checks"]]
            failed = [
                check["id"] for check, found in zip(control["checks"], evidence, strict=True)
                if not found or any(result["result"] != "pass" for result in found)
            ]
            dots.append({
                "control": control["slug"], "numbers": control["numbers"], "resource": item["address"],
                "state": "open" if failed else "holds", "failed": failed,
            })
    return dots
