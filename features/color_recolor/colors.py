"""sRGB (D65), HSV degrees/percent, CIE Lab and CIE76. No ICC inference."""
import colorsys,math,re

NAMES={'black':(0,0,0),'white':(255,255,255),'gray':(128,128,128),'red':(220,30,30),'orange':(255,140,0),'yellow':(255,230,0),'green':(0,128,0),'cyan':(0,200,200),'blue':(30,70,220),'navy blue':(0,0,128),'purple':(128,0,128),'pink':(255,160,190),'brown':(120,70,30),'beige':(220,205,170),'gold':(212,175,55)}

def rgb(value):
    if isinstance(value,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',value):return [int(value[i:i+2],16) for i in (1,3,5)]
    if isinstance(value,(list,tuple)) and len(value)==3 and all(type(v) is int and 0<=v<=255 for v in value):return list(value)
    raise ValueError('Use #RRGGBB or three integer RGB channels (0–255)')

def color(value):
    v=rgb(value);c=[x/255 for x in v];h,s,b=colorsys.rgb_to_hsv(*c)
    r,g,bl=[x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in c]
    xyz=[(.4124564*r+.3575761*g+.1804375*bl)/.95047,.2126729*r+.7151522*g+.0721750*bl,(.0193339*r+.1191920*g+.9503041*bl)/1.08883]
    f=[x**(1/3) if x>(6/29)**3 else x/(3*(6/29)**2)+4/29 for x in xyz]
    lab=[116*f[1]-16,500*(f[0]-f[1]),200*(f[1]-f[2])]
    name=min(NAMES,key=lambda k:sum((a-b)**2 for a,b in zip(v,NAMES[k])))
    if s<.08:name='black' if b<.1 else 'dark gray' if b<.35 else 'gray' if b<.7 else 'light gray' if b<.94 else 'white'
    return dict(rgb=v,hex='#'+''.join(f'{x:02X}' for x in v),hsv=[round(h*360,6),round(s*100,6),round(b*100,6)],lab=[round(x,6) for x in lab],name=name)

def compare(source,target,config):
    a=color(source);b=color(target);lab=[y-x for x,y in zip(a['lab'],b['lab'])];de=math.sqrt(sum(x*x for x in lab));h=(b['hsv'][0]-a['hsv'][0]+180)%360-180
    return dict(source=a,target=b,delta_e=round(de,6),difference='SMALL' if de<config['delta_e_small'] else 'MODERATE' if de<config['delta_e_large'] else 'LARGE',hue_shift=round(h,6),hue_defined=bool(a['hsv'][1] and b['hsv'][1]),saturation_delta=round(b['hsv'][1]-a['hsv'][1],6),value_delta=round(b['hsv'][2]-a['hsv'][2],6),lab_delta=[round(x,6) for x in lab],lightness_delta=round(lab[0],6))
