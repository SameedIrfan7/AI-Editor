"""Render a captioned RSS headline brief entirely on the GitHub-hosted runner."""

import argparse
from array import array
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from io import BytesIO
import json
import math
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from zoneinfo import ZoneInfo
import wave

from PIL import Image, ImageDraw, ImageFont, ImageOps
from piper import PiperVoice

TIMEZONE = ZoneInfo('Asia/Kolkata')
WIDTH, HEIGHT = 720, 1280
FONT = '/usr/share/fonts/truetype/lato/Lato'
FEEDS = (
    ('BBC', 'Tech', 'https://feeds.bbci.co.uk/news/technology/rss.xml'),
    ('The Guardian', 'Tech', 'https://www.theguardian.com/technology/rss'),
    ('BBC', 'World', 'https://feeds.bbci.co.uk/news/world/rss.xml'),
    ('The Guardian', 'World', 'https://www.theguardian.com/world/rss'),
    ('Al Jazeera', 'World', 'https://www.aljazeera.com/xml/rss/all.xml'),
)
FILE_PHOTOS = (
    (r'\bnvidia\b', 'NVIDIA GPU', 'Mickael Courtiade / CC BY 2.0',
     'https://upload.wikimedia.org/wikipedia/commons/0/03/NVIDIA_GPU.jpg',
     'https://commons.wikimedia.org/wiki/File:NVIDIA_GPU.jpg'),
    (r'\bf[-‑ ]?16\b', 'F-16 Fighting Falcon', 'SSgt Lee O. Tucker / U.S. Air Force',
     'https://upload.wikimedia.org/wikipedia/commons/f/f3/Defense.gov_News_Photo_040723-F-6740T-308.jpg',
     'https://commons.wikimedia.org/wiki/File:Defense.gov_News_Photo_040723-F-6740T-308.jpg'),
    (r'\bjohn bolton\b', 'John Bolton', 'United States Government',
     'https://upload.wikimedia.org/wikipedia/commons/c/c9/John_R_Bolton_official_photo_crop_slight_retouch.jpg',
     'https://commons.wikimedia.org/wiki/File:John_R_Bolton_official_photo_crop_slight_retouch.jpg'),
)
STOP = set('this that what when from after amid with will have more than into says about'.split())


def clean(text):
    return ' '.join(unescape(re.sub(r'<[^>]+>', ' ', text)).split())


def source_sentence(markup):
    # RSS descriptions frequently include related-story links and article promos.
    blocks = re.split(r'</(?:p|li)>|<br\s*/?>', markup, flags=re.I)
    for block in blocks:
        if re.fullmatch(r'\s*(?:<p[^>]*>)?\s*<a\b[^>]*>.*?</a\s*>\s*', block, flags=re.I|re.S):
            continue
        text = clean(block)
        for sentence in re.split(r'(?<=[.!?])\s+(?=[A-Z])', text):
            words = sentence.split()
            if (7 <= len(words) <= 26 and sentence.endswith(('.', '!', '?'))
                    and not re.search(r'\b(continue reading|sign up|newsletter|opinion)\b', sentence, re.I)):
                return sentence
    return ''


def feed_rows(feed, cutoff):
    publisher, section, url = feed
    req = Request(url, headers={'User-Agent': 'DailyVideoBrief/1.0 RSS reader'})
    try:
        with urlopen(req, timeout=15) as stream:
            root = ElementTree.fromstring(stream.read(2_000_000))
    except (OSError, ElementTree.ParseError) as error:
        print(f'Skipping {publisher} {section}: {error}', flush=True)
        return []
    rows = []
    for item in root.findall('./channel/item')[:20]:
        try:
            published = parsedate_to_datetime(item.findtext('pubDate', ''))
            if not published.tzinfo or not cutoff <= published <= datetime.now(TIMEZONE) + timedelta(minutes=10):
                continue
        except (TypeError, ValueError):
            continue
        title, url = clean(item.findtext('title', '')), item.findtext('link', '')
        if 12 <= len(title) <= 140 and url.startswith('https://'):
            summary = source_sentence(item.findtext('description', ''))
            rows.append({'publisher': publisher, 'section': section, 'title': title,
                         'summary': summary[:500], 'url': url, 'published': published.isoformat()})
    return rows


