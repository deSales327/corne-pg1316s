"""Segunda fase: acrescenta o conector da bateria (JST-XH), o furo para os fios e o
botão de reset, roteia com o Freerouting, enche o plano de GND, corre o DRC e exporta os gerbers.

Tem de correr com o Python do KiCad (10.x):

    "%LOCALAPPDATA%\\Programs\\KiCad\\10.0\\bin\\python.exe" finalizar_pcb.py <freerouting.jar>

Com --acabar em vez do .jar, só repete o DRC e os gerbers de uma placa já roteada.

Lê e reescreve corne-pg1316s.kicad_pcb (gerado por gerar_pcb.py).
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import zipfile

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(HERE, 'corne-pg1316s.kicad_pcb')
BUILD = os.path.join(HERE, 'build')
KICAD = os.path.dirname(os.path.dirname(sys.executable))
LIB = glob.glob(os.path.join(KICAD, 'share', 'kicad', 'footprints'))[0]
CLI = os.path.join(KICAD, 'bin', 'kicad-cli.exe')

# Posições relativas ao centro do controlador (mm), na faixa entre ele e a borda da direita
XH_PIN1 = (12.0, -11.0)  # conector rodado 90°: o pino 2 fica 2,5 mm acima
HOLE = (12.6, -4.5)
RESET = (13.0, 11.0)
# Ponta do controlador oposta ao USB, onde fica a antena: sem cobre em nenhuma das faces
ANTENNA = (-6.4, 11.6, 6.4, 16.6)
# Corrente da bateria e dos LEDs: pistas mais largas
POWER_NETS = ('BAT', 'BAT-')
POWER_TRACK = 0.5


def mm(x, y):
    return pcbnew.VECTOR2I_MM(x, y)


def net(board, name):
    n = board.FindNet(name)
    if n is None:
        n = pcbnew.NETINFO_ITEM(board, name)
        board.Add(n)
    return n


def add_footprint(board, lib, name, ref, pos, nets=None):
    fp = pcbnew.FootprintLoad(os.path.join(LIB, lib + '.pretty'), name)
    fp.SetReference(ref)
    fp.Reference().SetVisible(False)  # não há espaço para as referências junto à borda
    fp.SetPosition(mm(*pos))
    for pad in fp.Pads():
        if nets and pad.GetNumber() in nets:
            pad.SetNet(net(board, nets[pad.GetNumber()]))
    board.Add(fp)
    return fp


def set_rules(board):
    """Regras de desenho dentro das capacidades normais da JLCPCB/PCBWay (2 camadas)."""
    ds = board.GetDesignSettings()
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetClearance(pcbnew.FromMM(0.2))
    nc.SetTrackWidth(pcbnew.FromMM(0.25))
    nc.SetViaDiameter(pcbnew.FromMM(0.6))
    nc.SetViaDrill(pcbnew.FromMM(0.3))
    power = pcbnew.NETCLASS('Power')
    power.SetClearance(pcbnew.FromMM(0.2))
    power.SetTrackWidth(pcbnew.FromMM(POWER_TRACK))
    power.SetViaDiameter(pcbnew.FromMM(0.8))
    power.SetViaDrill(pcbnew.FromMM(0.4))
    ds.m_NetSettings.SetNetclass('Power', power)
    for name in POWER_NETS:
        net(board, name)
        ds.m_NetSettings.SetNetclassPatternAssignment(name, 'Power')
    board.SynchronizeNetsAndNetClasses(True)
    ds.m_CopperEdgeClearance = pcbnew.FromMM(0.2)
    ds.m_HoleClearance = pcbnew.FromMM(0.2)
    ds.m_TrackMinWidth = pcbnew.FromMM(0.127)  # o Freerouting estreita algumas pistas junto aos pads


# Exceções só para a geometria interna dos footprints herdados do dust (o dust foi
# fabricado e montado com eles); pistas e zonas continuam sujeitas às regras normais.
DRU = """(version 1)
(rule "switch + diodo + LED: furos e pads do proprio footprint"
  (condition "(A.memberOfFootprint('S*') || A.memberOfFootprint('D*') || A.memberOfFootprint('L*')) && (B.memberOfFootprint('S*') || B.memberOfFootprint('D*') || B.memberOfFootprint('L*'))")
  (constraint hole_clearance (min 0.1mm))
  (constraint edge_clearance (min 0.1mm)))
