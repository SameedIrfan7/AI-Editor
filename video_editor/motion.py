"""Local 30 fps motion presets shared by dashboard previews and the renderer."""

from functools import lru_cache
from math import cos, exp, pi, sin
import subprocess

from .media import LOCAL, run

NAMES = ('Switch on', 'Platform roll', 'Screen bloom', 'Tagline build', 'Panel rack',
         'Platform reveal', 'Drop into place', 'Scroll select', 'Logo glint', 'Sweep & reveal',
         'Screen stack', 'Aura pill', 'Focus sweep', 'Paper feed', 'Deck flip')
TEXT = ('Tagline build', 'Aura pill', 'Scroll select')
MINT = '#87ffdb'
DARK = '#08151e'


def validate_effects(plan):
    effects = plan.get('motion_effects', [])
    if not isinstance(effects, list) or len(effects) > 60:
        raise ValueError('Use up to 60 motion clips.')
    end = 0
    for item in effects:
        if (not isinstance(item, dict) or set(item) != {'name', 'at', 'length', 'text'}
                or item['name'] not in NAMES or type(item['at']) is not int
                or type(item['length']) is not int or not 15 <= item['length'] <= 150
                or not isinstance(item['text'], str) or len(item['text']) > 60
                or not all(c.isprintable() for c in item['text'])):
            raise ValueError('Choose a motion preset, 15–150 frames, and up to 60 printable characters.')
        if item['name'] in TEXT and not item['text'].strip():
            raise ValueError('Enter the words to animate.')
        if item['at'] < end:
            raise ValueError('Move the playhead outside the other motion clips or remove one first.')
        end = item['at'] + item['length']
        if end > plan['duration_frames']:
            raise ValueError('Move the playhead earlier or shorten the motion clip to fit.')
    if effects and min(plan['width'], plan['height']) < 64:
        raise ValueError('Motion effects require at least 64 pixels on each side.')


def ease(t):
    t = min(1., max(0., t))
    return t*t*(3-2*t)


@lru_cache(maxsize=100)
def font(size):
    from PIL import ImageFont
    for name in ('/usr/share/fonts/truetype/lato/Lato-Black.ttf', 'DejaVuSans-Bold.ttf'):
        try:
            return ImageFont.truetype(name, max(1, size))
        except OSError:
            continue
    return ImageFont.load_default(size=max(1, size))


