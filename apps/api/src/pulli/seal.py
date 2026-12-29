import json
import weakref
from functools import lru_cache
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from py_mini_racer import MiniRacer

Point = tuple[float, float]


class Kolam:
    def __init__(self, home: Path) -> None:
        source = "\n".join(
            (home / name).read_text().replace("export function", "function") for name in ("kolam.js", "seed.js")
        )
        self._engine = MiniRacer()
        weakref.finalize(self, self._engine.close)
        self._engine.eval(source)
        self.draw = lru_cache(256)(self._draw)

    def _draw(self, run: str, count: int) -> dict[str, Any]:
        return json.loads(str(self._engine.eval(f"JSON.stringify(kolam({int(count)}, seedOf({json.dumps(run)})))")))


def _number(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".") or "0"


def _point(point: Point) -> str:
    return ",".join(_number(value) for value in point)


def seal(kolam: Kolam, run: str, open_dots: list[bool], title: str) -> str:
    drawn = kolam.draw(run, len(open_dots))
    xs, ys = [x for x, _ in drawn["dots"]], [y for _, y in drawn["dots"]]
    left, top = min(xs) - 1, min(ys) - 1
    width, height = max(max(xs) + 1 - left, 5), max(ys) + 1 - top
    left -= (width - (max(xs) + 1 - left)) / 2
    lines = "".join(
        f'<path d="M{_point(p)}C{_point(a)} {_point(b)} {_point(q)}"/>'
        for p, a, b, q in (arc["pts"] for arc in drawn["arcs"] if not open_dots[arc["dot"]])
    )
    marks = "".join(
        f'<circle cx="{x}" cy="{y}" r=".18" fill="none" stroke="#FFB52E" stroke-width=".04"/>'
        f'<circle cx="{x}" cy="{y}" r=".07" fill="#FFB52E"/>'
        if is_open
        else f'<circle cx="{x}" cy="{y}" r=".07" fill="#3FD6CB"/>'
        for (x, y), is_open in zip(drawn["dots"], open_dots, strict=True)
    )
    x, y, w, h = (_number(value) for value in (left, top, width, height + 0.7))
    frame = f"{x} {y} {w} {h}"
    ground = f'<rect x="{x}" y="{y}" width="{w}" height="{h}"'
    text = f'<text x="{_number(left + width / 2)}" y="{_number(top + height + 0.25)}" text-anchor="middle"'
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{frame}" width="480" role="img">'
        f"<title>{escape(title)}</title>"
        f'{ground} fill="#00343A"/>'
        f'<g fill="none" stroke="#F8EEF1" stroke-width=".085" stroke-linecap="round">{lines}</g>{marks}'
        f'{text} fill="#A9CFD1" font-family="monospace" font-size=".2">{escape(run)}</text></svg>\n'
    )
