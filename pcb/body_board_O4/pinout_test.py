import re,os,sys,glob
import pcbnew
D='/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols'
b=pcbnew.LoadBoard(sys.argv[1]); fps={f.GetReference():f for f in b.GetFootprints()}
want={'U_ESP':['ESP32-WROOM-32E','ESP32-WROOM-32'],'U_TMC':['TMC2209-LA'],'U_M1':['DRV8871DDA'],'U_M2':['DRV8871DDA'],'U_5V':['TPS54302'],'U_6V':['XL4015'],'U_PCA':['PCA9685PW'],'U_MCP':['MCP23017_SS','MCP23017-E_SS','MCP23017x-x-SS','MCP23017'],'U_HX':['HX711'],'U_USB':['CH340C'],'U_ESD':['USBLC6-2SC6'],'U_LDO':['AP2112K-3.3'],'Q_REV':['AO4407A','AO4407','AO4435','Si4435DDY','IRF7404'],'Q1':['MMBT3904'],'Q2':['MMBT3904'],'D_E1':['BAT54S'],'J_USB':['USB_C_Receptacle_USB2.0_16P'],'D_ZREV':['BZT52Cxx','D_Zener'],'D2':['SS54','D_Schottky'],'D_PWR':['LED'],'D_TVS':['SMBJ18A','D_TVS']}
def blocks(t):
  out={}; i=0
  for m in re.finditer(r'\n\t\(symbol "([^"]+)"',t):
    s=m.start()+2; d=0; k=s; q=False
    while True:
      c=t[k]
      if c=='"' and t[k-1]!='\\': q=not q
      elif not q:
        if c=='(': d+=1
        elif c==')':
          d-=1
          if d==0: break
      k+=1
    out[m.group(1)]=t[s:k+1]
  return out
need={n for v in want.values() for n in v}; sym={}
files=glob.glob(D+'/**/*.kicad_sym',recursive=True)
for f in files:
  t=open(f).read()
  if any('"'+n+'"' in t for n in need):
    for n,x in blocks(t).items():
      if n in need: sym[n]=(x,f)
      e=re.search(r'\(extends "([^"]+)"',x)
    bl=None
    for n in need:
      if n in sym and sym[n][1]==f:
        e=re.search(r'\(extends "([^"]+)"',sym[n][0])
        if e: sym[n]=(blocks(t)[e.group(1)],f)
for r,ns in want.items():
  n=next((n for n in ns if n in sym),None)
  if not n: print('##',r,'NO SYMBOL',ns); continue
  pins={m.group(2):m.group(1) for m in re.finditer(r'\(pin [\s\S]*?\(name "([^"]*)"[\s\S]*?\(number "([^"]*)"',sym[n][0])}
  seen={}
  for p in fps[r].Pads():
    if p.GetNumber(): seen[p.GetNumber()]=p.GetNetname()
  print('##',r,n,os.path.basename(sym[n][1]),' | '.join(f"{k}:{pins.get(k,'??')}={v or '-'}" for k,v in sorted(seen.items(),key=lambda x:(len(x[0]),x[0]))),'| symbol pins not on board:',sorted(set(pins)-set(seen)))
