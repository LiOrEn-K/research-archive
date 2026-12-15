"""Twin-offset reversible surface comparator, millimetres; print as exported.
FDM PLA, 0.4-mm nozzle, 0.20-mm layers. All pockets open upward.
External interfaces (not in the bundled labware standards): RECA 00566 30,
DIN 933 M6x30 full-thread AF10 h4; Berger Tools ISO4032 M6 AF10 h5.2.
The 1-mm pitch is a property of the purchased pair, not a printed thread.
Versions: 0=coupon 1=body 2=wheel 3=return fork.
"""
from build123d import *
from math import sqrt
# ---- INTERFACE: check actual stock ----
nominal_af_mm=10.0
shaft_d_mm=6.0
pitch_mm=1.0
bolt_length_mm=30.0
nut_h_mm=5.2
head_h_mm=4.0
# ---- DESIGN ----
part_code=1
af_clear_mm=0.50
shaft_clear_mm=1.0
pocket_extra_mm=0.60
u_mm=85.0
v_mm=121.0
d_a_mm=66.0
d_b_mm=77.0
d_test_mm=16.0
twin_half_mm=15.0
foot_h_mm=8.0
foot_base_r_mm=4.2
foot_tip_r_mm=1.5
rear_mm=132.0
nose_mm=24.0
body_w_mm=46.0
body_t_mm=14.0
aim_rib_l_mm=7.2
aim_rib_w_mm=7.0
aim_rib_h_mm=4.0
aim_gap_mm=1.6
sight_y_mm=16.6
finger_d_mm=6.0
index_inset_mm=5.5
wheel_r_mm=18.0
wheel_floor_mm=2.4
tick_count=20
tick_w_mm=1.2
short_tick_mm=2.3
major_tick_mm=4.6
quarter=5
fork_height_mm=11.0
fork_open_mm=9.0
fork_outer_mm=22.0
fork_length_mm=46.0
fork_depth_mm=23.0
sample_w_mm=19.0
sample_dx_mm=17.0
sample_t_mm=7.6
sample_delta_mm=0.20
sample_end_mm=10.0
sample_mark_mm=2.0
bed_max_mm=160.0
eps_mm=0.08
gauge_shaft_mm=6.3
gauge_foot_mm=2.6
gauge_side_mm=1.0
gauge_fork_mm=8.5
seat_offset_mm=4.35
hub_mark_mm=2.0
hub_mark_r_mm=10.2
turn_deg=360.0
# No database standard here describes these commercial M6 interfaces.
def interfaces():return []
def feet():return [(-u_mm,twin_half_mm),(-u_mm,-twin_half_mm),(-v_mm,0)]
def aim():return [d_a_mm,d_b_mm,d_test_mm]
def wheel_height():return wheel_floor_mm+head_h_mm+pocket_extra_mm
def pads():return [(-sample_dx_mm,-sample_delta_mm),(0,0),(sample_dx_mm,sample_delta_mm)]
def hex_bore(x,height,depth,extra=0):
    with Locations((x,0,-eps_mm)):
        Cylinder((shaft_d_mm+shaft_clear_mm)/2,height+2*eps_mm,align=(Align.CENTER,Align.CENTER,Align.MIN),mode=Mode.SUBTRACT)
    with BuildSketch(Plane.XY.offset(height-depth)) as sk:
        with Locations((x,0)):
            RegularPolygon((nominal_af_mm+af_clear_mm+extra)/sqrt(3),6)
    extrude(sk.sketch,amount=depth+eps_mm,mode=Mode.SUBTRACT)
def slab(x,y,l,w,h,z=0,cut=False):
    with Locations((x,y,z+h/2)):
        Box(l,w,h,mode=Mode.SUBTRACT if cut else Mode.ADD)
