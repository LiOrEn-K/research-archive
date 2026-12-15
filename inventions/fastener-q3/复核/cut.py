from pathlib import Path
import re,sys,os,json,hashlib,subprocess,shutil
o=Path(__file__).resolve().parents[1]/'模型';b=o.parent/'记录';t=Path.cwd()/'工作'/'cut';t.mkdir(parents=True,exist_ok=True)
app=sys.argv[1]
src=sorted(o.rglob('*.stl'));src+=sorted((o.parent/'试打与排版').glob('*.stl'));assert len(src)==13
cfg="""bed_shape = 0x0,270x0,270x270,0x270
max_print_height = 270
layer_height = 0.2
first_layer_height = 0.2
nozzle_diameter = 0.4
filament_diameter = 1.75
perimeters = 4
bottom_solid_layers = 5
top_solid_layers = 5
fill_density = 25%
fill_pattern = grid
support_material = 0
skirts = 1
skirt_distance = 4
brim_width = 0
gcode_comments = 1
binary_gcode = 0
use_relative_e_distances = 1
gcode_flavor = marlin
layer_gcode = G92 E0
start_gcode =
end_gcode =
"""
(t/'audit.ini').write_text(cfg,encoding='ascii');(t/'src').mkdir(exist_ok=True);(t/'paths').mkdir(exist_ok=True)
def run(i,f):
 s=t/'src'/('%02d.stl'%i);s.write_bytes(f.read_bytes());out=t/'paths'/('%02d.gcode'%i)
 cmd=[str(app),'--datadir','profile','--load','audit.ini','--center','135,135','--export-gcode','--output',str(out.relative_to(t)),str(s.relative_to(t))]
 cp=subprocess.run(cmd,cwd=t,env=dict(os.environ,APPDATA=str(t/'profile'),LOCALAPPDATA=str(t/'profile')),capture_output=True)
 (t/('%02d.log'%i)).write_bytes(cp.stdout+b'\n'+cp.stderr)
 if cp.returncode!=0 or not out.exists():
  print((cp.stdout+cp.stderr).decode('utf-8','replace')[-750:]);raise ValueError(cp.returncode)
 dest=out.with_suffix('.internal.txt');os.replace(out,dest)
 return dict(index=i,file=f.relative_to(o.parent).as_posix(),sha256=hashlib.sha256(s.read_bytes()).hexdigest(),name=dest.name)
ls=[]
for i,f in enumerate(src,1):
 ls.append(run(i,f));print('OK',f.name,flush=True)
(b/'切片输入.json').write_text(json.dumps(ls,indent=2,ensure_ascii=False),encoding='utf8')


