"""Creator profile, research and voice controls for the local editor."""
from datetime import datetime
from pathlib import Path
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from . import creator_agents as desk, creator_profile as profile, voice
from .director import ROOT

MINT='#93f4cf'
QUIET='#acb8ca'


def new_folder():
    path=ROOT/'out/Voice-Studio'/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    path.mkdir(parents=True,mode=0o700)
    return path


class Tools:
    def __init__(self,studio):
        self.app=studio
        self.tabs=studio.tabs
        self.mic=None
        self.player=None
        self.busy=False
        self.source=None
        self.preview=None
        self.results={}
        self.fetching=False
        self.last_day=None
        self.make_voice()
        self.make_research()
        self.make_profile()
        from .tool_library import show
        show(self.tab("Tools"),self.app.note)
        self.app.window.after(900,self.auto_refresh)

    def tab(self,name):
        page=ttk.Frame(self.tabs,padding=(5,10))
        self.tabs.add(page,text=name)
        return page

    def background(self,work,done,error=None):
        def worker():
            try:
                value=work()
                self.app.messages.put(lambda:done(value))
            except Exception as exc:
                msg=str(exc)[:600]
                self.app.messages.put(lambda:(error or self.app.note)(msg))
        threading.Thread(target=worker,daemon=True).start()

    def make_voice(self):
        page=self.tab('Voice studio')
        row=ttk.Frame(page);row.pack(fill='x')
        self.record=ttk.Button(row,text='●  Record',style='Go.TButton',command=self.record_toggle)
        self.record.pack(side='left')
        ttk.Button(row,text='Import audio or video',command=self.browse).pack(side='left',padx=8)
        self.meter=ttk.Progressbar(row,maximum=60,length=125);self.meter.pack(side='left',padx=6)
        self.readout=tk.StringVar(value='Mic off')
        ttk.Label(row,textvariable=self.readout,foreground=QUIET).pack(side='left',padx=5)
        self.filename=tk.StringVar(value='Record 8–15 seconds of clear speech in a quiet room. Use one speaker and no music.')
        ttk.Label(page,textvariable=self.filename,foreground=QUIET).pack(anchor='w',pady=9)
        controls=ttk.Frame(page);controls.pack(fill='x')
        controls.columnconfigure(1,weight=1);controls.columnconfigure(4,weight=1)
        self.mix={}
        initial=voice.settings()
        for i,(key,name,low,high,step) in enumerate([
            ('gain','Gain · dB',-24,18,.5),('bass','Bass · dB',-12,12,.5),('treble','Treble · dB',-12,12,.5),
            ('spatial','8D orbit · %',0,100,1),('rate','Orbit · Hz',.03,.8,.01)]):
            col=i%2*3
            r=i//2
            self.mix[key]=v=tk.DoubleVar(value=initial[key])
            ttk.Label(controls,text=name).grid(row=r,column=col,sticky='w',pady=4)
            tk.Scale(controls,from_=low,to=high,resolution=step,variable=v,showvalue=False,orient='horizontal',
                bg='#11151c',troughcolor='#354354',activebackground=MINT,bd=0,highlightthickness=0,
                sliderlength=17,width=12).grid(row=r,column=col+1,sticky='ew',padx=8)
            ttk.Label(controls,width=6,textvariable=v,foreground=MINT).grid(row=r,column=col+2,sticky='w')
        fx=ttk.Frame(controls);fx.grid(row=2,column=3,columnspan=3,sticky='w')
        for key,name in [('compress','Compressor'),('noise','Denoise')]:
            self.mix[key]=tk.BooleanVar(value=initial[key])
            ttk.Checkbutton(fx,text=name,variable=self.mix[key]).pack(side='left',padx=(0,10))
        opts=ttk.Frame(page);opts.pack(fill='x',pady=8)
        for name,callback in [('Play dry',lambda:self.play(self.source)),('Export WAV',self.export),('Play mix',lambda:self.play(self.preview)),
                              ('Stop audio',self.stop),('Save for narration',self.save_mix),('Reset',self.reset)]:
            ttk.Button(opts,text=name,command=callback).pack(side='left',padx=(0,5))
        ttk.Separator(page).pack(fill='x',pady=5)
        tools=ttk.Frame(page);tools.pack(fill='x',pady=6)
        self.consent=tk.BooleanVar()
        ttk.Checkbutton(tools,text='This is my voice, alone. I allow local synthesis.',variable=self.consent).pack(side='left')
        ttk.Button(tools,text='Use recording',command=self.enroll).pack(side='left',padx=5)
        ttk.Button(tools,text='Forget voice',command=self.forget).pack(side='left')
        self.enrolled=tk.StringVar()
        self.status()
        ttk.Label(page,textvariable=self.enrolled,foreground=MINT).pack(anchor='w',pady=4)
        synth=ttk.Frame(page);synth.pack(fill='x',pady=6)
        self.sentence=tk.StringVar(value='Here is how my new recording studio sounds.')
        ttk.Entry(synth,textvariable=self.sentence).pack(side='left',fill='x',expand=True)
        ttk.Button(synth,text='Preview my AI voice',command=self.synthesize).pack(side='left',padx=(6,0))
        ttk.Label(page,text='Headphones recommended for the moving stereo effect. Exports are limited to protect peaks.',foreground=QUIET).pack(anchor='w',pady=4)

    def status(self):
        self.enrolled.set('Personal voice ready   /   Select “mine” when creating from a topic.' if voice.PROFILE.is_file() else 'No personal voice selected.')

    def reset(self):
        for key,value in voice.config().items():self.mix[key].set(value)

    def values(self):return voice.config(**{key:v.get() for key,v in self.mix.items()})

    def save_mix(self):
        voice.save_mix(self.values())
        self.app.note('Saved the current mix for future personal narration. Raw recordings stay dry.')

    def picked(self,path):
        self.source=Path(path)
        self.preview=None
        self.consent.set(False)
        self.filename.set('Source   /   '+self.source.name[:76])

    def browse(self):
        if self.busy or self.mic:return
        path=filedialog.askopenfilename(title='Choose an audio recording or video')
        if path:self.picked(path)

    def record_toggle(self):
        if self.mic:
            if self.mic.poll() is None:
                try:self.mic.stdin.write(b'q\n');self.mic.stdin.flush()
                except BrokenPipeError:pass
            self.record.config(state='disabled')
            return
        if self.busy:return
        self.stop()
        target=new_folder()/'recording.wav'
        proc=subprocess.Popen(['ffmpeg','-hide_banner','-v','error','-f','pulse','-i','default','-ac','1',
            '-ar','48000','-f','s16le','pipe:1'],stdout=subprocess.PIPE,stdin=subprocess.PIPE,stderr=subprocess.DEVNULL)
        self.mic=proc
        self.record.config(text='■  Stop')
        self.readout.set('Recording…')
        def level(peak,secs):
            def draw():
                self.meter['value']=60+peak
                self.readout.set(f'{secs:.1f}s    {peak} dBFS'+('   Lower input' if peak>-.5 else ''))
            self.app.messages.put(draw)
        def finish(result):
            self.mic=None
            self.record.config(state='normal',text='●  Record')
            self.meter['value']=0
            self.readout.set('Mic off')
            if isinstance(result,Path):
                self.picked(result)
                self.app.note('Dry recording saved  '+str(result))
            else:self.app.note(result)
        self.background(lambda:voice.capture(proc,target,level),finish,finish)

    def stop(self):
        if self.player and self.player.poll() is None:self.player.terminate()

    def play(self,path):
        if self.mic:return self.app.note('Stop recording before playback.')
        if not path:return self.app.note('Choose or export a recording first.')
        self.stop()
        self.player=subprocess.Popen(['ffplay','-loglevel','error','-nodisp','-autoexit','-protocol_whitelist','file,pipe','-i',str(path)],
                                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

    def job(self,work,done):
        if self.busy or self.mic:return self.app.note('Finish the current voice task first.')
        self.busy=True
        self.app.note('Processing locally…')
        def complete(result):
            self.busy=False
            done(result)
        def failed(msg):
            self.busy=False
            self.app.note(msg)
        self.background(work,complete,failed)

    def enroll(self):
        if not self.source or not self.consent.get():return self.app.note('Choose your clean recording and confirm it contains your voice only.')
        src=self.source
        self.job(lambda:voice.enroll(src,True),lambda _:(self.status(),self.consent.set(False),self.app.note('A short voice reference was saved privately.')))

    def forget(self):
        if self.busy or self.mic:return
        if messagebox.askyesno('Forget voice?', 'Remove saved voice references from AI Editor? Your original recordings and exports will remain.'):
            voice.forget()
            self.status()
            if self.app.voice.get()=='mine':self.app.voice.set('off')

    def exported(self,result):
        self.preview=result
        self.app.note('Stereo WAV saved  '+str(result))
        self.play(result)

    def export(self):
        if not self.source:return self.app.note('Record or select audio first.')
        settings=self.values()
        raw=self.source
        def work():
            output=new_folder()/'studio.wav'
            voice.polish(raw,output,settings)
            return output
        self.job(work,self.exported)

    def synthesize(self):
        line=self.sentence.get().strip()
        if not voice.PROFILE.is_file():return self.app.note('Enroll your own voice first.')
        if not 1<=len(line)<=600:return self.app.note('Use between 1 and 600 characters.')
        values=self.values()
        def work():
            folder=new_folder();(folder/'1').mkdir()
            voice.render_takes([line],folder)
            voice.polish(folder/'1/speech.wav',folder/'preview.wav',values)
            return folder/'preview.wav'
        self.job(work,self.exported)

    def make_profile(self):
        p=profile.load()
        page=self.tab('My style')
        page.columnconfigure(1,weight=1)
        ttk.Label(page,text='Your creator profile',font=('Sans',15,'bold')).grid(row=0,column=0,columnspan=2,sticky='w',pady=8)
        self.profile={}
        for i,(key,name) in enumerate([('niche','Topics'),('audience','Audience'),('platform','Platform'),('style','Creative direction')],1):
            ttk.Label(page,text=name).grid(row=i,column=0,sticky='w',padx=(0,18))
            self.profile[key]=v=tk.StringVar(value=p[key])
            control=ttk.Combobox(page,textvariable=v,values=['Instagram','YouTube','Facebook','All platforms']) if key=='platform' else ttk.Entry(page,textvariable=v)
            control.grid(row=i,column=1,sticky='ew',pady=6)
        self.memory=tk.StringVar(value=f"{len(p['approved'])} approved projects remembered locally")
        ttk.Label(page,textvariable=self.memory,foreground=MINT).grid(row=5,column=0,columnspan=2,sticky='w',pady=8)
        ops=ttk.Frame(page);ops.grid(row=6,column=0,columnspan=2,sticky='w',pady=5)
        ttk.Button(ops,text='Save preferences',style='Go.TButton',command=self.save).pack(side='left')
        ttk.Button(ops,text='Clear examples',command=self.clear).pack(side='left',padx=7)
        ttk.Label(page,text='Only projects you approve in Refine become examples. Profile text stays local. Nothing is auto-posted.',foreground=QUIET,wraplength=690).grid(row=7,column=0,columnspan=2,sticky='w',pady=10)

    def save(self):
        profile.save({key:v.get() for key,v in self.profile.items()})
        self.app.note('Profile saved for Qwen. Refresh the research desk to re-rank current topics.')

    def clear(self):
        if messagebox.askyesno('Forget examples?', 'Clear the approved examples from local preferences?'):
            profile.clear()
            self.memory.set('0 approved projects remembered locally')

    def remember(self):
        if not self.app.project:return self.app.note('Open a project you like first.')
        profile.approve(self.app.data)
        self.memory.set(str(len(profile.load()['approved']))+' approved projects remembered locally')
        self.app.note('Saved this project’s pacing, layout choices and sample lines as style guidance.')

    def make_research(self):
        page=self.tab('Daily ideas')
        row=ttk.Frame(page);row.pack(fill='x')
        self.desk=tk.StringVar(value=desk.ROLES[0][0])
        selector=ttk.Combobox(row,textvariable=self.desk,state='readonly',values=[r[0] for r in desk.ROLES],width=20)
        selector.pack(side='left')
        selector.bind('<<ComboboxSelected>>',lambda e:self.show_desk())
        ttk.Button(row,text='Refresh feeds',command=lambda:self.fetch(True)).pack(side='left',padx=6)
        ttk.Button(row,text='Open report',command=self.report).pack(side='left')
        ttk.Button(row,text='Use selected idea',style='Go.TButton',command=self.use).pack(side='right')
        self.pitch_button=ttk.Button(row,text='Ask Qwen',command=self.develop)
        self.pitch_button.pack(side='right',padx=6)
        self.asof=tk.StringVar(value='Checking the daily cache…')
        ttk.Label(page,textvariable=self.asof,foreground=QUIET).pack(anchor='w',pady=7)
        self.takeaway=tk.StringVar()
        ttk.Label(page,textvariable=self.takeaway,wraplength=700,foreground=MINT).pack(anchor='w',pady=(0,9))
        listing=ttk.Frame(page);listing.pack(fill='both',expand=True)
        self.list=ttk.Treeview(listing,columns=('source','title'),show='headings',height=6)
        self.list.heading('source',text='Public source')
        self.list.heading('title',text='Lead  /  double-click to open source')
        self.list.column('source',width=148,stretch=False)
        self.list.column('title',width=390)
        bar=ttk.Scrollbar(listing,command=self.list.yview)
        bar.pack(side='right',fill='y')
        self.list.config(yscrollcommand=bar.set)
        self.list.pack(fill='both',expand=True)
        self.list.bind('<Double-1>',self.link)
        self.full_title=tk.StringVar()
        ttk.Label(page,textvariable=self.full_title,wraplength=740,foreground='#f2f5fa').pack(anchor='w',pady=(6,0))
        self.list.bind('<<TreeviewSelect>>',self.show_title)
        ttk.Label(page,text='Only numbered entries are chart ranks. Check Reels availability and music rights in the app. No songs are downloaded.',foreground=QUIET,wraplength=700).pack(anchor='w',pady=6)

    def auto_refresh(self):
        if self.last_day!=desk.day() and not self.fetching:
            self.last_day=desk.day()
            self.fetch(False)
        self.app.window.after(600000,self.auto_refresh)

    def fetch(self,force):
        if self.fetching:return
        self.fetching=True
        self.asof.set('Checking public sources for India and English…')
        def done(result):
            self.fetching=False
            self.results=result
            self.asof.set(result['asof']+'   /   '+str(result['successes'])+' feeds responded    ·    India and English')
            self.show_desk()
        def failed(msg):
            self.fetching=False
            self.asof.set('Offline  /  '+msg[:80])
        self.background(lambda:desk.daily(force),done,failed)

    def show_desk(self):
        if not self.results:return
        self.current=next(d for d in self.results['desks'] if d['role']==self.desk.get())
        d=self.current
        misses=[k for k in d['feeds'] if k in self.results['unavailable']]
        self.takeaway.set(d['action']+('   Unavailable today · '+', '.join(misses) if misses else ''))
        self.list.delete(*self.list.get_children())
        for i,r in enumerate(d['items']):self.list.insert('','end',iid=str(i),values=(r['source'],desk.label(r)))
        if d['items']:self.list.selection_set('0')

    def show_title(self,event):
        picked=self.list.selection()
        self.full_title.set(desk.label(self.current['items'][int(picked[0])]) if picked else '')

    def develop(self):
        selected=self.list.selection()
        if not selected:return self.app.note('Select a research lead first.')
        if self.app.process:return self.app.note('Wait until the active render finishes before starting another local model.')
        role=self.current
        lead=role['items'][int(selected[0])]
        self.pitch_button.config(state='disabled')
        self.app.note('Local Qwen is developing the selected idea. This may take several minutes.')
        def done(result):
            self.pitch_button.config(state='normal')
            text=' '.join(result[k] for k in ('opening','demonstration','closing'))
            if messagebox.askyesno(role['role'],text+'\n\nCheck before creating • '+result['verify']+'\n\nReplace the brief in Create a film?'):
                self.app.brief.delete('1.0','end')
                self.app.brief.insert('1.0',text)
                self.tabs.select(0)
        def fail(msg):
            self.pitch_button.config(state='normal')
            self.app.note(msg)
        self.background(lambda:desk.pitch(role,lead,profile.load()),done,fail)

    def report(self):
        html=desk.DEST/(desk.day()+'.html')
        if html.exists():subprocess.Popen(['xdg-open',str(html)])
        else:self.app.note('Today’s report is unavailable.')

    def link(self,event):
        row=self.list.identify_row(event.y)
        if row:
            url=self.current['items'][int(row)]['url']
            if desk.safe_url(url):subprocess.Popen(['xdg-open',url])

    def use(self):
        selected=self.list.selection()
        if not selected:return self.app.note('Select a research lead first.')
        row=self.current['items'][int(selected[0])]
        if self.app.brief.get('1.0','end').strip() and not messagebox.askyesno('Use idea?', 'Replace the text in Create a film?'):return
        self.app.brief.delete('1.0','end')
        self.app.brief.insert('1.0',desk.idea(self.current,row,profile.load()))
        self.tabs.select(0)
        self.app.note('Review the suggestion and add your facts or footage before creating.')
