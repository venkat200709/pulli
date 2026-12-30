import sys
from pathlib import Path

from fontTools.merge import Merger
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

FONTS = Path(__file__).parents[1] / "apps/web/node_modules/@fontsource-variable"
CUTS = {
    "PulliText-Regular": ("anek-latin", ("latin", "latin-ext"), {"wght": 400, "wdth": 100}),
    "PulliText-Bold": ("anek-latin", ("latin", "latin-ext"), {"wght": 600, "wdth": 104}),
    "PulliTamil-Regular": ("anek-tamil", ("tamil",), {"wght": 400, "wdth": 100}),
    "PulliCode-Regular": ("martian-mono", ("latin", "latin-ext"), {"wght": 400, "wdth": 87}),
}


def cut(family: str, scripts: tuple[str, ...], axes: dict[str, float], name: str, work: Path) -> TTFont:
    parts: list[str] = []
    for script in scripts:
        font = TTFont(FONTS / family / "files" / f"{family}-{script}-standard-normal.woff2")
        fixed = instantiateVariableFont(font, axes)
        fixed.flavor = None
        parts.append(str(work / f"{name}-{script}.ttf"))
        fixed.save(parts[-1])
    font = Merger().merge(parts) if len(parts) > 1 else TTFont(parts[0])
    title, style = name.split("-")
    names = font["name"]
    for number, text in ((1, title), (2, style), (4, f"{title} {style}"), (6, name), (16, title), (17, style)):
        names.setName(text, number, 3, 1, 0x409)
    font["OS/2"].usWeightClass = int(axes["wght"])
    return font


def main(home: Path, work: Path) -> None:
    for name, (family, scripts, axes) in CUTS.items():
        cut(family, scripts, axes, name, work).save(home / f"{name}.ttf")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
