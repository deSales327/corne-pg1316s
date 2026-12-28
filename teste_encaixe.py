"""Gera teste-encaixe-1-1.pdf: as duas faces da placa em tamanho real (A4), para imprimir a
100 % e pousar as peças em cima antes de encomendar.

Tem de correr com o Python do KiCad (10.x) e precisa do Microsoft Edge para criar o PDF:

    "%LOCALAPPDATA%\\Programs\\KiCad\\10.0\\bin\\python.exe" teste_encaixe.py
"""
import glob
import os
import subprocess

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(HERE, 'corne-pg1316s.kicad_pcb')
HTML = os.path.join(HERE, 'build', 'teste-encaixe.html')
PDF = os.path.join(HERE, 'teste-encaixe-1-1.pdf')
OX, OY = 18.0, 62.0  # canto da placa na folha (mm)

# Medidas das fichas técnicas (mm), com a peça vista de cima
SWITCH_BODY = (-6.75, -6.5, 6.75, 6.5)
SWITCH_CAVITY = (-2.2, -3.9, 3.8, -1.15)  # janela por baixo do switch, onde fica o LED
SWITCH_PINS = ((5.8, -2.75, 1.2), (-5.8, 2.75, 1.0))
KEYCAP = (-8.0, -8.0, 8.0, 8.0)
LED_BODY = (-1.1, -1.0, 1.1, 1.0)

CSS = """
@page { size: 210mm 297mm; margin: 0 }
* { box-sizing: border-box }
body { margin: 0; font-family: 'Segoe UI', Arial, sans-serif; color: #111 }
.p { width: 210mm; height: 297mm; page-break-after: always; overflow: hidden }
.p:last-child { page-break-after: auto }
svg { display: block }
.txt { padding: 16mm 18mm }
h1 { font-size: 17pt; margin: 0 0 3mm } h2 { font-size: 12.5pt; margin: 6mm 0 1.5mm }
li { font-size: 10.5pt; line-height: 1.4; margin-bottom: 1.6mm } ul { padding-left: 0; margin: 0; list-style: none }
li::before { content: ''; display: inline-block; width: 3.4mm; height: 3.4mm; border: .3mm solid #111; margin-right: 2.5mm; vertical-align: -0.4mm }
p { font-size: 10.5pt; line-height: 1.4; margin: 0 0 2mm }
"""


def mm(v):
    return pcbnew.ToMM(v)


def path(polyset, tr):
    d = []
    for i in range(polyset.OutlineCount()):
        chain = polyset.Outline(i)
        pts = [chain.CPoint(k) for k in range(chain.PointCount())]
        d.append('M' + ' L'.join('%.3f %.3f' % tr(mm(p.x), mm(p.y)) for p in pts) + 'Z')
    return ' '.join(d)


def text(x, y, s, size=2.6, anchor='start', extra=''):
    return f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" text-anchor="{anchor}" {extra}>{s}</text>'


def rect(r, at, angle, style):
    """Retângulo no referencial da peça, vista de cima, com a rotação do KiCad (anti-horária)."""
    return (f'<rect x="{r[0]}" y="{r[1]}" width="{r[2] - r[0]:.3f}" height="{r[3] - r[1]:.3f}" '
            f'transform="translate({at[0]:.3f} {at[1]:.3f}) rotate({-angle:.2f})" {style}/>')


def rulers():
    out = []
    x0, y0 = OX, 48.0
    for k in range(101):
        h = 4 if k % 10 == 0 else 2.6 if k % 5 == 0 else 1.6
        out.append(f'<path d="M{x0 + k} {y0}v{-h}" stroke="#111" stroke-width=".12"/>')
        if k % 10 == 0:
            out.append(text(x0 + k, y0 - 5, k, 2.4, 'middle'))
    out.append(f'<path d="M{x0} {y0}h100" stroke="#111" stroke-width=".2"/>')
    out.append(text(x0 + 104, y0, '100 mm na horizontal'))
    vx, vy = 180.0, 62.0
    for k in range(101):
        h = 4 if k % 10 == 0 else 2.6 if k % 5 == 0 else 1.6
        out.append(f'<path d="M{vx} {vy + k}h{h}" stroke="#111" stroke-width=".12"/>')
        if k % 10 == 0:
            out.append(text(vx + 5, vy + k + .8, k, 2.4))
    out.append(f'<path d="M{vx} {vy}v100" stroke="#111" stroke-width=".2"/>')
    out.append(text(vx - 1, vy + 105, '100 mm na vertical', 2.6, 'middle'))
    return out


