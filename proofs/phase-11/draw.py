import csv
import random
import sys
from pathlib import Path

import yaml

HOME = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HOME / "proofs/phase-9"))
from draw import SOURCE, written  # noqa: E402

SEED, HOW_MANY = 2029, 50


def main() -> None:
    rows = list(csv.DictReader(Path(sys.argv[1]).open()))
    unread = yaml.safe_load((HOME / "benchmark/iac-eval-3.yaml").read_text())["left_for_later"]
    drawn = random.Random(SEED).sample(unread, HOW_MANY)
    out = {
        "source": SOURCE,
        "seed": SEED,
        "left_for_later": [number for number in unread if number not in drawn],
        "held_out": [f"iac-{number:03d}" for number in sorted(drawn)],
        "prompts": written(rows, drawn),
    }
    place = HOME / "benchmark/iac-eval-4.yaml"
    place.write_text(yaml.safe_dump(out, sort_keys=False, width=110, allow_unicode=True))
    print(len(drawn), "drawn,", len(out["left_for_later"]), "left")


if __name__ == "__main__":
    main()
