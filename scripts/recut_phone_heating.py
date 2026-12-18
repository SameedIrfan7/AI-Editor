"""Build the hand-directed reference-paced edit from the verified phone-heating project."""

import argparse
from functools import lru_cache
import json
from pathlib import Path
import wave
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from video_editor import filmcraft, render
from video_editor.media import LOCAL, inspect, run, write_json
from video_editor.plan import FPS, validate

BASE = Path('out/phone-heating-generated-reviewed')
W, H = 720, 1280
NAVY = '#0A1119'
INK = '#EDF5F7'
MUTED = '#95ADBD'
AMBER = '#FFB456'
BLUE = '#73DBCF'
BEATS = [
    ('phone_hook', 39, 134, 'Open with the phone and the question'),
    ('chip_heat', 201, 271, 'Follow the heat through the processor'),
    ('thermal_throttling', 316, 496, 'Show the slowdown before naming it'),
]

@lru_cache
def font(size, bold=True, mono=False):
    path = '/usr/share/fonts/truetype/'
    name = ('dejavu/DejaVuSansMono.ttf' if mono else
            'lato/Lato-Bold.ttf' if bold else 'lato/Lato-Regular.ttf')
    return ImageFont.truetype(path + name, size)

@lru_cache
def panel_background():
    plate=Image.new('RGB',(W,H),NAVY)
    grid=ImageDraw.Draw(plate)
    for x in range(40,W,32):
        grid.line((x,142,x,1048),fill='#111D29')
    for y in range(150,1050,32):
        grid.line((40,y,680,y),fill='#111D29')
    for x in (104,232,488,616):
        for y in (182,406,918,1014):
            grid.ellipse((x-2,y-2,x+2,y+2),fill='#385368')
    grid.line((64,135,136,135),fill='#86AAAD',width=2)
    grid.line((588,135,656,135),fill='#334B5B',width=2)
    return plate


def art_frame(kind, seconds, photograph):
    im = panel_background().copy()
    d = ImageDraw.Draw(im)
    section = {'phone_hook':'PHONE PERFORMANCE','chip_heat':'INSIDE THE PHONE','thermal_throttling':'TEMPERATURE PROTECTION'}[kind]
    title = {'phone_hook':'What happens\nwhen it gets hot?', 'chip_heat':'The processor\nheats up',
             'thermal_throttling': 'Thermal\nthrottling' if seconds >= 4.16 else 'The chip\nslows down'}[kind]
    d.text((64,174), section, font=font(19,mono=True), fill=BLUE)
    d.multiline_text((60,211), title, font=font(68), fill=INK, spacing=-2)
    # Position crops by measured features of these two licensed source photographs.
    progress = min(1., seconds/1.6)
    if kind == 'phone_hook':
        crop = (.19 + .05*progress, .45, .85 - .04*progress, .94)
        caption = 'iPhone 11  /  Photo by PPuis'
    elif kind == 'chip_heat':
        crop = (.30 + .17*progress, .015 + .01*progress, .986 - .03*progress, .52 - .08*progress)
        caption = 'Apple A13 logic board  /  Photo by Sonic8400'
    else:
        crop = (.55 + .03*progress, .02, .97 - .02*progress, .45 - .04*progress)
        caption = 'Apple A13 logic board  /  Photo by Sonic8400'
    pw, ph = photograph.size
    photo = photograph.crop(tuple(round(v * (pw if i%2==0 else ph)) for i,v in enumerate(crop)))
    photo = ImageOps.fit(photo, (592, 430 if kind != 'thermal_throttling' else 336),
                         centering=(.5,.52), method=Image.Resampling.LANCZOS)
    mask = Image.new('L', photo.size)
    ImageDraw.Draw(mask).rounded_rectangle((0,0,photo.width-1,photo.height-1), 16, fill=255)
    photo_bottom = 445+photo.height
    d.rounded_rectangle((59,440,661,photo_bottom+5),20,fill='#273746',outline='#5C7386',width=1)
    d.rounded_rectangle((61,442,659,photo_bottom+3),18,outline='#202D3C',width=2)
    im.paste(photo, (64, 445), mask)
    d.arc((61,442,96,477),180,270,fill='#CEDDE2',width=2)
    d.line((81,443,322,443),fill='#B7CCD4',width=2)
    d.line((508,photo_bottom+3,637,photo_bottom+3),fill='#708EA0',width=2)
    d.text((66,photo_bottom+18), caption,font=font(17,False),fill=MUTED)
    if kind == 'chip_heat':
        # The A13 marking is on the large package on the right of the top board.
        d.rounded_rectangle((444, 469, 628, 522), 12, fill='#1C2830', outline=AMBER, width=2)
        d.text((458,483),'A13 PROCESSOR',font=font(16,mono=True),fill=AMBER)
    if kind == 'thermal_throttling':
        d.rounded_rectangle((64,840,656,961), 14, fill='#182732', outline='#324D63', width=1)
        d.text((88,862),'TEMPERATURE',font=font(18,mono=True),fill=MUTED)
        d.text((88,897),'Rises',font=font(35),fill=AMBER)
        d.text((387,862),'CHIP SPEED',font=font(18,mono=True),fill=MUTED)
        if seconds >= .35:
            d.text((387,897),'Drops',font=font(35),fill=BLUE)
    return im


