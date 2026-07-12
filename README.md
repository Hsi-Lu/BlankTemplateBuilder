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
| Lists created by users | `List Bullet` / `List Number` style families and the mixed-format `List Combo` style, all linked to pinned numbering (see below) |
| Table formatting | `Normal Table` defaults + `Table Grid` style with literal borders |
| Styles auto-applied by app features (TOC fields, comments, endnotes, page numbers, placeholders) | explicit definitions in `styles.xml` |
| Theme/style-set switching in Word's Design tab | `w:styleLockTheme` + `w:styleLockQFSet` |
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
value (spec defaults are portable; *application* defaults are not). Do NOT
try to specify every element the schema allows: each extra setting is another
cross-application compatibility surface, and settings with spec-defined
defaults gain nothing from being restated.

## Standardized lists: use styles, not the list galleries

The Bullet Library / Numbering Library / Multilevel List galleries in the
application UI are **not stored in the document or template** - they are
application resources (plus a per-user MRU). A template cannot replace,
restrict or reorder them, and when a user picks a gallery preset the
application synthesizes a *new*, application-defined numbering definition
that bypasses everything pinned here.

The transportable alternative shipped in this template:

* Paragraph styles `List Bullet` / `List Bullet 2` / `List Bullet 3` and
  `List Number` / `List Number 2` / `List Number 3` are bound to the pinned
  definitions in `numbering.xml` (the numbering levels link back via
  `w:pStyle`, so style and numbering always stay paired).
* Users pick these from the style gallery/pane like any other style; bullets,
  numbers, fonts and indents then come from the template on every platform.
* Naming caveat: LibreOffice maps built-in Word style names to its own UI
  names on import - `List Bullet` shows up as "List 1" and `List Number` as
  "Numbering 1" in Writer's style list. The formatting still comes from the
  template; only the display name differs. Typing the Word name into
  Writer's style box would create a new empty style, so apply them from the
  styles sidebar instead.
* Mixing bullet and number per level, style-per-depth approach: pick the
  style for the look you want at each depth - the two families form a
  matrix ({bullet, number} x {level 1..3}) and share the same indent grid
  (360/720/1080 twips), so any combination nests cleanly by switching
  styles as you move between levels. Because the families are separate
  list instances, interleaving bullets does not disturb numbering (1., 2.,
  bullets, 3. continues). Sub-level numbering (a., b.) restarts only when
  its own parent number advances; users can force a restart with Word's
  "Restart at 1", which creates an override that still references the
  pinned definition - fidelity is preserved.
* Mixing bullet and number per level, single-list approach: `List Combo`
  (`ListCombo`) is one style backed by one list (`numId` 5, `abstractNumId`
  4) whose levels alternate bullet/decimal/bullet/decimal.../ Apply the
  style once, then use Tab / Shift+Tab (Increase/Decrease List Level) to
  move between levels while typing - level 1 renders as a bullet, level 2
  as `1.`/`2.`/`3.`, level 3 back to a bullet, and so on, with the decimal
  counter restarting under each new parent bullet (`w:lvlRestart`). This is
  the more general answer to "can a user get a bullet at one level and
  numbers at the next": an OOXML level's format is still fixed once
  authored (a level cannot itself be "bullet or number, whichever the user
  later wants"), but nothing requires every level in one definition to
  share a format, so the definition itself can encode any level/format
  sequence you choose. Extend or reorder the alternation in `numbering.xml`
  to fit your needs, or add another `abstractNum` for a different sequence
  (e.g. number-then-bullet) alongside a second style.
* For a combination not covered by any shipped style, the portable way for
  a user to build one ad hoc is the app's own list-editing dialog (Word:
  Format > Bullets & Numbering > Define New Multilevel List; LibreOffice:
  Format > Bullets and Numbering, "Position"/"Customize" tabs). This
  writes a concrete, literal-valued level definition straight into the
  document's own `numbering.xml` - unlike the gallery *thumbnails*
  discussed below, the *result* of using this dialog is fully portable
  data in the document, not an application default. It just won't be one
  of the pre-defined, template-provided combinations, so keep to literal
  fonts/colors while authoring it.
* The toolbar list buttons still work and still produce app-defined lists -
  that cannot be disabled by markup alone. To actually enforce styles-only
  formatting, enable Word's formatting restrictions (Review > Restrict
  Editing > "Limit formatting to a selection of styles"; stored as
  `w:documentProtection` plus per-style `w:locked` flags). This is not
  enabled by default here because enforcement is intrusive and LibreOffice
  support for it is partial.
* `w:styleLockTheme` and `w:styleLockQFSet` are set, which disables Word's
  Design-tab theme and style-set switchers - the two other one-click ways
  users can re-map document-wide formatting. LibreOffice ignores these flags
  and drops them when it saves a document (Word-only protection).

## What a template can and cannot control

Template-controllable (all covered here): styles of every kind (paragraph,
character, table, numbering), numbering definitions, section/page geometry,
default fonts and languages, footnote/endnote separators and numbering,
document settings, font-substitution metadata, document properties.

Template-controllable but deliberately not shipped: a theme part (avoided in
favor of literal values), font embedding (licensing-dependent), header/footer
parts (add when actual content is needed), and **building blocks** (Quick
Parts, cover pages, watermark gallery entries). Building blocks live in a
glossary part (`word/glossary/document.xml`) inside a template; ship one only
when you have real content to standardize. Note that Word's built-in cover
page/watermark galleries come from its own locale-specific
`Building Blocks.dotx` and cannot be suppressed from a template.

Not controllable from any file: the application's list/table/text-box
galleries, autocorrect and autoformat behavior (smart quotes, auto-lists),
proofing tools, and the definitions the application uses when it synthesizes
new formatting objects (e.g. gallery lists).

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
