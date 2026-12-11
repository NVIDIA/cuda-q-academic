#!/usr/bin/env python3
"""Embed the manifest's generated examples in their standalone widget HTML."""
import html
import io
import json
import keyword
import re
import tokenize

from check_examples import MANIFEST, ROOT, SNIPPET, notebook_ready


def highlighted_source(source):
    """Escape the original text and add color spans without changing whitespace."""
    offsets = [0]
    for line in source.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    classes = {tokenize.COMMENT: "tok-comment", tokenize.STRING: "tok-string",
               tokenize.NUMBER: "tok-number"}
    pieces = []
    cursor = 0
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        style = classes.get(token.type)
        if token.type == tokenize.NAME and keyword.iskeyword(token.string):
            style = "tok-keyword"
        if style:
            start = offsets[token.start[0] - 1] + token.start[1]
            end = offsets[token.end[0] - 1] + token.end[1]
            pieces.append(html.escape(source[cursor:start], quote=False))
            pieces.append(f'<span class="{style}">{html.escape(token.string, quote=False)}</span>')
            cursor = end
    pieces.append(html.escape(source[cursor:], quote=False))
    return "".join(pieces)


def main():
    entries = json.loads((ROOT / MANIFEST).read_text())["examples"]
    for entry in entries:
        if not entry.get("generate_snippet"):
            continue
        source = (ROOT / entry["python"]).read_text()
        snippet = highlighted_source(notebook_ready(source).rstrip("\n"))
        for name in entry.get("slider_inputs", []):
            # Widgets may replace only this numeric list with current slider values.
            assignment = rf"^({re.escape(name)} = )(\[.*\])$"
            snippet, count = re.subn(
                assignment,
                lambda m: f'{m[1]}<span data-input="{html.escape(name)}">{m[2]}</span>',
                snippet, flags=re.MULTILINE)
            if count != 1:
                raise ValueError(f"{entry['python']}: expected one list assignment to {name}")
        page = ROOT / entry["html"]
        original = page.read_text()
        result, count = SNIPPET.subn(lambda _: f'<code class="snippet-code">{snippet}</code>', original)
        if count != 1:
            raise ValueError(f"{page}: expected one snippet-code element")
        if result != original:
            page.write_text(result)
            print(f"Updated {entry['html']}")


if __name__ == "__main__":
    main()