def build()->Part:
    with BuildPart() as job:
        if part_code==1:
            if abs(u_mm*v_mm-d_a_mm**2-d_b_mm**2)>1e-5:raise ValueError('u*v must equal dA²+dB²')
            if not (v_mm>u_mm>max(aim())+foot_base_r_mm):raise ValueError('invalid foot spacing')
            slab((nose_mm-rear_mm)/2,0,rear_mm+nose_mm,body_w_mm,body_t_mm)
            for x,y in feet():
                with Locations((x,y,body_t_mm)):
                    Cone(foot_base_r_mm,foot_tip_r_mm,foot_h_mm,align=(Align.CENTER,Align.CENTER,Align.MIN))
            for dist in aim():
                for sg in (-1,1):
                    slab(-dist,sg*(body_w_mm-aim_rib_w_mm)/2,aim_rib_l_mm,aim_rib_w_mm,aim_rib_h_mm,body_t_mm)
                    cut_length=body_w_mm/2-sight_y_mm+eps_mm
                    slab(-dist,sg*(sight_y_mm+cut_length/2),aim_gap_mm,cut_length,body_t_mm+aim_rib_h_mm+2*eps_mm,-eps_mm,True)
            with Locations((-(u_mm+v_mm)/2,0,-eps_mm)):
                Cylinder(finger_d_mm/2,body_t_mm+2*eps_mm,align=(Align.CENTER,Align.CENTER,Align.MIN),mode=Mode.SUBTRACT)
            slab(nose_mm-index_inset_mm/2,0,index_inset_mm+eps_mm,aim_gap_mm,body_t_mm+2*eps_mm,-eps_mm,True)
            hex_bore(0,body_t_mm,nut_h_mm+pocket_extra_mm)
        elif part_code==2:
            h=wheel_height()
            Cylinder(wheel_r_mm,h,align=(Align.CENTER,Align.CENTER,Align.MIN))
            hex_bore(0,h,head_h_mm+pocket_extra_mm)
            for k in range(tick_count):
                length=major_tick_mm if k%quarter==0 else short_tick_mm
                with Locations(Rot(0,0,k*turn_deg/tick_count)*Pos(wheel_r_mm-length/2,0,h/2)):
                    Box(length+eps_mm,tick_w_mm,h+2*eps_mm,mode=Mode.SUBTRACT)
            with Locations((hub_mark_r_mm,0,-eps_mm)):
                Cylinder(hub_mark_mm/2,h+2*eps_mm,align=(Align.CENTER,Align.CENTER,Align.MIN),mode=Mode.SUBTRACT)
        elif part_code==3:
            slab(fork_length_mm/2,0,fork_length_mm,fork_outer_mm,fork_height_mm)
            slab(fork_depth_mm/2,0,fork_depth_mm+eps_mm,fork_open_mm,fork_height_mm+2*eps_mm,-eps_mm,True)
        elif part_code==0:
            slab(0,0,2*(sample_dx_mm+sample_end_mm),sample_w_mm,sample_t_mm)
            for x,delta in pads():hex_bore(x,sample_t_mm,nut_h_mm+pocket_extra_mm,delta)
            slab(-sample_dx_mm-sample_end_mm+sample_mark_mm/2,0,sample_mark_mm+eps_mm,sample_mark_mm,sample_t_mm+2*eps_mm,-eps_mm,True)
        else:raise ValueError(part_code)
    return job.part
def checks():
    g=[{'feature':'small FDM bed','bbox_max':{'max':bed_max_mm}}]
    if part_code==3:
        return g+[{'feature':'fork entrance','clear':{'box':(fork_depth_mm-1,gauge_fork_mm,fork_height_mm),'at':[(fork_depth_mm/2,0,fork_height_mm/2)]}},{'feature':'reset height','bbox_z':{'min':fork_height_mm-eps_mm,'max':fork_height_mm+eps_mm}}]
    points=[(x,0) for x,_ in pads()] if part_code==0 else [(0,0)]
    g.append({'feature':'clearance for M6','clear':{'cylinder':gauge_shaft_mm,'axis':'z','at':points}})
    ht={0:sample_t_mm,1:body_t_mm,2:wheel_height()}[part_code]
    dp=(head_h_mm if part_code==2 else nut_h_mm)+pocket_extra_mm
    g.append({'feature':'hex pocket core','clear':{'cylinder':nominal_af_mm,'axis':'z','at':points,'span':(ht-dp+eps_mm,ht+eps_mm)}})
    g.append({'feature':'pocket shoulders','material':{'box':(gauge_side_mm,gauge_side_mm,gauge_side_mm),'at':[(x+seat_offset_mm,y,(ht-dp)/2) for x,y in points]}})
    if part_code==1:
        g.append({'feature':'three foot tips','material':{'cylinder':gauge_foot_mm,'axis':'z','at':feet(),'span':(body_t_mm,body_t_mm+foot_h_mm-eps_mm)}})
        g.append({'feature':'paired sights','clear':{'box':(gauge_side_mm,gauge_side_mm,body_t_mm+aim_rib_h_mm),'at':[(-d,sg*(body_w_mm/2-2),(body_t_mm+aim_rib_h_mm)/2) for d in aim() for sg in (-1,1)]}})
    return g
if __name__=='__main__':
    from pathlib import Path
    out=Path(__file__).resolve().parent/'generated'
    out.mkdir(exist_ok=True)
    import os
    os.chdir(out)
    for part_code,name in enumerate(['00_fit','01_body','02_dial','03_fork']):
        p=build()
        assert p.is_valid and len(p.solids())==1
        export_step(p,name+'.step')
        assert export_stl(p,name+'.stl',tolerance=0.025,angular_tolerance=0.1)
        assert Path(name+'.stl').stat().st_size>84
        print(name,p.bounding_box().size)