def keywords(text):
    return {w for w in re.findall(r'[a-z0-9]{4,}', text.lower()) if w not in STOP}


def similarity(left, right):
    a, b = keywords(left['title']), keywords(right['title'])
    return len(a & b) / max(1, len(a | b))


def select(now):
    cutoff = now - timedelta(hours=30)
    with ThreadPoolExecutor(max_workers=len(FEEDS)) as pool:
        rows = [row for group in pool.map(lambda feed: feed_rows(feed, cutoff), FEEDS) for row in group]
    selected = []
    for section in ('Tech', 'World', 'World'):
        candidates = [row for row in rows if row['section'] == section and all(similarity(row, old) < .3
                      and row['url'] != old['url'] for old in selected)]
        if not candidates:
            continue
        def rank(row):
            related = {other['publisher'] for other in rows if other['publisher'] != row['publisher']
                       and similarity(row, other) >= .30}
            direct = not re.match(r'^(if |what |why |how |opinion:)', row['title'], re.I)
            return len(related), bool(row['summary']) and direct, direct, datetime.fromisoformat(row['published'])
        selected.append(max(candidates, key=rank))
    if {row['section'] for row in selected} != {'Tech', 'World'}:
        raise RuntimeError('Insufficient recent tech and world coverage. No briefing delivered.')
    return selected


def wrap(text, font, max_width):
    lines, line = [], ''
    for word in text.split():
        proposed = f'{line} {word}'.strip()
        if line and font.getlength(proposed) > max_width:
            lines.append(line)
            line = word
        else:
            line = proposed
    return '\n'.join([*lines, line])


