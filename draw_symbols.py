"""按器件尺寸和端子坐标绘制开源版示意图，无需厂商照片。"""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from appearance import builtins_catalog, WEB

ROOT = Path(__file__).resolve().parent
COLORS = {'白':'white','黑':'#242527','红':'#c81422','绿':'#107d2a',
          '黄':'#ffff13','蓝':'#30b2fe','橙':'#ff6801'}

def draw(item, face=False):
    field = 'faceImage' if face else 'image'
    name = item[field]
    x,y,w,h = item['faceCrop' if face else 'crop']
    side = 1500 if name.endswith('.jpg') else 600
    im = Image.new('RGB',(side,side),'white')
    pen = ImageDraw.Draw(im)
    ink = '#203444'
    if face:
        color = next((v for k,v in COLORS.items() if k in item['name']), '#808890')
        pen.ellipse((x,y,x+w,y+h),fill=color,outline=ink,width=w//12)
    else:
        pen.rounded_rectangle((x,y,x+w-1,y+h-1),18,fill=ink,outline='#8296a3',width=6)
        pen.rectangle((x+12,y+12,x+w-12,y+28),fill='#42bea9')
        label = ('ESCON 50/5' if name=='vcma-escon.png' else item['order'] or item['model']).encode('ascii','ignore').decode()
        font = ImageFont.load_default(size=max(12,min(64,int(w*1.25/max(1,len(label))))))
        pen.text((x+w/2,y+h*.5),label,fill='white',font=font,anchor='mm')
        pen.text((x+w/2,y+h*.62),'SCHEMATIC',fill='#86decd',font=ImageFont.load_default(size=28),anchor='mm')
        for fy, labels, xs in item['rows']:
            for i in range(len(labels)):
                fx = xs[i] if xs else (i+.5)/len(labels)
                r = min(22,w*.34/len(labels))
                pen.ellipse((x+w*fx-r,y+h*fy-r,x+w*fx+r,y+h*fy+r),fill='#f9ce75')
    im.save(WEB/'products'/name,quality=95)

if __name__=='__main__':
    extra=json.loads((ROOT/'recipes/servo-parts.json').read_text(encoding='utf8'))
    for item in [*builtins_catalog().values(),*extra.values()]:
        draw(item)
        if item.get('faceImage'):
            draw(item,True)
