"""Render FrameCue's dated Markdown release list inside the static page template."""

import argparse
from datetime import datetime
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "changelog.html"
APP = ROOT / "app.html"
MARKER = "<!-- Generated from changelog.md by scripts/changelog.py -->"


def render(intro, entries):
    title, description = intro.removeprefix("# ").strip().split("\n\n")
    yield f"<h1>{escape(title)}</h1>\n<p>{escape(description)}</p>"
    previous = None
    for entry in entries:
        heading, *lines = entry.strip().splitlines()
        version, summary = heading.split(" — ", 1)
        day = datetime.strptime(version, "v%Y.%m.%d").date()
        if version != f"v{day:%Y.%m.%d}" or not summary or not any(lines):
            raise ValueError(f"Expected a dated version, title and notes in {heading}")
        if previous and day >= previous:
            raise ValueError("Versions must be unique and newest first")
        previous = day
        yield f'<section id="{version}">'
        yield f'  <div><a href="#{version}">{version}</a>'
        yield f'    <time datetime="{day}">{day.day} {day:%B %Y}</time></div>'
        yield f'  <div><h2>{escape(summary)}</h2><ul>'
        for line in filter(None, lines):
            if not line.startswith("- "):
                raise ValueError(f"Expected a release bullet in {version}")
            yield f"    <li>{escape(line[2:])}</li>"
        yield "  </ul></div>\n</section>"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    current = PAGE.read_text(encoding="utf-8")
    header, content = current.split(MARKER)
    _, footer = content.split("</main>")
    markdown = (ROOT / "changelog.md").read_text(encoding="utf-8")
    intro, *entries = markdown.strip().split("\n## ")
    if not entries:
        raise ValueError("Expected at least one release")
    notes = "\n".join(render(intro, entries))
    updated = f"{header}{MARKER}\n{notes}\n</main>{footer}"
    version = entries[0].split(" ", 1)[0]
    app = APP.read_text(encoding="utf-8")
    marker = '<small id="appVersion">'
    before, rest = app.split(marker)
    _, after = rest.split("</small>", 1)
    updated_app = f"{before}{marker}{version}</small>{after}"
    for path, old, new in [(PAGE, current, updated), (APP, app, updated_app)]:
        if old == new:
            continue
        if options.check:
            raise SystemExit(f"Run python3 scripts/changelog.py to update {path.name}")
        path.write_text(new, encoding="utf-8")


if __name__ == "__main__":
    main()