def presenter(draw, y, mouth):
    """Original illustrated host with mouth motion driven by narration amplitude."""
    draw.ellipse((246, y+20, 474, y+248), fill='#263B49')
    draw.rounded_rectangle((224, y+164, 496, y+286), 63, fill='#6559B9')
    draw.polygon(((315, y+191), (360, y+239), (405, y+191)), fill='#EBE8F8')
    draw.rounded_rectangle((339, y+130, 381, y+205), 14, fill='#BA755C')
    draw.ellipse((284, y+70, 314, y+123), fill='#BC785D')
    draw.ellipse((406, y+70, 436, y+123), fill='#BC785D')
    draw.rounded_rectangle((306, y+30, 414, y+168), 48, fill='#D69274')
    draw.pieslice((291, y+9, 427, y+117), 161, 353, fill='#242132')
    draw.ellipse((315, y+25, 355, y+60), fill='#242132')
    for x in (333, 386):
        draw.ellipse((x-6, y+83, x+6, y+93), fill='#242132')
        draw.line((x-10, y+76, x+6, y+73), fill='#5D3D39', width=4)
    draw.line((359,y+98,355,y+111,362,y+112), fill='#AC6455', width=3)
    height = 3 + round(14 * mouth)
    draw.rounded_rectangle((346, y+130-height//2, 374, y+130+height//2),
                           max(1,height//2), fill='#693C43')


def story_photo(item):
    for pattern, subject, credit, url, page in FILE_PHOTOS:
        if not re.search(pattern, item['title'], re.I):
            continue
        try:
            request = Request(url, headers={'User-Agent':'DailyVideoBrief/1.0 licensed file-photo fetch'})
            with urlopen(request, timeout=15) as stream:
                data = stream.read(9_000_001)
            if len(data) > 9_000_000:
                raise ValueError('Photo exceeds the configured size limit.')
            with Image.open(BytesIO(data)) as image:
                photo = ImageOps.exif_transpose(image).convert('RGB')
            item['file_photo'] = {'subject':subject,'credit':credit,'source':page,'edited':'Cropped for the video'}
            return photo
        except (OSError, ValueError) as error:
            print(f'Skipping file photo for {subject}: {error}',flush=True)
    return None


def card(path, item, date, index, total, fixture, stage, photo=None):
    image = Image.new('RGB', (WIDTH, HEIGHT), '#11181F')
    draw = ImageDraw.Draw(image)
    bold = lambda size: ImageFont.truetype(FONT + '-Bold.ttf', size)
    regular = ImageFont.truetype(FONT + '-Regular.ttf', 23)
    accent = '#99ECD9' if item['section'] == 'Tech' else '#FFC47E'
    for x in range(40, WIDTH, 31):
        draw.line((x,83,x,1070),fill='#15222C')
    for y in range(83,1070,31):
        draw.line((38,y,682,y),fill='#15222C')
    for x in (45, 673):
        for y in (110,286,503,747,1014):
            draw.ellipse((x-2,y-2,x+2,y+2),fill='#557585')
    draw.text((60, 104), 'TEST EDITION' if fixture else 'TECH & WORLD', font=bold(26), fill='#EAF0F1')
    draw.text((60, 145), date, font=regular, fill='#A8BAC2')
    draw.rounded_rectangle((57, 190, 663, 1042), radius=36, fill='#192732', outline='#36505C', width=2)
    draw.text((90, 229), item['section'].upper() if stage == 'headline' else 'WHAT HAPPENED',
              font=bold(24), fill=accent)
    copy = item['title'] if stage == 'headline' else detail(item)
    heading = bold(48 if stage == 'headline' else 36 if photo is not None else 41)
    wrapped = wrap(copy, heading, 522)
    while wrapped.count('\n') > (4 if stage == 'headline' else 7) and heading.size > 33:
        heading = bold(heading.size-3)
        wrapped = wrap(copy, heading, 522)
    top = 615 if stage == 'headline' else 632 if photo is not None else 350
    if photo is not None:
        pic = ImageOps.fit(photo, (522,310), centering=(.5,.38), method=Image.Resampling.LANCZOS)
        draw.rounded_rectangle((87,276,619,596),15,fill='#688193',outline='#A1B7C5')
        mask = Image.new('L',pic.size)
        ImageDraw.Draw(mask).rounded_rectangle((0,0,pic.width-1,pic.height-1),11,fill=255)
        image.paste(pic,(92,281),mask)
        draw.line((105,277,351,277),fill='#D1E0E6',width=2)
        draw.line((478,595,599,595),fill='#8FA8B8',width=2)
        asset = item['file_photo']
        credit = 'FILE PHOTO · ' + asset['subject'] + ' / ' + asset['credit']
        draw.text((92,598),credit,font=ImageFont.truetype(FONT+'-Regular.ttf',13),fill='#A9C0C7')
    spacing = 10
    lines = wrapped.split('\n')
    for line_index, line in enumerate(lines):
        yy=top+line_index*(heading.size+spacing)
        if stage == 'detail' and line_index == 0:
            draw.rounded_rectangle((82, yy-8, 104+min(516,heading.getlength(line)), yy+heading.size+14),
                                   radius=14, fill='#29434A' if item['section']=='Tech' else '#48392F')
        draw.text((91,yy), line, font=heading, fill=accent if stage == 'detail' and line_index == 0 else '#EDF4F5')
    draw.line((90, 905, 630, 905), fill='#355161', width=2)
    draw.text((92, 936), item['publisher'], font=regular, fill='#A9C0C7')
    for position in range(total):
        left = 93 + position * 36
        draw.rounded_rectangle((left, 999, left + 25, 1004), radius=2,
                               fill=accent if position == index else '#52717B')
    image.save(path)
    return image


def detail(item):
    facts = item.get('summary', '').split()
    if facts and ' '.join(facts).casefold() != item['title'].casefold():
        return ' '.join(facts)
    return item['title']


def animated_card(background, stage, voice_files, output):
    active = []
    for path in voice_files:
        with wave.open(str(path), 'rb') as stream:
            data = array('h', stream.readframes(stream.getnframes()))
            hop = max(1, round(stream.getframerate()/15))
        for start in range(0,len(data),hop):
            window = data[start:start+hop]
            active.append(min(1., math.sqrt(sum(v*v for v in window)/len(window))/3700))
    cmd = ['ffmpeg','-v','error','-nostdin','-f','rawvideo','-pix_fmt','rgb24',
           '-s',f'{WIDTH}x{HEIGHT}','-r','15','-i','-','-vf','fps=30',
           '-c:v','libx264','-preset','veryfast','-pix_fmt','yuv420p',str(output)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as child:
        for frame, level in enumerate(active):
            im = background.copy()
            draw = ImageDraw.Draw(im)
            if stage == 'headline':
                presenter(draw, 288, level)
            else:
                # A short sliding indicator guides the eye to the key line on the first beat.
                pos = 89+round(125*min(1,frame/5))
                draw.rounded_rectangle((89,287,pos+1,293),3,fill='#99ECD9')
            child.stdin.write(im.tobytes())
        child.stdin.close()
        if child.wait():
            raise RuntimeError('Animated card did not render.')


def soundtrack(path, seconds, cues):
    rate=24000
    samples=array('h')
    steps=(98,147,196,174)
    for n in range(round(rate*seconds)):
        t=n/rate
        edge=max(0,min(1,t/.2,(seconds-t)/.45))
        base=.017*math.sin(2*math.pi*steps[int(t/1.5)%4]*t)
        groove=(.65+.35*math.sin(2*math.pi*2*t))
        value=edge*base*groove
        for cue, rise in cues:
            dt=t-cue
            if 0<=dt<.22:
                pitch=290 if rise else 440
                slope=800 if rise else -1200
                value+=.071*math.sin(2*math.pi*(pitch*dt+slope*dt*dt))*math.sin(math.pi*dt/.22)**2
        samples.append(round(value*32767))
    with wave.open(str(path),'wb') as wav:
        wav.setparams((1,2,rate,0,'NONE','not compressed'))
        wav.writeframes(samples.tobytes())

def ffmpeg(*args):
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-nostdin', *map(str, args)], check=True)


def subtitle_time(seconds):
    minutes, remainder = divmod(round(seconds * 1000), 60_000)
    hours, minutes = divmod(minutes, 60)
    second, ms = divmod(remainder, 1000)
    return f'{hours:02}:{minutes:02}:{second:02},{ms:03}'


def render(args, items, date):
    args.output.mkdir(parents=True, exist_ok=True)
    voice = PiperVoice.load(args.voice)
    output = args.output.resolve()
    stem = f'daily-brief-{date}' + ('-fixture' if args.fixture else '')
    captions, offset, cues = [], 0, []
    with TemporaryDirectory() as folder:
        working = Path(folder)
        segments = []
        for index, item in enumerate(items):
            header = f'{"Test edition. " if args.fixture and index == 0 else ""}{item["section"]} update.'
            copy = [item['title'], detail(item)]
            photo = None if args.fixture else story_photo(item)
            for stage_index, stage in enumerate(('headline','detail')):
                if stage_index and copy[0] == copy[1] and photo is None:
                    continue
                name=f'clip-{index}-{stage_index}'
                background=card(working/f'{name}.png',item,date,index,len(items),args.fixture,stage,
                                photo if stage == 'detail' else None)
                phrases = [header, f'{item["publisher"]} reports:'] if stage=='headline' else []
                words=copy[stage_index].rstrip('…').split()
                phrases += [' '.join(words[start:start+8]) for start in range(0,len(words),8)]
                audio_files=[]
                stage_start = offset
                cues.append((offset, stage=='detail'))
                for number, phrase in enumerate(phrases):
                    audio=working/f'{name}-{number}.wav'
                    with wave.open(str(audio),'wb') as wav:
                        voice.synthesize_wav(phrase,wav)
                    with wave.open(str(audio),'rb') as wav:
                        duration=wav.getnframes()/wav.getframerate()
                    captions.extend([str(len(captions)//4+1),
                                     f'{subtitle_time(offset)} --> {subtitle_time(offset+duration)}',phrase,''])
                    offset+=duration
                    audio_files.append(audio)
                visual=working/f'{name}.mp4'
                animated_card(background,stage,audio_files,visual)
                concat=working/f'{name}.txt'
                concat.write_text(''.join(f"file '{p.name}'\n" for p in audio_files))
                segment=working/f'{name}.mov'
                frames = math.ceil((offset - stage_start) * 30)
                ffmpeg('-i',visual,'-f','concat','-safe',1,'-i',concat,
                       '-vf', f'tpad=stop_mode=clone:stop=2,trim=end_frame={frames},setpts=N/(30*TB)',
                       '-af', f'aresample=48000,apad,atrim=end_sample={frames*1600}',
                       '-c:v','libx264','-preset','veryfast','-pix_fmt','yuv420p',
                       '-c:a','pcm_s16le',segment)
                offset = stage_start + frames/30
                segments.append(segment.name)
        (working/'timeline.txt').write_text(''.join(f"file '{name}'\n" for name in segments))
        soundtrack(working/'soundtrack.wav',offset,cues)
        captions_path = output / f'{stem}.srt'
        captions_path.write_text('\n'.join(captions) + '\n', encoding='utf-8')
        (working / 'captions.srt').write_bytes(captions_path.read_bytes())
        final = output / f'{stem}.mp4'
        subprocess.run(['ffmpeg', '-loglevel', 'error', '-nostdin', '-f', 'concat', '-safe', '1',
                        '-i', 'timeline.txt', '-i', 'soundtrack.wav', '-map', '0:v:0',
                        '-filter_complex', '[0:a][1:a]amix=inputs=2:duration=first:normalize=0,'
                        'loudnorm=I=-16:TP=-1.5:LRA=7,aresample=48000[mix]', '-map', '[mix]', '-vf',
                        "subtitles=captions.srt:force_style='FontName=Lato,FontSize=10,Bold=1,Outline=1.3,MarginV=30'",
                        '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-preset', 'veryfast', '-crf', '20',
                        '-c:a', 'aac', '-movflags', '+faststart', str(final)], cwd=working, check=True)
        ffmpeg('-xerror', '-i', final, '-f', 'null', '-')
        probe = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams', '-show_format',
                                                    '-of', 'json', final]))
        video, audio = ({s['codec_type']: s for s in probe['streams']}.get(key) for key in ('video', 'audio'))
        if (not video or not audio or (video['width'], video['height']) != (WIDTH, HEIGHT)
                or abs(float(probe['format']['duration']) - offset) > 1 or final.stat().st_size >= 35_000_000):
            raise RuntimeError('Finished export did not pass delivery checks.')
    (output / f'{stem}.json').write_text(json.dumps({'date': date, 'fixture': args.fixture,
                                                    'sources': items}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--voice', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixture', action='store_true')
    args = parser.parse_args()
    now = datetime.now(TIMEZONE)
    items = ([{'section': 'Tech', 'publisher': 'Fixture', 'title': 'A sample technology headline', 'summary': 'The fixture includes a second screen with a highlighted source sentence.'},
              {'section': 'World', 'publisher': 'Fixture', 'title': 'A sample world news headline'}]
             if args.fixture else select(now))
    render(args, items, now.date().isoformat())