def picture(src, effect, t):
    from PIL import Image, ImageDraw, ImageFilter, ImageChops
    name, text = effect['name'], effect['text'].strip()
    w, h = src.size
    d = min(w, h)
    cx, cy = w//2, h//2
    unit = max(1, round(d*.005))
    enter = ease(t/.68)
    exit_ = ease((t-.73)/.27)
    hold = ease(t/.14)*(1-exit_)

    def blur(img, radius):
        return img.filter(ImageFilter.GaussianBlur(radius*d))

    def matte():
        return Image.blend(blur(src, .055), Image.new('RGB', src.size, DARK), .76)

    def card(out, size, x=0, y=0, image=None, radius=.034):
        a, b = max(2, round(w*size)), max(2, round(h*size))
        pos = (round(cx+x-a/2), round(cy+y-b/2))
        mask = Image.new('L', (a,b))
        r = round(d*radius)
        ImageDraw.Draw(mask).rounded_rectangle((0,0,a-1,b-1), r, fill=255)
        face = (image if image is not None else src).resize((a,b), Image.Resampling.LANCZOS)
        if r:
            ImageDraw.Draw(face).rounded_rectangle((0,0,a-1,b-1), r, outline='#bfd9db', width=unit)
        out.paste(face, pos, mask)

    def glow(mask, color=MINT, radius=.04):
        return Image.composite(Image.new('RGB', src.size, color), Image.new('RGB', src.size),
                               blur(mask, radius))

    def stripe(x, width):
        m = Image.new('L', src.size)
        ImageDraw.Draw(m).polygon([(x,0),(x+width,0),(x+width-w*.2,h),(x-w*.2,h)],255)
        return blur(m, .018)

    def label_mask(label, y=cy):
        f = font(round(d*.115))
        if f.getlength(label) > w*.76:
            f = font(round(d*.115*w*.76/f.getlength(label)))
        m = Image.new('L', src.size)
        ImageDraw.Draw(m).text((cx,y), label, fill=255, font=f, anchor='mm')
        return m, f

    if name == 'Switch on':
        out = Image.new('RGB',src.size,'#05090b')
        a, b = max(2,round(w*ease(t/.28))), max(2,round(h*ease((t-.18)/.52)))
        out.paste(src.resize((a,b)), ((w-a)//2,(h-b)//2))
        m = Image.new('L',src.size)
        ImageDraw.Draw(m).rectangle(((w-a)//2,(h-b)//2,(w+a)//2,(h+b)//2),
                                    fill=round(240*(1-ease((t-.2)/.32))))
        return ImageChops.screen(ImageChops.screen(out,glow(m)),Image.merge('RGB',(m,m,m)))
    if name == 'Screen bloom':
        bright = src.point([max(0, (i-120)*1.8) for i in range(256)]*3)
        lights = ImageChops.screen(blur(bright,.045),blur(bright,.012))
        return Image.blend(src,ImageChops.screen(blur(src,.009),lights),sin(pi*t)**2)
    if name == 'Panel rack':
        out = matte()
        for i in range(5):
            l, r = round(i*w/5), round((i+1)*w/5)
            phase = ease((t-i*.075)/.54)
            y = round((1-phase)*h*(1 if i%2 else -1))
            out.paste(src.crop((l,0,r,h)),(l,y))
        return out
    if name == 'Sweep & reveal':
        x = round(w*(-.1+1.45*ease(t/.86)))
        m = Image.new('L',src.size)
        ImageDraw.Draw(m).polygon([(0,0),(x,0),(x-.2*w,h),(0,h)],255)
        out = Image.composite(src,matte(),m)
        return ImageChops.screen(out,glow(stripe(x,.04*w),radius=.014))
    if name == 'Focus sweep':
        x = int(w*(-.4+1.8*ease(t)))
        mask = Image.new('L',src.size)
        ImageDraw.Draw(mask).rectangle((x-w*.21,0,x+w*.21,h),255)
        out = Image.composite(src,blur(src,.028),blur(mask,.09))
        return Image.blend(out, src, exit_)
    if name in ('Tagline build','Scroll select','Aura pill','Logo glint'):
        if name == 'Logo glint':
            m = stripe(w*(-.25+1.65*ease((t-.12)/.72)), w*.11)
            if not text:
                # Restrict the passing highlight to the brighter parts of a supplied logo shot.
                m = ImageChops.multiply(m,src.convert('L'))
                return ImageChops.screen(src,glow(m,'#fffadc',.009))
            logo,_ = label_mask(text)
            out = matte()
            out.paste('#85b7bb',(0,0,w,h),logo)
            gleam = ImageChops.multiply(logo,m)
            out.paste('white',(0,0,w,h),gleam)
            return Image.blend(src, ImageChops.screen(out,glow(gleam,'#ffffff',.012)),hold)
        out = matte()
        if name == 'Tagline build':
            words = text.split()
            if len(words)==1:
                words = list(words[0])
                gap = ''
            else:
                gap = ' '
            label = gap.join(words)
            _, f = label_mask(label)
            x = (w-f.getlength(label))/2
            for i,word in enumerate(words):
                p = ease((t-i*.39/max(1,len(words)-1))/.22)
                layer = Image.new('L',src.size)
                ImageDraw.Draw(layer).text((x,cy+(1-p)*d*.095),word,font=f,anchor='lm',fill=round(255*p))
                out.paste(MINT if i==len(words)-1 else 'white',(0,0,w,h),layer)
                x += f.getlength(word+gap)
        elif name == 'Scroll select':
            # Scroll a vertical deck of live screen thumbnails behind the selected title.
            for i in range(-2,4):
                offset = (i-2*(1-enter))*.57*h
                if abs(offset) < h*.83:
                    card(out,.51, y=offset, image=Image.blend(src,matte(),min(.8,abs(offset)/h*2)))
            m, _ = label_mask(text)
            out = Image.blend(out, Image.new('RGB', src.size,DARK),.35)
            out.paste('white',(0,0,w,h),m)
            ImageDraw.Draw(out).rounded_rectangle((w*.235,h*.235,w*.765,h*.765),d*.04,outline=MINT,width=2*unit)
        else:
            m,f = label_mask(text)
            half = (f.getlength(text)*.5 + .067*d)*ease(t/.24)
            pill = Image.new('L',src.size)
            ImageDraw.Draw(pill).rounded_rectangle((cx-half,cy-.106*d,cx+half,cy+.106*d),d*.106,fill=255)
            out = ImageChops.screen(out,glow(pill,radius=.06+.02*sin(2*pi*t)))
            out.paste(MINT,(0,0,w,h),pill)
            out.paste(DARK,(0,0,w,h),ImageChops.multiply(pill,m))
        return Image.blend(src,out,hold)
    out = matte()
    if name == 'Drop into place':
        y = -h*(1-ease(t/.4))
        if t>.4:
            y = -h*.16*abs(sin((t-.4)*pi*5))*exp(-7*(t-.4))
        card(out,.84+.16*exit_,y=y,radius=.035*(1-exit_))
    elif name == 'Platform reveal':
        shadow = Image.new('L',src.size)
        a = w*.43*ease(t/.29)
        ImageDraw.Draw(shadow).ellipse((cx-a,h*.825,cx+a,h*.93),fill=195)
        out = ImageChops.screen(out,glow(shadow,radius=.025))
        top = int(h*.85)
        stage = out.copy()
        card(stage,.72,y=h*.72*(1-ease((t-.1)/.55)),radius=.024)
        out.paste(stage.crop((0,0,w,top)))
    elif name == 'Platform roll':
        angle = (1-enter)*pi/2
        for side in (-pi/2,0):
            depth = cos(angle+side)
            if depth <= 0:
                continue
            b = max(1,round(h*.8*depth))
            a = round(w*.8)
            y = round(cy+sin(angle+side)*h*.40-b/2)
            face = Image.blend(Image.new('RGB',(a,b),DARK),src.resize((a,b)),depth)
            out.paste(face,((w-a)//2,y))
            ImageDraw.Draw(out).line(((w-a)//2,y+b,(w+a)//2,y+b),MINT,width=unit*2)
    elif name == 'Screen stack':
        for i in range(3):
            p = ease((t-i*.105)/.39)
            offset = (i-1)*d*.064
            face = Image.blend(src,Image.new('RGB',src.size,DARK),.24*(2-i))
            card(out,.70+i*.036,x=offset,y=offset+(1-p)*h,image=face)
    elif name == 'Paper feed':
        a,b = round(w*.72),round(h*.72)
        sheet = Image.new('RGB',(a,b),'#fffaf0')
        border=max(2,round(d*.03))
        sheet.paste(src.resize((a-2*border,b-3*border)),(border,border))
        y = round(h*.09-b*(1-ease(t/.7)))
        out.paste(sheet,((w-a)//2,y))
        out.paste(matte().crop((0,0,w,int(h*.08))))
        ImageDraw.Draw(out).line((w*.1,h*.08,w*.9,h*.08), '#e2ddce',width=2*unit)
    elif name == 'Deck flip':
        card(out,.71,x=.038*d,y=.038*d,image=blur(src,.022))
        angle = pi*(1-enter)
        a,b = max(2,round(w*.78*abs(cos(angle)))),round(h*.78)
        face = src.resize((a,b)) if angle<pi/2 else Image.new('RGB',(a,b),'#345a60')
        shear = sin(2*angle)*.12
        # Project vertical strips with near and far edges at different heights.
        for x in range(0,a,max(1,a//96)):
            r = min(a,x+max(1,a//96))
            height = max(1,round(b*(1+shear*(2*x/a-1))))
            out.paste(face.crop((x,0,r,b)).resize((r-x,height)),((w-a)//2+x,(h-height)//2))
    else:
        raise ValueError('Unknown motion preset.')
    return Image.blend(out,src,exit_)


def frames(path, effect, size, stride=1):
    from PIL import Image
    w,h = size
    total = effect['length']
    args = ['ffmpeg','-v','error','-nostdin','-ss',f"{effect['at']/30:.9f}",*LOCAL,'-i',str(path),
            '-an','-vf',f'scale={w}:{h}', '-frames:v',str(total),'-pix_fmt','rgb24',
            '-threads','1','-f','rawvideo','pipe:1']
    with subprocess.Popen(args, stdout=subprocess.PIPE) as proc:
        try:
            for i in range(total):
                data = proc.stdout.read(w*h*3)
                if len(data) != w*h*3:
                    raise ValueError('Motion clip exceeds the available preview frames.')
                if i % stride == 0 or i == total-1:
                    yield picture(Image.frombytes('RGB',size,data),effect,i/(total-1))
        finally:
            proc.stdout.close()
        if proc.wait():
            raise ValueError('Could not decode motion source.')


def sample(path, effect, plan, destination):
    ratio = min(1,400/max(plan['width'],plan['height']))
    size = tuple(round(plan[key]*ratio) for key in ('width','height'))
    images = list(frames(path, effect, size, 2))
    images[0].save(destination, format='WEBP', save_all=True, append_images=images[1:],
                   duration=67, loop=0, quality=77, method=2)


def composite(plan, directory, subtitles):
    """Create a silent, relinkable clip for each preset, then copy the program audio."""
    from .render import ENCODE
    preview = directory / 'preview.mp4'
    destination = directory / 'motion'
    destination.mkdir()
    size = (plan['width'],plan['height'])
    # Mixed-source color metadata can change at cuts. Reinitializing the graph
    # would reset overlay's frame counter and displace subsequent effects.
    args = ['ffmpeg','-v','error','-nostdin','-filter_complex_threads','2','-reinit_filter','0',*LOCAL,'-i',str(preview)]
    filters = ['[0:v]settb=1/30[v0]']
    for i, item in enumerate(plan['motion_effects'],1):
        path = destination / f'{i:03d}.mp4'
        encoder = ['ffmpeg','-v','error','-nostdin','-f','rawvideo','-pix_fmt','rgb24',
                   '-video_size',f'{size[0]}x{size[1]}','-framerate','30','-i','pipe:0',
                   '-an',*ENCODE,'-pix_fmt','yuv420p',str(path)]
        with subprocess.Popen(encoder, stdin=subprocess.PIPE) as proc:
            for image in frames(preview,item,size):
                proc.stdin.write(image.tobytes())
            proc.stdin.close()
            if proc.wait():
                raise ValueError('Could not encode motion clip.')
        at = item['at']
        args.extend([*LOCAL,'-i',str(path)])
        filters.append(f'[{i}:v]settb=1/30,setpts=N+{at}[fx{i}]')
        filters.append(f"[v{i-1}][fx{i}]overlay=eof_action=pass:repeatlast=0:"
                       f"enable='between(n,{at},{at+item['length']-1})'[v{i}]")
    last = f"[v{len(plan['motion_effects'])}]"
    if subtitles:
        filters.append(f'{last}{subtitles}[sub]')
        last = '[sub]'
    result = directory / 'composite.mp4'
    run([*args,'-filter_complex',';'.join(filters),'-map',last,'-map','0:a:0',*ENCODE,
         '-c:a','copy','-movflags','+faststart',str(result)],cwd=directory)
    result.replace(preview)
