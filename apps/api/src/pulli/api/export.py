import json
import sys
from pathlib import Path

from pulli.api.app import create_app
from pulli.api.pages import pages

if __name__ == "__main__":
    app = create_app()
    Path(sys.argv[1]).write_text(json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n")
    Path(sys.argv[2]).write_text(pages(app))
