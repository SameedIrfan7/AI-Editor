"""Local opt-in editorial preferences. Drafts and raw media never become training data."""
import json
from pathlib import Path
from .media import write_json

HOME=Path(__file__).resolve().parents[1]/'.cache/creator'
PROFILE=HOME/'profile.json'
DEFAULT={'niche':'Technology and practical tutorials','audience':'India • English',
         'platform':'Instagram','style':'','approved':[]}


def load():
    p=dict(DEFAULT)
    if PROFILE.exists():p.update(json.loads(PROFILE.read_text()))
    return p


def save(values):
    p=load()
    for k in ('niche','audience','platform','style'):
        if k in values:p[k]=' '.join(values[k].split())[:450]
    HOME.mkdir(exist_ok=True,parents=True,mode=0o700)
    write_json(PROFILE,p)


def approve(project):
    p=load()
    sample=dict(designs=[s['look'] for s in project['scenes']][:12],
                pace=round(project['frames']/max(1,len(project['scenes']))/30,2),
                examples=[s['line'] for s in project['scenes'] if s['line']][:3])
    p['approved']=[x for x in p['approved'] if x!=sample][-4:]+[sample]
    HOME.mkdir(exist_ok=True,parents=True,mode=0o700)
    write_json(PROFILE,p)


def preferences():
    p=load()
    if not PROFILE.exists():return ''
    return json.dumps(p,ensure_ascii=False)[:1900]


def clear():
    p=load()
    p['approved']=[]
    HOME.mkdir(exist_ok=True,parents=True,mode=0o700)
    write_json(PROFILE,p)