def page(board, back):
    side = pcbnew.B_Cu if back else pcbnew.F_Cu
    outline = pcbnew.SHAPE_POLY_SET()
    board.GetBoardPolygonOutlines(outline, True)
    bb = outline.BBox()
    left, right, top = mm(bb.GetLeft()), mm(bb.GetRight()), mm(bb.GetTop())

    def tr(x, y):
        return (OX + (right - x if back else x - left), OY + y - top)

    s = ['<div class="p"><svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 210 297">']
    name = 'VERSO para cima' if back else 'FRENTE para cima'
    s.append(text(OX, 18, f'corne-pg1316s {board.GetTitleBlock().GetRevision()}: metade com o {name}'
                  if back else
                  f'corne-pg1316s {board.GetTitleBlock().GetRevision()}: metade com a {name}', 5.4, extra='font-weight="600"'))
    s.append(text(OX, 25, 'Imprime a 100 % ("Tamanho real"), sem "Ajustar à página". Mede as duas réguas: '
                  'têm de dar 100 mm certos.', 3.3))
    s.append(text(OX, 30, 'Os pads estão a cinzento, as peças a azul e as keycaps a tracejado. '
                  'Os círculos com cruz são furos da placa.', 3.3))
    s += rulers()
    s.append(f'<path d="{path(outline, tr)}" fill="#fff" stroke="#111" stroke-width=".25"/>')

    holes, over = [], []
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.IsOnLayer(side) and pad.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH:
                poly = pcbnew.SHAPE_POLY_SET()
                pad.TransformShapeToPolygon(poly, side, 0, pcbnew.FromMM(0.005), pcbnew.ERROR_INSIDE)
                s.append(f'<path d="{path(poly, tr)}" fill="#c9c9c9" stroke="#555" stroke-width=".08"/>')
            r = mm(pad.GetDrillSize().x) / 2
            if r > 0.35:
                x, y = tr(mm(pad.GetPosition().x), mm(pad.GetPosition().y))
                holes.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{r:.3f}" fill="#fff" stroke="#111" stroke-width=".12"/>'
                             f'<path d="M{x - r:.3f} {y:.3f}h{2 * r:.3f}M{x:.3f} {y - r:.3f}v{2 * r:.3f}" stroke="#111" stroke-width=".06"/>')
        ref = fp.GetReference()
        at = tr(mm(fp.GetPosition().x), mm(fp.GetPosition().y))
        a = fp.GetOrientationDegrees() * (-1 if back else 1)
        if ref[0] == 'S' and ref[1:].isdigit():
            over.append(rect(KEYCAP, at, a, 'fill="none" stroke="#999" stroke-width=".12" stroke-dasharray="1 .8" rx=".6"'))
            over.append(rect(SWITCH_BODY, at, a, 'fill="none" stroke="#1462b8" stroke-width=".2"'))
            over.append(rect(SWITCH_CAVITY, at, a, 'fill="none" stroke="#1462b8" stroke-width=".1" stroke-dasharray=".5 .4"'))
        elif ref[0] == 'L' and ref[1:].isdigit():
            over.append(rect(LED_BODY, at, a, 'fill="none" stroke="#c0392b" stroke-width=".15"'))

    # peças da zona do controlador, a partir dos contornos guardados na placa
    fab = pcbnew.B_Fab if back else pcbnew.F_Fab
    refs = {'MCU1': 'nice!nano', 'DISP1': 'nice!view', 'J1': 'JST-XH', 'RST2' if back else 'RST1': 'reset'}
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if ref in refs:
            layer = pcbnew.F_Fab if ref == 'J1' else fab
            for g in fp.GraphicalItems():
                if g.GetClass() == 'PCB_SHAPE' and g.GetLayer() == layer:
                    poly = pcbnew.SHAPE_POLY_SET()
                    g.TransformShapeToPolygon(poly, layer, 0, pcbnew.FromMM(0.005), pcbnew.ERROR_INSIDE)
                    if g.ShowShape() == 'Rect':
                        pts = [tr(mm(p.x), mm(p.y)) for p in g.GetRectCorners()]
                        dash = ' stroke-dasharray="2 1"' if ref == 'DISP1' else ''
                        over.append('<path d="M' + ' L'.join('%.3f %.3f' % p for p in pts) +
                                    f'Z" fill="none" stroke="#1462b8" stroke-width=".2"{dash}/>')
                    else:
                        over.append(f'<path d="{path(poly, tr)}" fill="#1462b8"/>')
        elif ref == 'PWR1' and (fp.GetLayer() == pcbnew.B_Cu) == back:
            for g in fp.GraphicalItems():
                if g.GetClass() == 'PCB_SHAPE' and g.GetLayerName() == 'User.Drawings':
                    poly = pcbnew.SHAPE_POLY_SET()
                    g.TransformShapeToPolygon(poly, g.GetLayer(), 0, pcbnew.FromMM(0.005), pcbnew.ERROR_INSIDE)
                    over.append(f'<path d="{path(poly, tr)}" fill="#1462b8"/>')
    s += over + holes

    def pos(ref):
        p = board.FindFootprintByReference(ref).GetPosition()
        return tr(mm(p.x), mm(p.y))
    mx, my = pos('MCU1')
    blue = 'fill="#1462b8"'
    s.append(text(mx, my - 3, 'nice!nano', 2.6, 'middle', blue))
    s.append(text(mx, my + .5, 'componentes', 2, 'middle', blue))
    s.append(text(mx, my + 3, 'para BAIXO' if back else 'para CIMA', 2, 'middle', blue))
    s.append(text(mx, my + 8, 'nice!view por cima', 1.7, 'middle', blue))
    bx, by = pos('J1')  # pino 1 = BAT+
    s.append(text(bx + (-2.6 if back else 2.6), by + .8, '+', 3, 'middle', 'fill="#c0392b" font-weight="700"'))
    s.append(text(mx, my - 18.2, 'USB', 2.2, 'middle', blue))

    y = OY + 96
    notes = [
        'Nesta folha a placa está vista de cima, tal como fica na secretária nesta metade.',
        'Azul contínuo: corpo do switch, nice!nano, JST-XH, interruptor e reset.',
        'Azul tracejado: nice!view e janela por baixo do switch.',
        'Vermelho: LED WS2812B-2020-V6 (2,2 × 2,0 mm). Cinzento tracejado: keycap de 16 × 16 mm.',
        'nice!view: usa a fila de furos ' + ('de baixo' if back else 'de cima') + ' desta folha.',
    ]
    for n in notes:
        s.append(text(OX, y, n, 3.1))
        y += 5.2
    s.append(detail(OX, y + 4))
    s.append('</svg></div>')
    return '\n'.join(s)


