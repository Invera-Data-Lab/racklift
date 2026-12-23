"""Electrical rule check without a schematic: pin types from KiCad's symbols, connections from the board (KiCad Python).
Use: erc_test.py <board.kicad_pcb>. Checks: outputs tied together, power pins and inputs nobody drives, single-pin nets, open inputs."""
import re, sys, glob, collections
import pcbnew
D = '/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols'
WANT = {'U_ESP': 'ESP32-WROOM-32E', 'U_TMC': 'TMC2209-LA', 'U_M1': 'DRV8871DDA', 'U_M2': 'DRV8871DDA', 'U_5V': 'TPS54302', 'U_6V': 'XL4015', 'U_PCA': 'PCA9685PW',
        'U_MCP': 'MCP23017x-x-SS', 'U_HX': 'HX711', 'U_USB': 'CH340C', 'U_ESD': 'USBLC6-2SC6', 'U_LDO': 'AP2112K-3.3'}
DRIVEN = {'VBAT': 'battery through Q_REV', 'GND': 'battery', '+5V': 'TPS54302 through L1', '+6V': 'XL4015 through L2', 'V5_LOGIC': 'D_USB / D_5V', '+3V3_LC': '+3V3 through RF1', 'USB_VBUS': 'USB'}
sym = {}
for f in glob.glob(D + '/**/*.kicad_sym', recursive=True):
    t = open(f).read()
    for n in set(WANT.values()) - set(sym):
        i = t.find('\n\t(symbol "%s"' % n)
        if i < 0: continue
        j = t.find('\n\t(symbol "', i + 5); x = t[i:j if j > 0 else None]; e = re.search(r'\(extends "([^"]+)"', x)
        if e: i = t.find('\n\t(symbol "%s"' % e.group(1)); j = t.find('\n\t(symbol "', i + 5); x = t[i:j if j > 0 else None]
        sym[n] = {m.group(3): (m.group(1), m.group(2)) for m in re.finditer(r'\(pin (\w+) \w+[\s\S]*?\(name "([^"]*)"[\s\S]*?\(number "([^"]*)"', x)}
b = pcbnew.LoadBoard(sys.argv[1]); nets = collections.defaultdict(dict); opens = []; unknown = []
for f in b.GetFootprints():
    r = f.GetReference()
    for p in f.Pads():
        k = p.GetNumber()
        if not k: continue
        ty, nm = sym.get(WANT.get(r), {}).get(k, ('passive', '') if r not in WANT else ('?', ''))
        if ty == '?': unknown.append(f'{r}.{k}')
        if p.GetNetname() and not p.GetNetname().startswith('unconnected'): nets[p.GetNetname()][f'{r}.{k}'] = (ty, nm)
        elif r in WANT and ty not in ('no_connect', 'passive'): opens.append(f'{r}.{k} {nm} [{ty}]')
print('nets', len(nets), 'chips', len(sym), '| pins with no symbol data:', sorted(set(unknown)))
bad = 0
for n, ps in sorted(nets.items()):
    T = lambda *a: [f'{q} {v[1]}' for q, v in ps.items() if v[0] in a]
    if len({q.split('.')[0] for q in ps}) < 2: bad += 1; print('SINGLE PART ON NET', n, list(ps))
    if len({q.split('.')[0] for q in T('output', 'power_out')}) > 1: bad += 1; print('OUTPUTS TIED', n, T('output', 'power_out'))
    if T('power_in') and not T('power_out') and n not in DRIVEN: bad += 1; print('POWER PIN NOT DRIVEN', n, T('power_in'))
    if T('input') and not T('output', 'bidirectional', 'tri_state', 'open_collector', 'power_out') and not [q for q in ps if q.split('.')[0] not in WANT] and n not in DRIVEN: bad += 1; print('INPUT NOT DRIVEN', n, T('input'))
print('rule violations:', bad); print('open chip pins to review:', opens)