"""
# o díodo fica de propósito entre os pinos do switch; a biblioteca do autor não está instalada
IGNORE = ('pth_inside_courtyard', 'lib_footprint_issues')


def project_rules():
    with open(PCB.replace('.kicad_pcb', '.kicad_dru'), 'w', encoding='utf8') as f:
        f.write(DRU)
    pro_path = PCB.replace('.kicad_pcb', '.kicad_pro')
    pro = json.load(open(pro_path, encoding='utf8'))
    sev = pro.setdefault('board', {}).setdefault('design_settings', {}).setdefault('rule_severities', {})
    for k in IGNORE:
        sev[k] = 'ignore'
    # a classe Power também fica no projeto, para quem abrir a placa no KiCad
    ns = pro.setdefault('net_settings', {})
    classes = [c for c in ns.get('classes', []) if c['name'] != 'Power']
    base = next(c for c in classes if c['name'] == 'Default')
    ns['classes'] = classes + [dict(base, name='Power', priority=0, track_width=POWER_TRACK,
                                    via_diameter=0.8, via_drill=0.4)]
    ns['netclass_patterns'] = [{'netclass': 'Power', 'pattern': n} for n in POWER_NETS]
    with open(pro_path, 'w', encoding='utf8') as f:
        json.dump(pro, f, indent=2)


def gnd_zones(board):
    box = board.GetBoardEdgesBoundingBox()
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(net(board, 'GND'))
        z.SetLocalClearance(pcbnew.FromMM(0.3))
        z.SetMinThickness(pcbnew.FromMM(0.25))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        o = z.Outline()
        o.NewOutline()
        for x, y in ((box.GetLeft(), box.GetTop()), (box.GetRight(), box.GetTop()),
                     (box.GetRight(), box.GetBottom()), (box.GetLeft(), box.GetBottom())):
            o.Append(x, y)
        board.Add(z)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())


def antenna_keepout(board):
    mcu = board.FindFootprintByReference('MCU1').GetPosition()
    x0, y0, x1, y1 = (pcbnew.FromMM(v) for v in ANTENNA)
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetZoneName('antena')
    layers = pcbnew.LSET()
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        layers.AddLayer(layer)
    z.SetLayerSet(layers)
    z.SetDoNotAllowZoneFills(True)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    o = z.Outline()
    o.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        o.Append(mcu.x + x, mcu.y + y)
    board.Add(z)


def java():
    # o Freerouting 2.5 precisa do Java 25+; preferir o Temurin ao java do PATH
    found = next(iter(sorted(glob.glob(r'C:\Program Files\Eclipse Adoptium\jre-2[5-9]*\bin\java.exe'))), None)
    found = found or shutil.which('java')
    if not found:
        sys.exit('java não encontrado')
    return found


def add_parts(board):
    # conector da bateria (furos passantes: serve nas duas faces da placa reversível)
    mcu = board.FindFootprintByReference('MCU1').GetPosition()
    xx, xy = pcbnew.ToMM(mcu.x), pcbnew.ToMM(mcu.y)
    j1 = add_footprint(board, 'Connector_JST', 'JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical', 'J1',
                       (xx + XH_PIN1[0], xy + XH_PIN1[1]),
                       {'1': 'BAT', '2': 'BAT-'})
    j1.SetOrientationDegrees(90)
    # furo não metalizado para passar os fios da bateria (que fica por baixo da placa)
    add_footprint(board, 'MountingHole', 'MountingHole_3.2mm_M3', 'H1', (xx + HOLE[0], xy + HOLE[1]))
    # botão de reset (SMD): uma cópia em cada face, solda-se só a da face de cima. As cópias
    # precisam de referências diferentes: o Specctra identifica os componentes pela referência.
    for flip in (False, True):
        sw = add_footprint(board, 'Button_Switch_SMD', 'SW_SPST_B3U-1000P', 'RST2' if flip else 'RST1',
                           (xx + RESET[0], xy + RESET[1]), {'1': 'RST', '2': 'GND'})
        sw.SetOrientationDegrees(90)
        if flip:
            sw.Flip(sw.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)


def main(jar):
    os.makedirs(BUILD, exist_ok=True)
    board = pcbnew.LoadBoard(PCB)
    set_rules(board)
    add_parts(board)
    antenna_keepout(board)
    pcbnew.SaveBoard(PCB, board)

    # ---- autorouting
    dsn, ses = os.path.join(BUILD, 'corne-pg1316s.dsn'), os.path.join(BUILD, 'corne-pg1316s.ses')
    if not pcbnew.ExportSpecctraDSN(board, dsn):
        sys.exit('falha a exportar o DSN')
    subprocess.run([java(), '-jar', jar, '-de', dsn, '-do', ses, '-mp', '100',
                    '--gui.enabled=false'], check=True)
    board = pcbnew.LoadBoard(PCB)
    if not pcbnew.ImportSpecctraSES(board, ses):
        sys.exit('falha a importar o SES')
    # o Freerouting às vezes deixa troços minúsculos com 0,125 mm, abaixo do mínimo
    min_w = board.GetDesignSettings().m_TrackMinWidth
    for t in board.GetTracks():
        if t.GetClass() == 'PCB_TRACK' and t.GetWidth() < min_w:
            t.SetWidth(min_w)
    gnd_zones(board)
    pcbnew.SaveBoard(PCB, board)
    project_rules()
    finish()


def run_drc():
    report = os.path.join(BUILD, 'drc.json')
    subprocess.run([CLI, 'pcb', 'drc', '--format', 'json', '--units', 'mm',
                    '--all-track-errors', '-o', report, PCB], check=False)
    return json.load(open(report, encoding='utf8'))


def fix_starved(drc):
    """Pads de GND com um só braço térmico (pistas à volta): ligação cheia ao plano."""
    ids = {i['uuid'] for v in drc['violations'] if v['type'] == 'starved_thermal' for i in v['items']}
    if not ids:
        return drc
    board = pcbnew.LoadBoard(PCB)
    for pad in board.GetPads():
        if pad.m_Uuid.AsString() in ids:
            pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
            print('ligação cheia ao GND:', pad.GetParentFootprint().GetReference(), pad.GetNumber())
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(PCB, board)
    project_rules()
    return run_drc()


def finish():
    """DRC e ficheiros de fabrico da placa já roteada."""
    print_drc(fix_starved(run_drc()))

    # ---- gerbers + furação
    gdir = os.path.join(BUILD, 'gerbers')
    shutil.rmtree(gdir, ignore_errors=True)
    os.makedirs(gdir)
    layers = 'F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts'
    subprocess.run([CLI, 'pcb', 'export', 'gerbers', '--layers', layers, '--no-protel-ext', '-o', gdir + os.sep, PCB],
                   check=True)
    subprocess.run([CLI, 'pcb', 'export', 'drill', '--format', 'excellon', '--excellon-separate-th',
                    '--generate-map', '--map-format', 'gerberx2', '-o', gdir + os.sep, PCB], check=True)
    with zipfile.ZipFile(os.path.join(HERE, 'corne-pg1316s-gerbers.zip'), 'w', zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(gdir)):
            z.write(os.path.join(gdir, f), f)
    print('gerbers:', ', '.join(sorted(os.listdir(gdir))))


def print_drc(drc):
    from collections import Counter
    for key in ('violations', 'unconnected_items', 'schematic_parity'):
        items = drc.get(key, [])
        c = Counter((v['severity'], v['type']) for v in items)
        print(f'{key}: {len(items)}')
        for (sev, typ), n in c.most_common():
            print(f'   {sev:8} {typ:32} {n}')


if __name__ == '__main__':
    if sys.argv[1] == '--acabar':  # a placa já está roteada: só DRC e gerbers
        finish()
    else:
        main(sys.argv[1])