def make_clip(kind, count, artwork, target):
    with Image.open(artwork) as art:
        photograph = art.convert('RGB')
    cmd = ['ffmpeg','-v','error','-nostdin','-f','rawvideo','-pix_fmt','rgb24',
           '-video_size',f'{W}x{H}','-framerate',str(FPS),'-i','-',
           '-vf','scale=1080:1920:flags=lanczos','-c:v','libx264','-preset','veryfast',
           '-pix_fmt','yuv420p','-threads','3',str(target)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for frame in range(count):
            proc.stdin.write(art_frame(kind, frame/FPS, photograph).tobytes())
        proc.stdin.close()
        if proc.wait():
            raise ValueError(f'Could not render {kind}.')

def music_assets(plan, source, folder):
    rate = 48_000
    size = plan['duration_frames'] * 1600
    t = np.arange(size)/rate
    bed = .013*(np.sin(2*np.pi*98*t)+.48*np.sin(2*np.pi*147*t))* (.68+.32*np.sin(2*np.pi*0.18*t))
    for index, start in enumerate(range(0,size,18000)):
        tt=np.arange(min(14000,size-start))/rate
        note=[196,0,294,220,247,0,294,165][index%8]
        if note:
            bed[start:start+len(tt)] += .039*np.sin(2*np.pi*note*tt)*np.sin(np.pi*tt/.292)**2*np.exp(-tt*7)
    bed *= np.clip(t/.25,0,1)*np.clip((t[-1]-t)/.7,0,1)
    accents=np.zeros(size)
    for index, when in enumerate([39,201,316,442]):
        start=when*1600
        tt=np.arange(14400)/rate
        start_pitch,end_pitch=((280,620),(190,560),(365,120),(400,500))[index]
        phase=2*np.pi*(start_pitch*tt+(end_pitch-start_pitch)*tt**2/.6)
        accents[start:start+len(tt)] += .096*np.sin(phase)*np.sin(np.pi*tt/.3)**2 + .034*np.sin(2*np.pi*105*tt)*np.exp(-tt*31)
    for file,samples in [('bed-source',bed),('cues',accents)]:
        with wave.open(str(folder/f'{file}.wav'),'wb') as wav:
            wav.setparams((1,2,rate,0,'NONE','not compressed'))
            wav.writeframes(np.rint(samples*32767).astype('<i2').tobytes())
    music = folder/'music.wav'
    run(['ffmpeg','-v','error',*LOCAL,'-i',str(folder/'bed-source.wav'),*LOCAL,'-i',source['path'],
         '-filter_complex',f'[1:{source["audio"]["index"]}]aresample=48000,aformat=channel_layouts=stereo[key];'
         '[0:a]aformat=channel_layouts=stereo[bed];[bed][key]sidechaincompress=threshold=0.038:ratio=3:attack=18:release=170',
         str(music)])
    return music,folder/'cues.wav'

def main(output):
    plan=json.loads((BASE/'edit-plan.json').read_text())
    source=plan['sources'][0]
    plan['treatment']='thermal-evidence'
    plan['timeline']=plan['timeline'][:1]+[
        {'source_id':source['id'],'source_in':start,'source_out':end,'at':start,'track':'V2','operation':kind,'purpose':purpose}
        for kind,start,end,purpose in BEATS]
    plan['brief']='Editorial recut of the existing phone-heating narration using real licensed phone and processor photographs.'
    validate(plan,[inspect(Path(source['path']),source['role'])])
    output.mkdir(parents=True)
    graphics=output/'graphics'; graphics.mkdir()
    audio=output/'audio'; audio.mkdir()
    with Image.open(BASE/'studio/generated-office.png') as room:
        crop=ImageOps.fit(room.convert('RGB'),(1080,1920))
        neutral=ImageEnhance.Color(crop).enhance(.09).filter(ImageFilter.GaussianBlur(6))
        Image.blend(neutral,Image.new('RGB',neutral.size,'#E5EDF1'),.33).save(graphics/'office.png')
    assets={'office':graphics/'office.png','matte':(BASE/'studio/presenter-matte.mov').resolve()}
    assets['music'],assets['accents']=music_assets(plan,source,audio)
    plates={}
    for kind,start,end,_ in BEATS:
        plates[kind]=graphics/f'{kind}.mp4'
        photograph = Path('assets/phone-photos') / ('iphone11.jpg' if kind == 'phone_hook' else 'a13-board.jpg')
        make_clip(kind,end-start,photograph,plates[kind])
    write_json(output/'edit-plan.json',plan)
    render.subtitles(plan,output)
    render.render(plan,output,plates,assets)
    checks=render.review(plan,output)
    editor=filmcraft.locate()
    if not editor:
        raise ValueError('FilmCraft CLI is required for the editable handoff.')
    status=filmcraft.export(plan,output,plates,(Path('.cache/vlog/filmcraft')).resolve(),editor,assets)
    (output/'review.md').write_text('# Reference-paced phone edit\n\n'+status+'\n\n'+'\n'.join(f'- {v}' for v in checks)+'\n')
    print(output,flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    main(parser.parse_args().out.resolve())
