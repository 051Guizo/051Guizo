"""Markdown básico. Nunca executa código ou abre links."""
import re

INLINE = re.compile(r'(`[^`]+`|\*\*[^*]+\*\*|(?<!\w)\*[^*]+\*(?!\w))')

def render(text, write):
    code = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            if not code:
                write("  "+(line.strip()[3:].strip() or "Código")+"\n","lang")
            code = not code
            continue
        if code:
            write(line+"\n","code")
            continue
        head = re.match(r"^#{1,6}\s+",line)
        if head:
            write(line[head.end():].replace("**","")+"\n","head")
            continue
        line = re.sub(r"^([ ]*)[-*+]\s+",r"\1•  ",line)
        if line.startswith("> "):
            write(line[2:]+"\n","quote")
            continue
        for i,part in enumerate(INLINE.split(line)):
            if i%2:
                tag,n = ("mono",1) if part.startswith("`") else ("strong",2) if part.startswith("**") else ("em",1)
                write(part[n:-n],tag)
            elif part:
                write(part)
        write("\n")
