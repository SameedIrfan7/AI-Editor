"""Original procedural music for launch and dramatic briefs, independent of any brand."""
import hashlib
import numpy as np
from .director_audio import RATE,TAU,SPF,place


def compose(track,project):
    # All subdivisions are locked to the same frames as the editor's cut grid.
    total=project['frames']
    seed=int.from_bytes(hashlib.sha256(project['brief'].encode()).digest()[:4],'big')
    rng=np.random.default_rng(seed)
    transpose=2**((seed%5-2)/12)
    chords=((0,7,12,15,19,26),(-5,2,7,14,19,22),(-2,5,10,14,17,24),(-7,0,7,12,14,21))
    start_out=project['scenes'][-1]['start'] if len(project['scenes'])>2 else total
    def hz(note):return 73.416*transpose*(2**(note/12))
    def wave(t,note):
        phase=TAU*hz(note)*t
        return np.sin(phase)+.28*np.sin(phase*2.001)+.1*np.sin(phase*3.002)
    env=lambda t,a,r: np.minimum(1,t/a)*np.clip((t[-1]-t)/r,0,1)**2
    for b,frame in enumerate(range(0,total,60)):
        if frame>=start_out:break
        x=frame/total
        chord=chords[b%4]
        rise=min(1,(x+.06)*1.5)
        t=np.arange(round(RATE*3.2))/RATE
        for j,note in enumerate(chord):
            phase=TAU*hz(note)*t
            # Swelling organ fundamentals with slightly detuned, bowed upper voices.
            trem=.09*np.sin((4.2+j*.1)*TAU*t+j)
            tone=(.57*np.sin(phase+trem)+.28*np.sin(phase*1.002)+.22*np.sin(phase*2+.5*trem)
                  +.08*rise*np.sin(phase*3.002)+.09*rise*np.sin(phase*4.003+.1*trem))
            place(track,frame,tone*env(t,.22+j*.065,1.25)*(.072+rise*.032)*(1 if j<3 else .56),(-1)**j*(j+1)*.103)
        place(track,frame,wave(t,chord[0]-12)*env(t,.08,1.5)*.105,0)
        # Sparse felt keys become an interlocking string ostinato as the piece builds.
        pattern=(2,4,3,5,4,3,4,5) if b%2==0 else (3,4,5,4,2,4,3,4)
        for j,k in enumerate(pattern):
            at=frame+round(7.5*j)
            if at>=start_out-9:continue
            if (j%2 and x<.38) or (j%4 and x<.13):continue
            note=chord[k]+12
            phase=TAU*hz(note)*t
            key=wave(t,note)+.12*np.sin(phase*4.008)*np.exp(-4*t)
            key*=env(t,.009,.7)*np.exp(-t*(3.3 if j%2 else 2.12))
            level=(.092 if j%2==0 else .048)*(.76+.5*rise)
            pan=.37*(-1)**(j+b)
            place(track,at,key*level,pan)
            place(track,at+11,key*level*.25,-pan)
            place(track,at+22,key*level*.09,pan)
        for j in range(4):
            at=frame+15*j
            if at>=start_out-12:break
            dur=.42
            tick=np.arange(round(RATE*dur))/RATE
            shell=rng.normal(0,1,len(tick))
            shell=np.diff(shell,prepend=0)*np.exp(-tick*132)*.008
            if x>.12:place(track,at,shell,(-1)**j*.42)
            if (b%2==0 and j==0) or (x>.31 and j==0) or (x>.61 and j==2):
                drum=np.sin(TAU*hz(-7)*t+11*(1-np.exp(-28*t)))
                drum+=.26*np.sin(TAU*hz(0)*t+4*(1-np.exp(-13*t)))
                place(track,at,drum*env(t,.006,.7)*np.exp(-3.75*t)*(.08+.15*rise))
    if start_out<total:
        # Pull back before the final phrase, resolve in open fifths, let the last note ring.
        end=start_out*SPF
        pull=min(end,SPF*18)
        track[end-pull:end]*=np.linspace(1,.21,pull)[:,None]
        track[end:]*=.21
        t=np.arange(len(track)-end)/RATE
        for j,note in enumerate((-12,0,7,12,19,26,36)):
            place(track,start_out,wave(t,note)*env(t,.014+.028*j,min(.9,t[-1]+.001))*
                  (.121 if j<3 else .071)*np.exp(-t*(.22+.11*j)),(-1)**j*j*.107)
    # Cross-channel early reflections preserve the center while broadening the upper register.
    for ms,amount in [(41,.13),(71,.082),(143,.065),(227,.047)]:
        offset=round(ms*RATE*.001)
        if offset<len(track):track[offset:]+=track[:-offset,::-1]*amount
    track[:]=np.tanh(track*1.2)
    rms=float(np.sqrt(np.mean(track**2)))
    track*=min(3,.134/max(.001,rms))
