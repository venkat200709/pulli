import csv
import random
import sys
from pathlib import Path

import yaml

HOME = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HOME / "proofs/phase-9"))
from draw import SOURCE, written  # noqa: E402

SEED, HOW_MANY = 2028, 50


def main() -> None:
    rows = list(csv.DictReader(Path(sys.argv[1]).open()))
    second = yaml.safe_load((HOME / "benchmark/iac-eval-2.yaml").read_text())
    used = {int(item["id"].rsplit("-", 1)[1]) for item in second["prompts"]}
    ours = [number for number in second["never_read_before"] if number not in used]
    others = [number for number in second["eligible_for_other_services"] if number not in used]
    drawn = [*ours, *random.Random(SEED).sample(others, HOW_MANY - len(ours))]
    out = {
        "source": SOURCE,
        "seed": SEED,
        "left_for_later": [number for number in others if number not in drawn],
        "held_out": [f"iac-{number:03d}" for number in sorted(drawn)],
        "prompts": written(rows, drawn),
    }
    place = HOME / "benchmark/iac-eval-3.yaml"
    place.write_text(yaml.safe_dump(out, sort_keys=False, width=110, allow_unicode=True))
    print(len(ours), "for our services,", len(drawn) - len(ours), "for others,", len(out["left_for_later"]), "left")


if __name__ == "__main__":
    main()
