"""Derive Inno Setup artwork from the actual ERP360 corporate logo."""
import argparse
import sys
from pathlib import Path

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--tools',type=Path,required=True)
    a=parser.parse_args()
    sys.path.insert(0,str(a.tools.resolve()))
    from PIL import Image,ImageOps
    logo=Image.open(a.source).convert('RGBA')
    def image(size,bg,margin):
        canvas=Image.new('RGBA',size,bg)
        fitted=ImageOps.contain(logo,(size[0]-2*margin,size[1]-2*margin),Image.Resampling.LANCZOS)
        canvas.alpha_composite(fitted,((size[0]-fitted.width)//2,(size[1]-fitted.height)//2))
        return canvas
    a.output.mkdir(parents=True,exist_ok=True)
    image((256,256),(255,255,255,255),12).save(a.output/'ERP360.ico',sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
    # Inno's standard wizard resources: 164x314 and 55x55.
    large=Image.new('RGB',(164,314),'#17243d')
    for y in range(314):
        t=y/313
        color=tuple(round(x*(1-t)+z*t) for x,z in zip((23,36,61),(77,68,171)))
        large.paste(color,(0,y,164,y+1))
    mark=image((142,142),(255,255,255,255),8).convert('RGB')
    large.paste(mark,(11,86))
    large.save(a.output/'wizard-large.bmp')
    image((55,55),(255,255,255,255),3).convert('RGB').save(a.output/'wizard-small.bmp')
    with Image.open(a.output/'ERP360.ico') as ico:
        if not {(16,16),(32,32),(256,256)}.issubset(ico.ico.sizes()):raise RuntimeError('ICO incompleto')
    for name,size in [('wizard-large.bmp',(164,314)),('wizard-small.bmp',(55,55))]:
        with Image.open(a.output/name) as bmp:
            if bmp.size!=size or bmp.mode!='RGB':raise RuntimeError('Bitmap inválido')

if __name__=='__main__':main()
