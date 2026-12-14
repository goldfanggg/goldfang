"""docs/store-description.html as Markdown, for Wago's description editor: python tools/store_md.py IN.html OUT.md"""
import re, io, sys
h = io.open(sys.argv[1], encoding="utf-8").read()
def inline(s):
    s = re.sub(r'<img src="([^"]+)" alt="([^"]*)"[^>]*>', r'![\2](\1)', s)
    s = re.sub(r'<a href="([^"]+)">([^<]+)</a>', r'[\2](\1)', s)
    s = re.sub(r'</?strong>', '**', s)
    return s.replace('&gt;', '>').replace('&lt;', '<').replace('&amp;', '&')
out = []
for line in h.splitlines():
    line = line.strip()
    if not line or line in ('<ul>',): continue
    if line == '</ul>': out.append(''); continue
    m = re.match(r'<h3>(.*)</h3>$', line)
    if m: out.append('### ' + inline(m.group(1))); out.append(''); continue
    m = re.match(r'<li>(.*)</li>$', line)
    if m: out.append('- ' + inline(m.group(1))); continue
    m = re.match(r'<p>(.*)</p>$', line)
    if m: out.append(inline(m.group(1))); out.append(''); continue
    raise SystemExit("unhandled: " + line)
io.open(sys.argv[2], "w", encoding="utf-8", newline="\n").write("\n".join(out).rstrip() + "\n")
