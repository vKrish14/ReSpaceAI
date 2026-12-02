import html

def svg_floorplan(placements,L,W,openings=(),clearance=.65,editable=False):
    scale=min(760/L,520/W); pad=48; width=L*scale; height=W*scale
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width+pad*2} {height+pad*2}" style="width:100%;height:auto;background:#f4f1ea;border-radius:16px">',f'<rect x="{pad}" y="{pad}" width="{width}" height="{height}" fill="#fffdf9" stroke="#38433c" stroke-width="5"/>']
    for o in openings:
        wall=o.get('wall','south'); off=float(o.get('offset',0)); span=float(o.get('width',0)); color='#657c6c' if o.get('kind')=='window' else '#bc8962'
        if wall in ('north','south'):
            x=pad+off*scale; y=pad+(0 if wall=='north' else height); parts.append(f'<line x1="{x}" y1="{y}" x2="{x+span*scale}" y2="{y}" stroke="{color}" stroke-width="8"/>')
        else:
            y=pad+off*scale; x=pad+(0 if wall=='west' else width); parts.append(f'<line x1="{x}" y1="{y}" x2="{x}" y2="{y+span*scale}" stroke="{color}" stroke-width="8"/>')
    colors=['#d9c7ac','#c4d0c0','#d7b8a8','#b9c5ce','#e1d7b9']
    for i,p in enumerate(placements):
        x=pad+p['x']*scale; y=pad+(W-p['y'])*scale; w=p['width']*scale; h=p['depth']*scale; label=html.escape(p['name'])
        gap=max(0,clearance*scale/2); parts.append(f'<g transform="translate({x:.1f},{y:.1f}) rotate({-p.get("rotation",0)})"><rect x="{-w/2-gap:.1f}" y="{-h/2-gap:.1f}" width="{w+gap*2:.1f}" height="{h+gap*2:.1f}" rx="9" fill="#8da18d" fill-opacity=".06" stroke="#91a18f" stroke-opacity=".68" stroke-width="1.4" stroke-dasharray="5 4"/><rect x="{-w/2:.1f}" y="{-h/2:.1f}" width="{w:.1f}" height="{h:.1f}" rx="7" fill="{colors[i%len(colors)]}" stroke="#59665d" stroke-width="2"/><text text-anchor="middle" dominant-baseline="middle" font-family="Arial" font-size="{min(15,max(9,scale*.2)):.1f}" fill="#27312b">{label}</text></g>')
    parts += [f'<text x="{pad+width/2}" y="{pad+height+32}" text-anchor="middle" font-family="Arial" font-size="15" fill="#59635c">{L:g} m</text>',f'<text x="14" y="{pad+height/2}" text-anchor="middle" transform="rotate(-90 14 {pad+height/2})" font-family="Arial" font-size="15" fill="#59635c">{W:g} m</text>','</svg>']
    return ''.join(parts)
