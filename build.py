#!/usr/bin/env python3
"""Lint the hand-authored template parts and package them into a .dotx.

Uses only the Python standard library. The XML under template/ is the
source of truth; this script only verifies invariants that plain schema
validation cannot express (self-containedness, referential integrity)
and zips the tree with the packaging details OOXML consumers expect.

Usage:  python3 build.py [output.dotx]
"""

import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

TEMPLATE_DIR = Path(__file__).parent / "template"
DEFAULT_OUTPUT = Path(__file__).parent / "dist" / "Blank.dotx"

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"

REQUIRED_PARTS = [
    "[Content_Types].xml",
    "_rels/.rels",
    "word/document.xml",
    "word/_rels/document.xml.rels",
    "word/styles.xml",
    "word/settings.xml",
    "word/fontTable.xml",
    "word/numbering.xml",
    "word/footnotes.xml",
    "word/endnotes.xml",
]

# Any of these attributes would make formatting resolve through a theme
# part (and, for East Asian fonts, through the locale) instead of the
# literal values pinned in styles.xml.
THEME_ATTRS = (
    "asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme",
    "themeColor", "themeFill", "themeShade", "themeTint",
)

# Elements that reintroduce an external-template dependency.
FORBIDDEN_ELEMENTS = ("attachedTemplate", "linkStyles")

# Settings whose absence would fall back to application/locale defaults.
REQUIRED_SETTINGS = ("defaultTabStop", "decimalSymbol", "listSeparator")

# The four style ids every WordprocessingML consumer treats as the roots
# of the paragraph/character/table/numbering formatting hierarchies.
FUNDAMENTAL_STYLES = ("Normal", "DefaultParagraphFont", "TableNormal", "NoList")


def w(tag: str) -> str:
    return f"{{{W_NS}}}{tag}"


class Linter:
    def __init__(self) -> None:
        self.errors: list[str] = []

    def error(self, message: str) -> None:
        self.errors.append(message)

    def check(self, condition: bool, message: str) -> None:
        if not condition:
            self.error(message)


def collect_parts() -> dict[str, Path]:
    parts = {}
    for path in sorted(TEMPLATE_DIR.rglob("*")):
        if path.is_file():
            parts[path.relative_to(TEMPLATE_DIR).as_posix()] = path
    return parts


def parse_parts(parts: dict[str, Path], lint: Linter) -> dict[str, ET.Element]:
    trees = {}
    for name, path in parts.items():
        try:
            trees[name] = ET.parse(path).getroot()
        except ET.ParseError as exc:
            lint.error(f"{name}: not well-formed XML: {exc}")
    return trees


def check_content_types(parts, trees, lint: Linter) -> None:
    root = trees.get("[Content_Types].xml")
    if root is None:
        return
    defaults = {
        el.get("Extension").lower()
        for el in root.findall(f"{{{CT_NS}}}Default")
    }
    overrides = {
        el.get("PartName"): el.get("ContentType")
        for el in root.findall(f"{{{CT_NS}}}Override")
    }
    lint.check(
        overrides.get("/word/document.xml", "").endswith("template.main+xml"),
        "[Content_Types].xml: /word/document.xml must use the *template* "
        "content type for a .dotx",
    )
    for part_name in overrides:
        lint.check(part_name.lstrip("/") in parts,
                   f"[Content_Types].xml: override for missing part {part_name}")
    for name in parts:
        if name == "[Content_Types].xml":
            continue
        ext = name.rsplit(".", 1)[-1].lower()
        lint.check(ext in defaults or f"/{name}" in overrides,
                   f"{name}: no content type declared")


def check_relationships(parts, trees, lint: Linter) -> None:
    for name, root in trees.items():
        if not name.endswith(".rels"):
            continue
        base = Path(name).parent.parent  # _rels folder sits inside the source part's folder
        for rel in root.findall(f"{{{REL_NS}}}Relationship"):
            if rel.get("TargetMode") == "External":
                continue
            target = (base / rel.get("Target")).as_posix().lstrip("./")
            lint.check(target in parts,
                       f"{name}: relationship {rel.get('Id')} targets missing part {target}")


def check_self_contained(trees, lint: Linter) -> None:
    for name, root in trees.items():
        for el in root.iter():
            tag = el.tag.rsplit("}", 1)[-1]
            if tag in FORBIDDEN_ELEMENTS:
                lint.error(f"{name}: forbidden element w:{tag} "
                           "(external template dependency)")
            for attr in el.attrib:
                if attr.rsplit("}", 1)[-1] in THEME_ATTRS:
                    lint.error(f"{name}: theme reference {attr.rsplit('}', 1)[-1]} "
                               f"on w:{tag} (use literal fonts/colors)")


