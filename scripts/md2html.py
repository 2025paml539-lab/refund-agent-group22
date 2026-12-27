"""Small markdown to HTML converter for our README and report (no extra package needed).
Usage: python scripts/md2html.py README.md README.html "Page title"
It only handles what we use: headings, paragraphs, lists, tables, code blocks, `code`, **bold**, links, images.
"""
import html, re, sys

def inline(t):
    """Escape the text, then turn `code`, **bold**, images and [text](url) links into HTML."""
    t = html.escape(t, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r'<img src="\2" alt="\1" style="max-width:100%">', t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', t)
    return t

def convert(md):
    """Go through the markdown line by line and build the HTML body."""
    out, lines, i = [], md.splitlines(), 0
    while i < len(lines):
        s = lines[i]
        if s.startswith("```"):                      # code block until the closing ```
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            out.append("<pre>" + html.escape("\n".join(lines[i + 1:j])) + "</pre>")
            i = j + 1
            continue
        m = re.match(r"(#{1,3}) (.*)", s)
        if m:                                        # heading
            n = len(m.group(1))
            out.append(f"<h{n}>{inline(m.group(2))}</h{n}>")
        elif s.startswith("|"):                      # table: collect all rows that start with |
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            head = "".join(f"<th>{inline(c)}</th>" for c in rows[0])
            body = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rows[1:])
            out.append(f"<table><tr>{head}</tr>{body}</table>")
            continue
        elif s.startswith("- "):                     # bullet list
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(f"<li>{inline(lines[i][2:])}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue
        elif re.match(r"\d+\. ", s):                 # numbered list
            items = []
            while i < len(lines) and re.match(r"\d+\. ", lines[i]):
                items.append(f"<li>{inline(lines[i].split('. ', 1)[1])}</li>")
                i += 1
            out.append("<ol>" + "".join(items) + "</ol>")
            continue
        elif s.strip() == "<div class=pb></div>":    # page break for the PDF
            out.append('<div style="page-break-after:always"></div>')
        elif s.strip():                              # normal paragraph
            out.append(f"<p>{inline(s)}</p>")
        i += 1
    return "\n".join(out)

CSS = ("body{font-family:Arial,sans-serif;max-width:900px;margin:30px auto;line-height:1.45;font-size:14px}"
       "table{border-collapse:collapse;margin:8px 0}td,th{border:1px solid #999;padding:4px 8px;text-align:left;vertical-align:top}"
       "th{background:#eee}pre{background:#f4f4f4;padding:8px;white-space:pre-wrap;font-size:12px}code{background:#f4f4f4}")

if __name__ == "__main__":
    # read the markdown file, convert it and write one HTML page with simple styling
    src, dst = sys.argv[1], sys.argv[2]
    title = sys.argv[3] if len(sys.argv) > 3 else "Report"
    body = convert(open(src, encoding="utf-8").read())
    page = (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{html.escape(title)}</title>"
            f"<style>{CSS}</style></head><body>\n{body}\n</body></html>\n")
    open(dst, "w", encoding="utf-8").write(page)
    print("wrote", dst)
