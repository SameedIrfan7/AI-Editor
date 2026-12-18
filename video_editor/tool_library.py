"""A local reference catalogue. A document link can never be an installation command."""
from importlib.metadata import PackageNotFoundError,version
from pathlib import Path
import json
import shutil
import subprocess
import tkinter as tk
from tkinter import ttk
from urllib.parse import urlsplit

from .director import ROOT,MODELS,SD,WEIGHTS
from .media import default_model

CATALOG=Path(__file__).with_name('creative-tools.json')


def tools():
    return json.loads(CATALOG.read_text())


def integrations():
    active={}
    def add(name,ready,usage):
        if ready:active[name]=usage
    def package(name,pin=None):
        try:return version(name)==pin if pin else bool(version(name))
        except PackageNotFoundError:return False
    def files(*paths):return all((ROOT/path).is_file() for path in paths)
    add('FFmpeg',shutil.which('ffmpeg') and shutil.which('ffprobe'),'Local decode, audio processing, source excerpts and delivery checks.')
    add('Pillow',package('Pillow'),'Photo orientation, frame sampling, palette checks and logo preparation.')
    add('OpenCV',package('opencv-python-headless','4.13.0.92'),'Measures detail, brightness and near-static intervals on every decoded output frame.')
    add('PySceneDetect',package('scenedetect','0.7.4') and 'OpenCV' in active,'Adaptive shot detection on the exported picture. Results appear in picture-check.json.')
    add('OpenTimelineIO',files('.cache/creative/otio/bin/python','video_editor/otio_export.py'),'Writes and reopens timeline.otio with picture cuts and three audio stems.')
    add('Ollama',shutil.which('ollama'),'Local model host. Studio checks the running service and model list at job start.')
    add('Qwen3-VL','Ollama' in active,'The local 4B vision model reads representative frames across each input. Requires its Ollama service.')
    add('ONNX Runtime',package('onnxruntime'),'Local foreground segmentation and speech detection.')
    add('Faster-Whisper',package('faster-whisper') and default_model(),'English speech recognition and word timing for floating captions.')
    add('Whisper','Faster-Whisper' in active,'Whisper base.en via Faster-Whisper. Low-confidence speech is cross-checked against the full track.')
    add('Silero VAD','Faster-Whisper' in active and 'ONNX Runtime' in active,'Speech activity detection inside Faster-Whisper.')
    add('Remotion',files('remotion/renderer.json','remotion/node_modules/remotion/package.json') and shutil.which('node'),'Local motion graphics and H.264 rendering using the Director composition.')
    add('stable-diffusion.cpp',SD.is_file() and WEIGHTS.is_file(),'Local image generation runtime. Enable Generate missing stills in Create.')
    add('Stable Diffusion 1.5','stable-diffusion.cpp' in active,'Optional 512-pixel generated props for missing visuals. Review each still before use.')
    add('Kokoro',files('.cache/creative/kokoro/bin/python','.cache/voice/kokoro-int8-en-v0_19/voices.bin',
        '.cache/voice/kokoro-int8-en-v0_19/model.int8.onnx','video_editor/kokoro_worker.py'),'Select kokoro under Voice for brief for a separate, non-personal English narrator.')
    return active


def show(tab,note):
    entries=tools()
    active=integrations()
    row=ttk.Frame(tab);row.pack(fill='x')
    query=tk.StringVar()
    mode=tk.StringVar(value='All tools')
    ttk.Label(row,text='Find a tool').pack(side='left')
    ttk.Entry(row,textvariable=query).pack(side='left',fill='x',expand=True,padx=8)
    ttk.Combobox(row,textvariable=mode,values=['All tools','Top 20','Integrated','Reference only'],state='readonly',width=17).pack(side='left')
    count=tk.StringVar()
    ttk.Label(row,textvariable=count,width=14,anchor='e',foreground='#93f4cf').pack(side='right')
    box=ttk.Frame(tab);box.pack(fill='both',expand=True,pady=10)
    table=ttk.Treeview(box,columns=('name','state','purpose'),show='headings',height=7)
    for key,title,width in [('name','Tool or model',195),('state','Studio status',140),('purpose','Purpose from your directory',350)]:
        table.heading(key,text=title,anchor='w')
        table.column(key,width=width,stretch=key=='purpose')
    scrollbar=ttk.Scrollbar(box,command=table.yview)
    scrollbar.pack(side='right',fill='y')
    table.config(yscrollcommand=scrollbar.set)
    table.pack(fill='both',expand=True)
    table.tag_configure('ready',foreground='#93f4cf')
    detail=tk.StringVar()
    ttk.Label(tab,textvariable=detail,wraplength=760,justify='left').pack(anchor='w',pady=(0,8))
    bottom=ttk.Frame(tab);bottom.pack(fill='x')
    def selected():
        pick=table.selection()
        return entries[int(pick[0])] if pick else None
    def visit():
        e=selected()
        if e and urlsplit(e['url']).scheme=='https' and urlsplit(e['url']).hostname:
            subprocess.Popen(['xdg-open',e['url']])
        else:note('This entry has no linked project page in the document.')
    link=ttk.Button(bottom,text='Open project page',command=visit)
    link.pack(side='left')
    ttk.Label(bottom,text='  Review the licence before commercial use. Opening a link visits the public website.',foreground='#acb8ca',wraplength=570).pack(side='left')
    def describe(event=None):
        e=selected()
        if not e:detail.set('No matching tools.');link.config(state='disabled');return
        info=active.get(e['name'],'Reference only. This entry does not run in Studio.')
        host=urlsplit(e['url']).hostname or 'No link supplied'
        detail.set(e['category']+'   /   '+host+'\n'+info)
        link.config(state='normal' if e['url'] else 'disabled')
    def filter_rows(*args):
        table.delete(*table.get_children())
        for i,e in enumerate(entries):
            ready=e['name'] in active
            if mode.get()=='Integrated' and not ready or mode.get()=='Reference only' and ready or mode.get()=='Top 20' and not e['shortlist']:continue
            if query.get().casefold().strip() not in ' '.join(e[k] for k in ('category','name','purpose')).casefold():continue
            table.insert('','end',iid=str(i),values=(('★  ' if e['shortlist'] else '')+e['name'],
                'Integrated' if ready else 'Reference only',e['purpose']),tags=('ready',) if ready else ())
        ids=table.get_children()
        count.set(str(len(ids))+' / '+str(len(entries)))
        if ids:table.selection_set(ids[0])
        describe()
    query.trace_add('write',filter_rows)
    mode.trace_add('write',filter_rows)
    table.bind('<<TreeviewSelect>>',describe)
    filter_rows()
