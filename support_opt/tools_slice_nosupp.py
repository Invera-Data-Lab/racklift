import sys, os, json, subprocess, tempfile, trimesh
sys.path.insert(0, "/Users/kenura/projects/racklift5"); sys.path.insert(0, "/Users/kenura/projects/racklift5/support_opt")
import optimize_parts as op
def slice_plain(stl):
    w=tempfile.mkdtemp(prefix="orca_ns_"); d=os.path.join(w,"dd"); os.makedirs(os.path.join(d,"system"))
    mj=os.path.join(w,"m.json"); pj=os.path.join(w,"p.json")
    json.dump({"type":"machine","name":"Ender6","from":"User","version":"2.5.1","printable_area":["0x0","250x0","250x250","0x250"],"printable_height":"400","use_relative_e_distances":"0"},open(mj,"w"))
    json.dump({"type":"process","name":"Ender6_020","from":"User","version":"2.5.1","enable_support":"0","layer_height":"0.2","sparse_infill_density":"25%","wall_loops":"3","elefant_foot_compensation":"0.15","brim_type":"auto_brim","brim_width":"6","thick_bridges":"0"},open(pj,"w"))
    r=subprocess.run([op.ORCA_BIN,"--datadir",d,"--slice","0","--export-statistics","--outputdir",w,"--load-settings",f"{mj};{pj}",stl],cwd=w,capture_output=True,text=True)
    if r.returncode: raise RuntimeError(r.stderr or r.stdout)
    s=json.load(open(os.path.join(w,"plate_1.statistics.json")))["summary"]; f=s["filaments"][0]
    import shutil; shutil.rmtree(w,ignore_errors=True)
    return {"total_g":round(float(f["weight"]),2),"time_s":round(float(s["time"]),1)}
part=sys.argv[1]; sup=sys.argv[2]; comb=sys.argv[3]
trimesh.util.concatenate([trimesh.load(part,force="mesh"),trimesh.load(sup,force="mesh")]).export(comb)
a=slice_plain(part); b=slice_plain(comb)
print(json.dumps({"part_only_no_supports":a,"part_plus_tear_supports":b,"tear_support_g":round(b["total_g"]-a["total_g"],2)}))
