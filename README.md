# BlankTemplateBuilder

Builds a minimal, **fully-specified** Word template (`.dotx`) that does not
depend on the shipped `normal.dotm`, the machine's locale, or any
Word/LibreOffice built-in default fallbacks. Documents created from it carry
all of their formatting definitions with them and transport across platforms
with high fidelity.

## How it works

The template lives in this repository as an **exploded OPC package**: every
XML part is hand-authored, readable source code under `template/`. A
dependency-free Python script lints the parts and zips them into a `.dotx`.

```
template/
├── [Content_Types].xml          part/content-type map (template main part type)
├── _rels/.rels                  package-level relationships
├── docProps/{core,app}.xml      document properties
└── word/
    ├── document.xml             blank body + explicit A4 section properties
    ├── _rels/document.xml.rels  part-level relationships
    ├── styles.xml               docDefaults + fully pinned style definitions
    ├── settings.xml             locale-sensitive settings pinned
    ├── fontTable.xml            font metadata for faithful substitution
    ├── numbering.xml            bullet + ordered lists, all 9 levels each
    ├── footnotes.xml            explicit footnote separators
    └── endnotes.xml             explicit endnote separators
build.py                         linter + deterministic packager
```

## Usage

```sh
python3 build.py                 # writes dist/Blank.dotx
python3 build.py out/My.dotx     # custom output path
```

The build fails (exit code 1) if any lint check fails; it never ships a
partially specified package. Output is byte-reproducible: identical sources
produce identical `.dotx` files (fixed zip timestamps, deterministic part
order, XML comments stripped).

## What is pinned, and why

Everything left unspecified in an OOXML file is filled in by the consuming
application from its own defaults, which vary by product, version and locale.
The template therefore pins:

| Fallback risk | Pinned in |
| --- | --- |
| Default font/size/language (app + locale dependent) | `w:docDefaults` in `styles.xml`, all four script slots (`ascii`, `hAnsi`, `eastAsia`, `cs`) |
| Built-in style formatting (differs per app/version) | explicit `w:style` definitions, literal values only |
| Paper size (Letter vs A4 by locale) | `w:pgSz` in `document.xml` |
| Default tab stop (720 twips in Word, metric in LibreOffice locales) | `w:defaultTabStop` |
| Decimal symbol / list separator (locale) | `w:decimalSymbol`, `w:listSeparator` |
| Layout algorithm generation | `compatibilityMode` 15 |
| List bullet glyphs, fonts and indents | `numbering.xml`, all 9 levels |
| Footnote/endnote separators | `footnotes.xml` / `endnotes.xml` |
| Font substitution quality on missing fonts | PANOSE/signature data in `fontTable.xml` |

Two deliberate design rules:

* **No theme part, no theme references.** Fonts are named literally and
  colors are literal hex, so nothing resolves through `theme1.xml` or the
  locale's theme-font tables. The linter rejects `w:asciiTheme`,
  `w:themeColor`, etc.
* **No external template dependency.** The linter rejects
  `w:attachedTemplate` and `w:linkStyles`.

Omission is only allowed where the ECMA-376 spec itself defines the default
value (spec defaults are portable; *application* defaults are not).

## Lint checks (run on every build)

* All required parts present; all parts well-formed XML.
* Every part has a content type; the main part uses the `.dotx` template
  content type (a plain document type makes Word treat it as a `.docx`).
* Every relationship target resolves to an existing part.
* No `w:attachedTemplate` / `w:linkStyles` / theme-referencing attributes.
* `w:docDefaults` present with all four font slots, size and language.
* The four fundamental styles (`Normal`, `DefaultParagraphFont`,
  `TableNormal`, `NoList`) are defined; every `w:basedOn`/`w:next`/`w:link`/
  `w:pStyle`/`w:rStyle`/`w:tblStyle` reference resolves.
* Every `w:num` points to an existing `w:abstractNum`; every `w:numId`
  reference resolves.
* `settings.xml` pins `defaultTabStop`, `decimalSymbol`, `listSeparator`
  and `compatibilityMode` 15.

## Known limits and extension points

* **Rendering fidelity is not layout-engine fidelity.** The template pins
  every formatting *definition*, but Word and LibreOffice still break lines
  and paginate with different engines. Pixel-perfect transport is PDF's job.
* **Fonts must exist on the target platform.** Arial is metrically
  substituted everywhere (e.g. Liberation Sans on Linux). For CJK content,
  replace the `eastAsia` slots with a platform-appropriate font or embed
  fonts (`w:embedRegular` + obfuscated `.odttf` parts) - mind font licensing.
* **Only styles defined here are pinned.** If a user applies a built-in
  style the template does not define (e.g. `Heading 4`, `TOC 1`), the
  application instantiates its own definition. Extend `styles.xml` with any
  style your users may reach for; the linter keeps references consistent.
* Application-level behavior (autocorrect, smart quotes, proofing tools)
  lives in the application, not the file, and cannot be pinned here.

## Verifying a build

```sh
python3 build.py
soffice --headless --convert-to pdf dist/Blank.dotx   # smoke test: parses + renders
```

Recommended test matrix before shipping template changes: current Word on
Windows and macOS, LibreOffice Writer, and one non-English locale (a CJK or
A4-paper locale exposes locale fallbacks quickly). Also round-trip: create a
document from the template, save it in each application, and reopen it
elsewhere - saving is where foreign defaults leak back in. Opening the built
file in Word must never show the "unreadable content" repair dialog; repaired
content is rebuilt from application defaults, defeating the template's
purpose.
