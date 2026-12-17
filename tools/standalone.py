"""Pack the application next to this tools folder into one offline HTML file."""
import base64,hashlib,re,sys
from pathlib import Path as P
def build(root):
    uri=lambda buf:base64.b64encode(buf).decode('ascii')
    scripts=[]
    def collect(match):
        scripts.append((root/match.group(1)).read_text())
        return ''
    html=(root/'index.html').read_text()
    html=re.sub(r'<script (?:defer )?src="([\w./-]+)"(?: defer)?></script>',collect,html)
    assert scripts and all('</script' not in s.lower() for s in scripts)
    if (root/'speaker.svg').is_file():
        image='data:image/svg+xml;base64,'+uri((root/'speaker.svg').read_bytes())
        scripts=[s.replace('src="speaker.svg"','src="'+image+'"') for s in scripts]
    html=html.replace('</body>', ''.join('<script>'+s+'</script>' for s in scripts)+'</body>')
    styles=re.findall(r'<link rel="stylesheet" href="([^"]+)">',html)
    assert len(styles)==1
    css=(root/styles[0]).read_text()
    html=html.replace('<link rel="stylesheet" href="'+styles[0]+'">','<style>'+css+'</style>')
    def digest(s):return "'sha256-"+uri(hashlib.sha256(s.encode()).digest())+"'"
    html=html.replace("script-src 'self'",'script-src '+' '.join(map(digest,scripts)),1)
    html=html.replace("style-src 'self' 'unsafe-inline'","style-src 'unsafe-inline'",1).replace("style-src 'self'",'style-src '+digest(css),1)
    return html
if __name__=='__main__':
    dest=P(sys.argv[1])
    root=P(__file__).resolve().parent.parent
    if dest.resolve()==(root/'index.html').resolve():raise SystemExit('Specify a separate output path')
    dest.write_bytes(build(root).encode('utf-8'))
