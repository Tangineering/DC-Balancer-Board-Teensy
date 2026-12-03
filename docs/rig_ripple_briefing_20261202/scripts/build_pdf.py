"""Render ../README.md to ../rig_ripple_briefing_20261202.pdf through headless Microsoft Edge.

Run with C:/Users/ricky/miniforge3/python.exe (needs the `markdown` package).
"""
import os, re, subprocess, markdown

HERE = os.path.dirname(os.path.abspath(__file__))
DOC = os.path.dirname(HERE)
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

CSS = """
@page { size: Letter; margin: 13mm 15mm 13mm 15mm; }
body { font-family: "Cambria", "Georgia", serif; font-size: 9.5pt; line-height: 1.3; color: #111; }
h1 { font-size: 16pt; margin: 0 0 8pt 0; }
h2 { font-size: 12pt; margin: 9pt 0 3pt 0; border-bottom: 0.5pt solid #999; }
h3 { font-size: 10.5pt; margin: 7pt 0 2pt 0; }
p, li { text-align: justify; margin: 3pt 0; } ul { margin: 2pt 0; }
code { font-family: "Consolas", monospace; font-size: 9pt; }
table { border-collapse: collapse; margin: 6pt 0 8pt 0; font-size: 8.5pt; page-break-inside: avoid; }
th, td { border: 0.5pt solid #888; padding: 1pt 5pt; }
th { background: #eee; }
figure { margin: 6pt 0 8pt 0; page-break-inside: avoid; text-align: center; }
figure img { width: 70%; }
figcaption { font-size: 8.5pt; text-align: justify; font-style: italic; margin-top: 2pt; }
"""


def main():
    src = open(os.path.join(DOC, "README.md"), encoding="utf-8").read()
    html = markdown.markdown(src, extensions=["tables"])
    # Join each image paragraph with the italic caption paragraph that follows it into one figure.
    html = re.sub(r'<p><img alt="([^"]*)" src="([^"]+)" /></p>\s*<p><em>(.*?)</em></p>',
                  lambda m: '<figure><img alt="%s" src="%s"/><figcaption>%s</figcaption></figure>'
                  % (m.group(1), m.group(2), m.group(3)), html, flags=re.S)
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><title>Flywheel rig changes and the drive ripple</title>'
            '<style>%s</style></head><body>%s</body></html>' % (CSS, html))
    out_html = os.path.join(DOC, "_briefing_print.html")
    open(out_html, "w", encoding="utf-8").write(page)
    pdf = os.path.join(DOC, "rig_ripple_briefing_20261202.pdf")
    subprocess.run([EDGE, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                    "--print-to-pdf=" + pdf, "file:///" + out_html.replace("\\", "/")], check=True)
    os.remove(out_html)
    print(pdf)


if __name__ == "__main__":
    main()
