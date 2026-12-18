"""Read high-resolution screen text and local logo artwork without executing either."""
import ctypes as c
import ctypes.util
import io
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from PIL import Image,ImageOps
from .media import LOCAL, IMAGES, run, digest
from .director_plan import memo, sample

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'.cache/models/tessdata'
ENG_HASH='7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2'


class Reader:
    def __init__(self):
        if not (DATA/'eng.traineddata').is_file() or digest(DATA/'eng.traineddata')!=ENG_HASH:
            raise ValueError('Missing verified English OCR data')
        from .capabilities import verify_studio_runtime
        runtime=verify_studio_runtime('tesseract-local')
        name=ctypes.util.find_library('tesseract')
        if not name:raise ValueError('Local Tesseract 5 is unavailable')
        self.dll=c.CDLL(name)
        self.dll.TessVersion.restype=c.c_char_p
        if self.dll.TessVersion().decode()!=runtime['version']:raise ValueError('Unexpected local OCR runtime version.')
        ptr,integer=c.c_void_p,c.c_int
        for key,ret,args in [('TessBaseAPICreate',ptr,[]),('TessBaseAPIInit3',integer,[ptr,c.c_char_p,c.c_char_p]),
            ('TessBaseAPISetPageSegMode',None,[ptr,integer]),('TessBaseAPISetImage',None,[ptr,ptr,integer,integer,integer,integer]),
            ('TessBaseAPIGetUTF8Text',ptr,[ptr]),('TessDeleteText',None,[ptr]),('TessBaseAPIDelete',None,[ptr]),
            ('TessBaseAPISetSourceResolution',None,[ptr,integer])]:
            fn=getattr(self.dll,key);fn.restype=ret;fn.argtypes=args
        self.api=self.dll.TessBaseAPICreate()
        if not self.api or self.dll.TessBaseAPIInit3(self.api,os.fsencode(DATA),b'eng')!=0:
            raise ValueError('Local OCR initialization failed.')
        self.dll.TessBaseAPISetPageSegMode(self.api,11)

    def read(self,image):
        im=ImageOps.autocontrast(image.convert('L'),cutoff=.1)
        if im.resize((1,1)).getpixel((0,0))<128:im=ImageOps.invert(im)
        pixels=im.tobytes()
        self.dll.TessBaseAPISetImage(self.api,pixels,im.width,im.height,1,im.width)
        self.dll.TessBaseAPISetSourceResolution(self.api,150)
        result=self.dll.TessBaseAPIGetUTF8Text(self.api)
        if not result:return []
        try:
            lines=c.string_at(result).decode(errors='replace').splitlines()
            return [' '.join(line.split())[:130] for line in lines if len(re.findall('[a-z0-9]',line,re.I))>=2][:18]
        finally:self.dll.TessDeleteText(result)

    def close(self):
        if self.api:self.dll.TessBaseAPIDelete(self.api);self.api=None


def frame(src,seconds):
    if Path(src['path']).suffix.lower() in IMAGES:
        pic=sample(src,0);pic.thumbnail((1600,1600));return pic
    data=run(['ffmpeg','-v','error','-nostdin',*LOCAL,'-ss',str(seconds),'-i',src['path'],'-frames:v','1',
              '-vf','scale=1360:1360:force_original_aspect_ratio=decrease','-threads','1','-f','image2pipe','-c:v','png','-'])
    if not data:return sample(src,seconds)
    return Image.open(io.BytesIO(data)).convert('RGB')


def read_frames(sources,rows,cache):
    reader=Reader()
    try:
        for i,row in enumerate(rows):
            src=sources[row['id']]
            if i%8==0:print(f'Local OCR • reading {i+1} of {len(rows)}',flush=True)
            row['text']=memo(cache,['ocr-3',ENG_HASH,src['sha256'],row['frame']],
                 lambda:reader.read(frame(src,row['seconds'])),lambda x:x)
    finally:reader.close()
    return rows


def find_logo(src):
    """Search only scoped siblings with the same full product prefix."""
    path=Path(src['path'])
    product=re.split(r'(?i)[ _-]+(?:launch|trailer|promo|intro|reel|v\d+)\b',path.stem.replace('_',' '))[0].strip().lower()
    if len(product)<3:return None
    found=[f for f in path.parent.iterdir() if f.is_file() and not f.is_symlink()
           and f.suffix.lower() in ('.png','.webp','.svg') and 'logo' in f.stem.lower()
           and re.match(re.escape(product)+r'[ _-]',f.name.lower())]
    return min(found,key=lambda f:('dark' not in f.name.lower(),len(f.name),f.name),default=None)


def logo(path,dest):
    path=Path(path).resolve(strict=True)
    if path.suffix.lower()=='.svg':
        raw=path.read_bytes()
        if len(raw)>3_000_000 or re.search(br'<!DOCTYPE|<!ENTITY|<\?',raw.replace(b'<?xml',b'xml'),re.I):
            raise ValueError('Use a plain path-only SVG logo or transparent PNG.')
        root=ET.fromstring(raw)
        tags={'svg','g','path','rect','circle','line','ellipse','polygon','polyline','title','desc'}
        for child in list(root):
            if child.tag.split('}')[-1]=='metadata':root.remove(child)
        for node in root.iter():
            name=node.tag.split('}')[-1]
            if name not in tags:raise ValueError('Only simple vector geometry is allowed. Use an exported PNG for complex logos.')
            node.tag=name
            for k,v in node.attrib.items():
                attr=k.split('}')[-1].lower()
                if attr.startswith('on') or attr in ('style','href','src','base') or re.search(r'url\s*\(|javascript:|data:|://',v,re.I):
                    raise ValueError('Active or external logo content is unsupported.')
        view=root.get('viewBox','').replace(',',' ').split()
        if len(view)!=4:raise ValueError('An SVG logo needs a viewBox.')
        w,h=map(float,view[2:])
        if not .02<w/h<50 or min(w,h)<=0:raise ValueError('Invalid SVG size.')
        root.set('xmlns','http://www.w3.org/2000/svg')
        root.set('width',str(round(1800*w/max(w,h))))
        root.set('height',str(round(1800*h/max(w,h))))
        with TemporaryDirectory() as tmp:
            safe=Path(tmp)/'mark.svg'
            safe.write_bytes(ET.tostring(root))
            png=run(['ffmpeg','-nostdin','-v','error',*LOCAL,'-i',str(safe),
                     '-frames:v','1','-c:v','png','-threads','1','-f','image2pipe','pipe:1'])
        pic=Image.open(io.BytesIO(png)).convert('RGBA')
    elif path.suffix.lower() in IMAGES:
        with Image.open(path) as im:pic=ImageOps.exif_transpose(im).convert('RGBA')
    else:raise ValueError('Supply a local SVG or image logo.')
    box=pic.getchannel('A').getbbox()
    if not box:raise ValueError('The supplied logo is transparent.')
    pic=pic.crop(box)
    pic.thumbnail((2400,2400))
    pic.save(dest)
    saturated=[(n,col) for n,col in pic.convert('RGB').resize((240,80)).getcolors(20000) if max(col)-min(col)>80 and max(col)>170]
    accent='#%02x%02x%02x'%max(saturated)[1] if saturated else None
    return dict(path=str(path),sha256=digest(path),image_sha256=digest(dest),accent=accent,width=pic.width,height=pic.height)
