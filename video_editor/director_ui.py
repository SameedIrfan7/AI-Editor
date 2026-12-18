"""Desktop controls for the same local, cancellable CLI workflow."""
from datetime import datetime
import json
import os
from pathlib import Path
import queue
import signal
import subprocess
import threading
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk
from .director import ROOT,validate_project
from .media import write_json

BG='#11151c'
PANEL='#202632'
INK='#f2f5fa'
QUIET='#acb8ca'
MINT='#93f4cf'


class Studio:
    def __init__(self,window):
        self.window=window
        window.title('AI Editor   /   Studio')
        window.configure(bg=BG)
        window.geometry('955x750')
        window.minsize(845,705)
        style=ttk.Style()
        style.theme_use('clam')
        style.configure('.',background=BG,foreground=INK,font=('Sans',10))
        style.configure('TButton',background=PANEL,borderwidth=0,padding=(12,7))
        style.map('TButton',background=[('active','#384252')],foreground=[('disabled','#748298')])
        style.configure('Go.TButton',background=MINT,foreground=BG,font=('Sans',10,'bold'))
        style.map('Go.TButton',background=[('active','#d0ffef')])
        style.configure('TCheckbutton',indicatorbackground=PANEL,indicatorforeground=MINT)
        style.map('TCheckbutton',background=[('active',BG)])
        style.configure('TEntry',fieldbackground=PANEL,foreground=INK,insertcolor=INK,borderwidth=0,padding=6)
        style.configure('TCombobox',fieldbackground=PANEL,foreground=INK,arrowcolor=MINT,background=PANEL,padding=5)
        style.map('TCombobox',fieldbackground=[('readonly',PANEL)],foreground=[('readonly',INK)])
        style.configure('TNotebook',borderwidth=0)
        style.configure('TNotebook.Tab',padding=(14,8),background=PANEL)
        style.map('TNotebook.Tab',background=[('selected',MINT)],foreground=[('selected',BG)])
        style.configure('Treeview',fieldbackground=PANEL,background=PANEL,foreground=INK,rowheight=27)
        style.configure('Treeview.Heading',background=BG,foreground=QUIET)
        self.process=None
        self.messages=queue.Queue()
        self.files={key:[] for key in ('media','assets','music','logo')}
        self.directory=None
        self.project=None
        self.accent='auto'
        self.flags={}
        main=ttk.Frame(window,padding=(20,12))
        main.pack(fill='both',expand=True)
        head=ttk.Frame(main)
        head.pack(fill='x',pady=(0,12))
        ttk.Label(head,text='AI Editor',font=('Sans',21,'bold')).pack(side='left')
        ttk.Label(head,text='LOCAL   /   Qwen  ·  Whisper  ·  Remotion',foreground=MINT).pack(side='right')
        self.tabs=ttk.Notebook(main)
        self.tabs.pack(fill='both',expand=True)
        create=ttk.Frame(self.tabs,padding=(2,12))
        revise=ttk.Frame(self.tabs,padding=(2,12))
        self.tabs.add(create,text='Create a film')
        self.tabs.add(revise,text='Refine a project')
        create.columnconfigure(1,weight=1)
        how=ttk.Frame(create)
        how.grid(row=0,column=0,columnspan=4,sticky='ew')
        self.mode=tk.StringVar(value='Topic or raw footage')
        ttk.Combobox(how,textvariable=self.mode,values=['Topic or raw footage','Rebuild one video'],state='readonly',width=22).pack(side='left')
        ttk.Label(how,text='  Paste your idea or add footage below.',foreground=QUIET).pack(side='left')
        self.ask=tk.BooleanVar()
        ttk.Checkbutton(how,text='Ask before rendering',variable=self.ask).pack(side='right')
        self.brief=tk.Text(create,height=3,wrap='word',padx=12,pady=9,bg=PANEL,fg=INK,insertbackground=INK,relief='flat',font=('Sans',11))
        self.brief.grid(row=1,column=0,columnspan=4,sticky='ew',pady=(6,9))
        self.names={}
        for row,(key,label,empty) in enumerate([('media','Your videos','Optional • keeps original speech'),('assets','Related visuals','Photos or clips for Qwen to match'),
                  ('music','Music','Original instrumental'),('logo','Logo','PNG or simple SVG · auto-detect on rebuild')],2):
            ttk.Button(create,text=label,command=lambda k=key:self.pick(k)).grid(row=row,column=0,sticky='ew',pady=2)
            self.names[key]=tk.StringVar(value=empty)
            ttk.Label(create,textvariable=self.names[key],foreground=QUIET).grid(row=row,column=1,sticky='w',padx=10)
            if key in ('media','assets'):
                ttk.Button(create,text='Folder',command=lambda k=key:self.pick(k,True)).grid(row=row,column=2)
            ttk.Button(create,text='Clear',command=lambda k=key,e=empty:self.set_files(k,[],e)).grid(row=row,column=3,padx=6)
        opts=ttk.Frame(create)
        opts.grid(row=6,column=0,columnspan=4,sticky='ew',pady=12)
        self.aspect=tk.StringVar(value='auto')
        self.voice=tk.StringVar(value='off')
        self.seconds=tk.StringVar()
        for label,var,choices in [('Format',self.aspect,['auto','9:16','16:9','1:1']),('Voice for brief',self.voice,['off','mine','kokoro','slt','rms'])]:
            ttk.Label(opts,text=label).pack(side='left')
            ttk.Combobox(opts,textvariable=var,values=choices,width=6,state='readonly').pack(side='left',padx=(7,17))
        ttk.Label(opts,text='Seconds').pack(side='left')
        ttk.Entry(opts,textvariable=self.seconds,width=6).pack(side='left',padx=(7,17))
        self.color=ttk.Button(opts,text='Accent · auto',command=self.choose_color)
        self.color.pack(side='left')
        ttk.Button(opts,text='Auto',command=lambda:self.set_color('auto')).pack(side='left',padx=5)
        options=ttk.Frame(create)
        options.grid(row=7,column=0,columnspan=4,sticky='w')
        for i,(name,label) in enumerate([('captions','Float captions and highlight spoken words'),('presenter','Replace the presenter background'),
                                         ('generate','Generate missing stills locally (slow)'),('no-score','Keep only voice or source audio')]):
            self.flags[name]=tk.BooleanVar(value=name=='captions')
            ttk.Checkbutton(options,text=label,variable=self.flags[name]).grid(row=i//2,column=i%2,sticky='w',padx=(0,26),pady=4)
        ttk.Label(create,text='Blank seconds keeps all footage. For a narrated topic, choose “mine” to use your saved voice.',foreground=QUIET).grid(row=8,column=0,columnspan=4,sticky='w',pady=5)
        top=ttk.Frame(revise)
        top.pack(fill='x')
        ttk.Button(top,text='Open project folder',command=self.load).pack(side='left')
        ttk.Label(top,text='  Double-click a word or scene to edit it.',foreground=QUIET).pack(side='left')
        self.table=ttk.Treeview(revise,columns=('type','frames','text','look'),show='headings')
        for key,label,width in [('type','Layer',95),('frames','30 fps • start / end',165),('text','Text',330),('look','Style / accent',120)]:
            self.table.heading(key,text=label)
            self.table.column(key,width=width)
        bar=ttk.Scrollbar(revise,command=self.table.yview)
        self.table.configure(yscrollcommand=bar.set)
        bar.pack(side='right',fill='y',pady=10)
        self.table.pack(fill='both',expand=True,pady=10)
        self.table.bind('<Double-1>',self.edit)
        from .studio_tools import Tools
        self.tools=Tools(self)
        ttk.Button(top,text='Remember style',command=self.tools.remember).pack(side='right')
        actions=self.actions=ttk.Frame(main)
        actions.pack(fill='x',pady=(8,10))
        self.go=ttk.Button(actions,text='Create video',style='Go.TButton',command=self.start)
        self.go.pack(side='left')
        self.tabs.bind('<<NotebookTabChanged>>',self.tab_changed)
        self.stop=ttk.Button(actions,text='Cancel',state='disabled',command=self.cancel)
        self.stop.pack(side='left',padx=7)
        for name,label in [('draft','Draft'),('frames-zip','Stills ZIP')]:
            self.flags[name]=tk.BooleanVar()
            ttk.Checkbutton(actions,text=label,variable=self.flags[name]).pack(side='left',padx=6)
        self.review=ttk.Button(actions,text='Review film',state='disabled',command=lambda:self.open('review.html'))
        self.review.pack(side='right')
        self.folder=ttk.Button(actions,text='Open output',state='disabled',command=lambda:self.open(''))
        self.folder.pack(side='right',padx=6)
        self.log=tk.Text(main,height=4,bg='#090d12',fg=MINT,font=('Monospace',9),padx=10,pady=8,relief='flat',wrap='word')
        self.log.pack(fill='x')
        self.note('Ready. Files stay on this laptop. Local inference may take several minutes.')
        window.protocol('WM_DELETE_WINDOW',self.close)
        window.after(150,self.poll)

    def tab_changed(self,event=None):
        tab=self.tabs.index('current')
        if tab<2:
            self.go.config(text='Rebuild' if tab else 'Create video')
        if tab<2 or self.process:
            self.actions.pack(fill='x',pady=(8,10),before=self.log)
        else:self.actions.pack_forget()

    def proposal(self):
        if not self.process or self.process.poll() is not None:return
        folder=self.directory
        try:
            p=json.loads((folder/'director.json').read_text())
            validate_project(p)
            rows=json.loads((folder/'observations.json').read_text())
            notes=[f"{p['frames']/30:.1f} seconds   ·   {len(rows)} visual samples   ·   {len(p['captions'])} caption groups"]
            if p.get('domain'):notes.append('Closing destination  '+p['domain'])
            if p.get('logo'):notes.append('Local logo included.')
            elif p.get('story'):notes.append('No matching logo file. Supply one if the brand mark is essential.')
            if p.get('speech') and not p['captions'] and p.get('caption_request'):notes.append('No English speech recognized. Check the source audio.')
            if p.get('synthetic_voice'):notes.append('Narration uses Kokoro.' if p.get('voice_engine')=='kokoro' else 'Narration uses your enrolled voice.')
            notes.extend(f"{s['start']/30:5.1f}s    {s['line'] or 'Visual only'}   /   {s['look']}" for s in p['scenes'][:9])
            if len(p['scenes'])>9:notes.append('More scenes are available in Refine.')
            notes.append('Render this version? Choose No to inspect the full plan and change the wording or graphics in Refine.')
            yes=messagebox.askyesno('Qwen’s proposal','\n\n'.join(['\n'.join(notes[:-1]),notes[-1]]))
            if not yes:
                self.project=folder
                self.data=p
                self.refresh()
                self.tabs.select(1)
            self.process.stdin.write('yes\n' if yes else 'no\n')
            self.process.stdin.flush()
        except (ValueError,KeyError,OSError) as exc:
            self.note(str(exc))
            self.cancel()

    def note(self,text):
        self.log.config(state='normal')
        self.log.insert('end',text.strip()+'\n')
        self.log.see('end')
        self.log.config(state='disabled')

    def set_color(self,value):
        self.accent=value
        self.color.config(text='Accent · '+value)

    def choose_color(self):
        value=colorchooser.askcolor(title='Spoken word color')[1]
        if value:self.set_color(value)

    def set_files(self,key,files,label):
        self.files[key]=files
        self.names[key].set(label)

    def pick(self,key,folder=False):
        if folder:
            path=filedialog.askdirectory()
            files=[path] if path else []
        else:
            files=list(filedialog.askopenfilenames()) if key in ('media','assets') else [filedialog.askopenfilename()]
        if files and files[0]:
            self.set_files(key,files,Path(files[0]).name[:38]+(f'  +{len(files)-1}' if len(files)>1 else ''))

    def load(self):
        path=filedialog.askdirectory(initialdir=ROOT/'out')
        if not path:return
        try:
            p=json.loads((Path(path)/'director.json').read_text())
            validate_project(p)
        except (OSError,ValueError,KeyError,TypeError) as e:
            messagebox.showerror('Choose a Studio output folder',str(e))
            return
        self.project=Path(path)
        self.data=p
        self.refresh()

    def refresh(self):
        self.table.delete(*self.table.get_children())
        for i,s in enumerate(self.data['scenes']):
            self.table.insert('','end',iid=f's:{i}',values=('Scene',f"{s['start']} / {s['end']}",s['line'],s['look']))
        for i,c in enumerate(self.data['captions']):
            for j,w in enumerate(c['words']):
                self.table.insert('','end',iid=f'w:{i}:{j}',values=('Word',f"{w['start']} / {w['end']}",w['text'],c['color']))

    def edit(self,event):
        from .director_plan import STYLES
        from copy import deepcopy
        row=self.table.identify_row(event.y)
        if not row:return
        parts=row.split(':')
        p=deepcopy(self.data)
        if p.get('story'):
            from .story import TREATMENTS
            STYLES=TREATMENTS
        scene=parts[0]=='s'
        item=p['scenes'][int(parts[1])] if scene else p['captions'][int(parts[1])]
        if scene and p.get('story') and not item.get('file'):STYLES=('signature',)
        entry=item if scene else item['words'][int(parts[2])]
        box=tk.Toplevel(self.window)
        box.title('Edit scene' if scene else 'Edit spoken word')
        box.configure(bg=BG,padx=18,pady=16)
        fields={}
        for key in (['line','look','accent'] if scene else ['text','start','end','color']):
            ttk.Label(box,text=key.title()).pack(anchor='w')
            fields[key]=tk.StringVar(value=item[key] if key=='color' else entry[key])
            widget=ttk.Combobox(box,values=STYLES,state='readonly',textvariable=fields[key]) if key=='look' else ttk.Entry(box,width=40,textvariable=fields[key])
            widget.pack(fill='x',pady=(2,10))
        def save():
            try:
                for key,var in fields.items():
                    if key=='color':item[key]=var.get()
                    else:entry[key]=int(var.get()) if key in ('start','end') else var.get()
                if not scene:item.update(start=item['words'][0]['start'],end=item['words'][-1]['end'])
                validate_project(p)
            except ValueError as e:
                messagebox.showerror('Check the timing or color',str(e),parent=box)
                return
            self.data=p
            self.refresh()
            self.table.see(row)
            box.destroy()
        ttk.Button(box,text='Apply to new version',command=save).pack()
        box.grab_set()

    def start(self):
        if self.process:return
        rebuild=self.tabs.index('current')
        if rebuild>1:return
        if rebuild and not self.project:return self.load()
        out=ROOT/'out'/('Studio-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
        args=[str(ROOT/'vlog'),'rebuild' if rebuild else 'create','--out',str(out)]
        if rebuild:
            args+=['--project',str(self.project)]
            changes=ROOT/'.cache/vlog/director'/('corrections-'+out.name+'.json')
            changes.parent.mkdir(parents=True,exist_ok=True)
            write_json(changes,self.data)
            args+=['--corrections',str(changes)]
        else:
            reference=self.mode.get()=='Rebuild one video'
            if reference:
                if len(self.files['media'])!=1 or not Path(self.files['media'][0]).is_file():
                    return self.note('Choose a single finished video using Your videos.')
                if self.files['assets'] or self.flags['presenter'].get() or self.flags['generate'].get() or self.seconds.get().strip():
                    return self.note('Rebuild keeps the original duration. Clear Seconds, Related visuals, Generate and Replace background.')
            if self.ask.get():args+=['--review-plan']
            if self.files['music'] and self.flags['no-score'].get():
                return self.note('Clear the selected music or uncheck Keep only voice or source audio.')
            if self.files['media'] and self.voice.get()!='off':
                return self.note('Set Voice for brief to off to preserve the voice in your videos.')
            if self.flags['presenter'].get() and not self.files['media']:
                return self.note('Choose your presenter video to replace its background.')
            brief=self.brief.get('1.0','end').strip()
            if not (brief or self.files['media']):return self.note('Add a brief or select your videos.')
            args+=['--brief='+brief,'--voice',self.voice.get(),'--aspect',self.aspect.get(),'--accent',self.accent]
            if self.seconds.get().strip():args+=['--duration',self.seconds.get().strip()]
            for key,files in self.files.items():
                for path in files:args+=['--reference' if reference and key=='media' else '--'+key,path]
            for key in ('generate','presenter','no-score'):
                if self.flags[key].get():args+=['--'+key]
            if not self.flags['captions'].get():args+=['--no-captions']
        for key in ('draft','frames-zip'):
            if self.flags[key].get():args+=['--'+key]
        self.directory=out
        self.started=datetime.now()
        self.go.config(state='disabled')
        self.review.config(state='disabled')
        self.folder.config(state='disabled')
        self.stop.config(state='normal')
        self.process=subprocess.Popen(args,cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',start_new_session=True)
        def read(proc):
            for line in proc.stdout:self.messages.put(line)
            self.messages.put(proc.wait())
        threading.Thread(target=read,args=(self.process,),daemon=True).start()

    def poll(self):
        while not self.messages.empty():
            msg=self.messages.get()
            if callable(msg):msg()
            elif isinstance(msg,str):
                if msg.strip()=='STUDIO_PLAN_READY':self.proposal()
                else:self.note(msg)
            else:
                self.process=None
                self.go.config(state='normal')
                self.stop.config(state='disabled')
                if self.directory.exists():self.folder.config(state='normal')
                self.tab_changed()
                if msg==0:
                    if (self.directory/'review.html').exists():self.review.config(state='normal')
                elif msg<0:self.note('Cancelled. Original files are unchanged.')
                else:self.note('Stopped. Check the message above.')
        if self.process:
            elapsed=int((datetime.now()-self.started).total_seconds())
            self.window.title(f'AI Editor   /   Working   {elapsed//60:02}:{elapsed%60:02}')
        else:self.window.title('AI Editor   /   Studio')
        self.window.after(150,self.poll)

    def cancel(self):
        if self.process and self.process.poll() is None:
            try:os.killpg(self.process.pid,signal.SIGTERM)
            except ProcessLookupError:pass

    def close(self):
        if self.process and not messagebox.askyesno('Stop rendering?', 'Cancel the running job and close Studio?'):return
        self.tools.stop()
        if self.tools.mic:
            self.tools.record_toggle()
            self.note('Saving the dry recording. Close again when the microphone is off.')
            return
        if self.tools.busy:return self.note('Finishing the voice export. Close when it is saved.')
        self.cancel()
        self.window.destroy()

    def open(self,name):
        if self.directory and (self.directory/name).exists():subprocess.Popen(['xdg-open',str(self.directory/name)])


def launch():
    window=tk.Tk()
    Studio(window)
    window.mainloop()