def detail(x, y, k=5):
    """Switch, janela e LED ampliados, para se perceber onde o LED tem de caber."""
    cx, cy = x + 8.4 * k, y + 5 + 7.2 * k
    s = [f'<rect x="{x}" y="{y}" width="{16.8 * k:.1f}" height="{15.6 * k:.1f}" fill="none" stroke="#bbb" stroke-width=".2"/>',
         text(x + 2, y + 5, f'AMPLIADO {k}× (não serve para medir)', 3, extra='fill="#c0392b" font-weight="600"'),
         f'<g transform="translate({cx} {cy}) scale({k})">']
    for r in ((-3.275, 1.65, -.025, 3.65), (.925, 1.65, 3.275, 3.65), *(
            (sx * 6.35 - 1, sy * 6 - 1, sx * 6.35 + 1, sy * 6 + 1) for sx in (-1, 1) for sy in (-1, 1))):
        s.append(rect(r, (0, 0), 0, 'fill="#c9c9c9"'))
    s.append(rect(SWITCH_BODY, (0, 0), 0, 'fill="none" stroke="#1462b8" stroke-width=".08"'))
    s.append(rect(SWITCH_CAVITY, (0, 0), 0, 'fill="#1462b8" fill-opacity=".1" stroke="#1462b8" stroke-width=".05"'))
    for px in (-.915, .915):
        for py in (-.55, .55):
            s.append(rect((px - .35, py - 2.525 - .35, px + .35, py - 2.525 + .35), (0, 0), 0, 'fill="#c9c9c9"'))
    s.append(rect(LED_BODY, (0, -2.525), 0, 'fill="none" stroke="#c0392b" stroke-width=".07"'))
    for px, py, d in SWITCH_PINS:
        s.append(f'<circle cx="{px}" cy="{py}" r="{d / 2}" fill="none" stroke="#111" stroke-width=".05"/>')
    s.append('</g>')
    tx = x + 16.8 * k + 5
    for i, (t, c) in enumerate((('LED (vermelho): 2,2 × 2,0 mm', '#c0392b'), ('e 0,84 mm de altura', '#c0392b'),
                                ('Janela do switch (azul claro):', '#1462b8'), ('6,0 × 2,75 mm', '#1462b8'),
                                ('Folga prevista à volta do LED:', '#111'), ('0,37 mm em cima e em baixo', '#111'),
                                ('A altura da janela não vem na', '#111'), ('ficha técnica: tem de ser testada.', '#111'))):
        s.append(text(tx, y + 10 + i * 5 + (i // 2) * 2, t, 3.1, extra=f'fill="{c}"'))
    return '\n'.join(s)


CHECKLIST = """<div class="p"><div class="txt">
<h1>O que testar antes de encomendar</h1>
<p>Marca cada ponto nas duas folhas (frente e verso). Se algum falhar, tira uma fotografia por cima, com uma régua ao lado.</p>
<h2>0. Escala</h2><ul>
<li>As duas réguas medem 100 mm certos (aceita até 0,3 mm de erro).</li></ul>
<h2>1. Switch PG1316S</h2>
<p>Cola a folha a cartão e fura com um alfinete os 4 furos de uma tecla, para os pinos do switch entrarem.</p><ul>
<li>Os dois pinos de plástico do switch acertam nos furos.</li>
<li>As 4 patas de metal dos cantos ficam em cima dos pads cinzentos.</li>
<li>Os dois contactos por baixo ficam em cima dos dois pads do meio. Marca-os com caneta por baixo do switch e pousa-o para ver onde tocam.</li>
<li>Com dois switches lado a lado e keycaps postas, as keycaps não se tocam.</li></ul>
<h2>2. LED debaixo do switch (o teste mais importante)</h2><ul>
<li>O LED encaixa nos 4 pads pequenos e não tapa os contactos do switch.</li>
<li>Com o LED pousado numa mesa e o switch por cima, com a janela alinhada, o switch fica <b>totalmente assente</b> e não baloiça.</li>
<li>A tecla carrega até ao fundo sem bater no LED.</li></ul>
<h2>3. Controlador e ecrã</h2><ul>
<li>As duas filas de 12 furos do nice!nano (ou clone) acertam. A fila começa no <b>D1</b> e no <b>RAW</b>: o par de furos extra junto ao USB fica fora.</li>
<li>Há espaço para a ficha USB-C entrar, sem bater na placa nem no JST-XH.</li>
<li>Os 5 furos do nice!view acertam na fila certa e o ecrã fica por cima do controlador.</li></ul>
<h2>4. Bateria, interruptor e reset</h2><ul>
<li>O JST-XH (2,50 mm entre pinos) acerta nos furos e a ficha entra sem bater no controlador.</li>
<li>O + (vermelho) da tua bateria fica do lado do <b>pino 1 = BAT+</b>. Confirma com um multímetro: não há norma para as cores da ficha, e trocada estraga o controlador.</li>
<li>O interruptor acerta nos pads e a patilha fica acessível na borda.</li>
<li>Os fios da bateria passam no furo de 3,2 mm e o reset carrega-se bem.</li></ul>
<h2>O que o papel não mostra</h2>
<p>A solda, os LEDs a funcionar com a bateria e o carregamento. Testa um LED V6 com o nice!nano numa breadboard: VDD no RAW, GND no GND e DIN no D0.</p>
</div></div>"""


def main():
    board = pcbnew.LoadBoard(PCB)
    os.makedirs(os.path.dirname(HTML), exist_ok=True)
    with open(HTML, 'w', encoding='utf8') as f:
        f.write(f'<!DOCTYPE html><html lang="pt"><meta charset="utf-8"><title>corne-pg1316s: teste de encaixe 1:1</title>'
                f'<style>{CSS}</style><body>{page(board, False)}{page(board, True)}{CHECKLIST}</body></html>')
    edge = next(p for p in glob.glob(r'C:\Program Files*\Microsoft\Edge\Application\msedge.exe'))
    subprocess.run([edge, '--headless', '--disable-gpu', '--no-pdf-header-footer',
                    '--user-data-dir=' + os.path.join(HERE, 'build', 'edge'),
                    '--print-to-pdf=' + PDF, 'file:///' + HTML.replace('\\', '/')], check=True, timeout=120)
    print(PDF)


if __name__ == '__main__':
    main()
