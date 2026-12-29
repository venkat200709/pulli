import json
import sys
from pathlib import Path

from pulli.api.app import create_app

if __name__ == "__main__":
    schema = json.dumps(create_app().openapi(), indent=2, ensure_ascii=False) + "\n"
    Path(sys.argv[1]).write_text(schema)