def check_styles(trees, lint: Linter) -> set[str]:
    root = trees.get("word/styles.xml")
    if root is None:
        return set()

    defaults = root.find(w("docDefaults"))
    lint.check(defaults is not None, "styles.xml: missing w:docDefaults")
    if defaults is not None:
        rfonts = defaults.find(f"{w('rPrDefault')}/{w('rPr')}/{w('rFonts')}")
        lint.check(rfonts is not None,
                   "styles.xml: docDefaults missing w:rFonts")
        if rfonts is not None:
            for slot in ("ascii", "hAnsi", "eastAsia", "cs"):
                lint.check(rfonts.get(w(slot)) is not None,
                           f"styles.xml: docDefaults w:rFonts missing w:{slot} "
                           "(locale-dependent fallback)")
        for el, why in ((w("sz"), "font size"), (w("lang"), "language")):
            lint.check(defaults.find(f"{w('rPrDefault')}/{w('rPr')}/{el}") is not None,
                       f"styles.xml: docDefaults missing {why}")

    style_ids = set()
    for style in root.findall(w("style")):
        style_ids.add(style.get(w("styleId")))
    for style_id in FUNDAMENTAL_STYLES:
        lint.check(style_id in style_ids,
                   f"styles.xml: fundamental style {style_id} not defined")

    for style in root.findall(w("style")):
        for ref in ("basedOn", "next", "link"):
            el = style.find(w(ref))
            if el is not None:
                lint.check(el.get(w("val")) in style_ids,
                           f"styles.xml: style {style.get(w('styleId'))} "
                           f"w:{ref} references unknown style {el.get(w('val'))}")
    return style_ids


def check_style_references(trees, style_ids, lint: Linter) -> None:
    for name, root in trees.items():
        if name == "word/styles.xml":
            continue
        for tag in ("pStyle", "rStyle", "tblStyle"):
            for el in root.iter(w(tag)):
                lint.check(el.get(w("val")) in style_ids,
                           f"{name}: w:{tag} references unknown style {el.get(w('val'))}")


def check_numbering(trees, lint: Linter) -> None:
    root = trees.get("word/numbering.xml")
    if root is None:
        return
    abstract_ids = {el.get(w("abstractNumId"))
                    for el in root.findall(w("abstractNum"))}
    num_ids = set()
    for num in root.findall(w("num")):
        num_ids.add(num.get(w("numId")))
        ref = num.find(w("abstractNumId"))
        lint.check(ref is not None and ref.get(w("val")) in abstract_ids,
                   f"numbering.xml: w:num {num.get(w('numId'))} references "
                   "unknown abstractNum")
    for name, tree in trees.items():
        if name == "word/numbering.xml":
            continue
        for el in tree.iter(w("numId")):
            lint.check(el.get(w("val")) in num_ids,
                       f"{name}: w:numId references unknown num {el.get(w('val'))}")


def check_settings(trees, lint: Linter) -> None:
    root = trees.get("word/settings.xml")
    if root is None:
        return
    for setting in REQUIRED_SETTINGS:
        lint.check(root.find(w(setting)) is not None,
                   f"settings.xml: missing w:{setting} "
                   "(application/locale fallback)")
    for cs in root.iter(w("compatSetting")):
        if cs.get(w("name")) == "compatibilityMode":
            lint.check(cs.get(w("val")) == "15",
                       "settings.xml: compatibilityMode must be 15")
            break
    else:
        lint.error("settings.xml: missing compatibilityMode compat setting")


def lint_template(parts) -> list[str]:
    lint = Linter()
    for required in REQUIRED_PARTS:
        lint.check(required in parts, f"missing required part: {required}")
    trees = parse_parts(parts, lint)
    if lint.errors:
        return lint.errors  # structural problems make later checks meaningless
    check_content_types(parts, trees, lint)
    check_relationships(parts, trees, lint)
    check_self_contained(trees, lint)
    style_ids = check_styles(trees, lint)
    check_style_references(trees, style_ids, lint)
    check_numbering(trees, lint)
    check_settings(trees, lint)
    return lint.errors


def strip_comments(data: bytes) -> bytes:
    # The comments in template/*.xml document the source; they are not
    # needed in the shipped package.
    return re.sub(rb"<!--.*?-->\s*", b"", data, flags=re.DOTALL)


def write_package(parts, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    # [Content_Types].xml first, then deterministic order and a fixed
    # timestamp so identical sources produce byte-identical packages.
    names = ["[Content_Types].xml"] + sorted(n for n in parts
                                             if n != "[Content_Types].xml")
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in names:
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, strip_comments(parts[name].read_bytes()))


def main() -> int:
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUTPUT
    parts = collect_parts()
    errors = lint_template(parts)
    if errors:
        print(f"FAILED: {len(errors)} lint error(s):", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    write_package(parts, output)
    print(f"OK: wrote {output} ({output.stat().st_size} bytes, "
          f"{len(parts)} parts)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
