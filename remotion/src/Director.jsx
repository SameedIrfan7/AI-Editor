import React from 'react';
import {StoryScene} from './Story';
import {AbsoluteFill,Audio,Img,OffthreadVideo,Sequence,staticFile,useCurrentFrame,spring,Easing} from 'remotion';
import {Fonts,Emulsion,clamp,E,S,range,center,fill,abs,bold} from './design';

const smooth=Easing.bezier(.18,.8,.24,1);
const pop=f=>spring({frame:Math.max(f,0),fps:30,config:{mass:.7,stiffness:165,damping:17}});
const rotate=([x,y,z],a,b,c)=>{
 const u=x*Math.cos(a)+z*Math.sin(a),v=z*Math.cos(a)-x*Math.sin(a);
 const w=y*Math.cos(b)-v*Math.sin(b);
 return [u*Math.cos(c)-w*Math.sin(c),u*Math.sin(c)+w*Math.cos(c),v*Math.cos(b)+y*Math.sin(b)];
};
function Sculpture({mesh,f,color,look}){
 const rgb=[1,3,5].map(i=>parseInt(color.slice(i,i+2),16));
 const points=mesh.points.map(([x,y,z],i)=>rotate([x,y*(1+.08*Math.sin(f*.06+i*.003)),z],
    f*.024+1.2+(1-E(f/27))*.75,.31+.17*Math.sin(f*.045),-.32+.08*Math.sin(f*.032)));
 const faces=mesh.faces.map(face=>{
  const vs=face.map(i=>points[i]);
  const [a,b,c]=vs;
  const [x,y,z]=b.map((v,i)=>v-a[i]),[u,v,w]=c.map((v,i)=>v-a[i]);
  const n=[y*w-z*v,z*u-x*w,x*v-y*u];
  const [nx,ny,nz]=n.map(v=>v/Math.hypot(...n));
  if(nz*(4-a[2])-nx*a[0]-ny*a[1]<0)return null;
  const l=Math.max(0,-.54*nx-.72*ny+.43*nz);
  const glint=Math.max(0,-.33*nx-.44*ny+.835*nz)**18;
  const shade='rgb('+rgb.map(c=>Math.min(255,c*(.22+.8*l)+170*glint+24*(1-nz)**2)).join(',')+')';
  return {z:vs.reduce((sum,p)=>sum+p[2],0),shade,pts:vs.map(([x,y,z])=>[x*4/(4-z),y*4/(4-z)].join(',')).join(' ')};
 }).filter(Boolean).sort((a,b)=>a.z-b.z);
 return <svg viewBox="-1.42 -1.42 2.84 2.84" style={{width:'100%',height:'100%',overflow:'visible'}}>
  {faces.map((p,i)=><polygon key={i} points={p.pts} fill={p.shade} stroke={color} strokeOpacity=".47" strokeWidth=".004"/>)}
 </svg>;
}
function Motif({p,f,s,d}){
 const c=s.accent,k=s.look;
 const size=Math.min(p.width*.95,p.height*.65);
 const paper=k==='paper';
 return <AbsoluteFill style={{...center,background:paper?'#edeae1':'#090a10'}}>
 <div style={{...fill,background:'radial-gradient(ellipse at '+(45+13*Math.sin(f*.029))+'% 42%, '+c+'42,transparent 59%)'}}/>
 <div style={{...abs,top:p.height*.36,left:p.width*.5,width:size,height:size,
  transform:'translate(-50%,-50%) scale('+(.76+.24*pop(f+2)+.055*f/d)+')'}}>
  {['mesh','stack','reveal'].includes(k)?<Sculpture mesh={p.mesh} f={f} color={c} look={k}/>:
   <svg style={{width:'100%',height:'100%',overflow:'visible'}} viewBox="-500 -500 1000 1000">
    {k==='wave'||k==='split'?range(42,i=><path key={i} d={`M-1100 ${110+i*5} C-250 ${-720+i*15+160*Math.cos(f*.04+i*.05)} 260 ${540-i*23+180*Math.sin(f*.035)} 1100 -220`} fill="none" stroke={c} strokeWidth={i%7?1.7:4} opacity={.24+i*.014}/>):
     range(34,i=><ellipse key={i} rx={335-i*.64} ry={85+186*Math.sin(i*.032+f*.009)**2}
      transform={`rotate(${f*.63+i*(k==='kinetic'?5:2.3)})`} stroke={paper?'#141824':c} strokeWidth={i%6?1.5:3.2} opacity={.16+.72*i/34} fill="none"/>)}
    <circle r={12} cx={300*Math.cos(f*.05)} cy={244*Math.sin(f*.05)} fill={paper?'#111':'white'} style={{filter:'drop-shadow(0 0 14px '+c+')'}}/>
   </svg>}
  <div style={{...fill,borderRadius:'50%',border:'2px solid '+c,opacity:(1-clamp(f/23))*.8,transform:'scale('+(.22+1.3*E(f/24))+')'}}/>
 </div>
 </AbsoluteFill>;
}

function Media({name,fit='contain',alpha=false,style={}}){
 const props={src:staticFile(name),style:{...fill,width:'100%',height:'100%',objectFit:fit,...style}};
 return /\.(mp4|mov)$/.test(name)?<OffthreadVideo {...props} muted transparent={alpha}/>:<Img {...props}/>;
}
function Hero({s,p,f,d,last}){
 const words=s.line.split(/\s+/),lines=[];
 let line='';
 const goal=Math.max(9,Math.ceil(s.line.length/(p.width>p.height?2:3)));
 for(const w of words){
  if(line&&line.length+w.length>goal+2){lines.push(line);line=''}
  line+=(line?' ':'')+w;
 }
 lines.push(line);
 const size=Math.min(p.width*.124,p.height*.135,p.width*.82/(Math.max(...lines.map(x=>x.length))*.66),p.height*.37/lines.length);
 const light=s.look==='paper'&&!s.file;
 const lead=light?'#161925':'white';
 return <>{last&&p.logo&&<Media name={p.logo} style={{left:'30%',width:'40%',top:'15%',height:'24%',transform:'scale('+pop(f)+')'}}/>}
 <div style={{...abs,left:'4%',width:'92%',top:p.narrated?'59%':'70%',transform:'translateY(-50%)',textAlign:'center',...bold,fontSize:size,lineHeight:1.03,
  color:lead,textShadow:light?'none':'0 .04em .4em #02010899'}}>
 {lines.map((line,i)=>{
  const z=smooth(clamp((f+3-i*2)/13));
  return <div key={i} style={{opacity:z,transform:'translateY('+(1-z)*.6+'em)',color:i===lines.length-1&&!light?s.accent:lead,whiteSpace:'nowrap'}}>{line}</div>
 })}
 </div></>;
}

function Caption({cap,f,p,index}){
 const prev=p.captions[index-1],next=p.captions[index+1];
 const a=Math.max(cap.start-4,prev?Math.floor((prev.end+cap.start)/2):0);
 const b=Math.min(cap.end+6,next?Math.floor((cap.end+next.start)/2):p.frames);
 if(f<a||f>=b)return null;
 const fadeIn=clamp((f-a+1)/Math.max(1,cap.start-a+1));
 const fadeOut=clamp((b-f)/Math.max(1,b-cap.end+1));
 const n=cap.words.map(w=>w.text).join(' ').length;
 const size=Math.min(p.width*.064,p.height*.069,p.width*.85/Math.max(1,n*.61));
 return <div style={{...abs,width:'100%',top:'76%',...center,opacity:Math.min(fadeIn,fadeOut),
    transform:`translateY(${size*(.44*(1-pop(f-a+1))-.6*(1-fadeOut))}px)`}}>
  <div style={{display:'flex',alignItems:'baseline',gap:'.24em',...bold,fontSize:size,letterSpacing:'-.022em',
    textShadow:'0 .04em .1em #000,0 .07em .25em #000',background:'radial-gradient(ellipse,#030409aa,transparent 72%)',padding:'.25em .55em',whiteSpace:'nowrap'}}>
   {cap.words.map((w,i)=>{
    const on=w.start<=f&&f<w.end;
    return <span key={i} style={{color:on?cap.color:'#fff',transform:on?'translateY(-.065em) scale('+(1.05+.045*Math.exp(-(f-w.start)/2))+')':'none'}}>{w.text}</span>})}
  </div>
 </div>;
}
function Scene({p,s,index}){
 const f=useCurrentFrame(),d=s.end-s.start;
 const k=s.look,c=s.accent;
 const wipe=E(f/9);
 const host=p.clips.length>0;
 const backdrop=host&&p.presenter;
 const insert=host&&!backdrop;
 const [cue,stop]=insert?(s.window||[Math.floor(d*.23),Math.floor(d*.83)]):[0,d];
 const open=E((f-cue)/8)*S((stop-f)/6);
 const portrait=p.height>p.width;
 const card=k==='spotlight'||insert||k==='split';
 const progress=clamp(f/d);
 const shape=['inset(0 '+100*(1-wipe)+'% 0 0)','circle('+wipe*85+'% at center)','inset('+50*(1-wipe)+'% 0)','inset(0 0 0 '+100*(1-wipe)+'%)',
   'inset(0 '+50*(1-wipe)+'%)','inset('+100*(1-wipe)+'% 0 0 0)','inset(0 0 '+100*(1-wipe)+'% 0)','inset(0 0 0 0)'][index%8];
 return <AbsoluteFill style={{overflow:'hidden',clipPath:!host&&index?shape:undefined}}>
  {!insert&&<Motif p={p} f={f} s={s} d={d}/>}
  {s.file&&f>=cue&&f<stop&&<div style={{...abs,...(card&&!backdrop?{left:insert?(portrait?'14%':'5%'):'7%',width:insert?(portrait?'72%':'34%'):'86%',top:insert?(portrait?'47%':'21%'):'8%',height:insert?(portrait?'25%':'45%'):'46%',borderRadius:p.width*.026,
     padding:Math.max(2,p.width*.003),background:`conic-gradient(from ${f*5}deg,#ffffff11,${c},white,#ffffff22 38%,#ffffff15 72%,${c})`,
     boxShadow:'0 24px 100px #020509aa',transform:'translateY('+(1-open)*12+'%) scale('+(.9+.1*open)+')'}:fill),
     opacity:insert?open:1}}>
    <div style={{position:'relative',overflow:'hidden',width:'100%',height:'100%',borderRadius:'inherit',background:'#0c0d13'}}>
    <Media name={s.file} fit="cover" style={{filter:backdrop?'brightness(.67) blur(3px)':'brightness(.52) blur(18px)',transform:'scale(1.18)'}}/>
    {!backdrop&&<Media name={s.file} fit={card?'contain':'cover'} style={{transform:'scale('+(1+.045*progress)+')'}}/>}
    </div></div>}
  {insert&&!s.file&&index>0&&<div style={{...abs,left:'5%',top:'6%',width:'90%',height:'16%',opacity:open,transform:'translateY('+((1-open)*25)+'%)',...center}}>
    <svg viewBox="0 0 600 100" style={{width:'100%',height:'100%'}}>{range(14,i=><path key={i} d={`M 40 ${44+i*2} Q 190 ${-30+i*6+30*Math.sin(f*.08)} 300 50 T 560 ${45+i*1.5}`} fill="none" stroke={c} strokeWidth="1.3" opacity=".68"/>)}</svg>
  </div>}
  {host&&p.logo&&index===p.scenes.length-1&&<Media name={p.logo} style={{left:'69%',width:'24%',top:'5%',height:'10%',opacity:pop(f)}}/>}
  {!host&&<><div style={{...fill,background:k==='paper'&&!s.file?'none':'linear-gradient(transparent 29%,#06071155 53%,#05060de0 92%)'}}/>
   <Hero s={s} p={p} f={f} d={d} last={index===p.scenes.length-1}/></>}
  {index>0&&f<9&&<div style={{...fill,background:c,opacity:.13*(1-wipe)}}/>}
 </AbsoluteFill>
}

export function Director({project:p}){
 const f=useCurrentFrame();
 if(!p)return <AbsoluteFill style={{...center,background:'#080913',color:'white'}}>AI Editor · vlog create</AbsoluteFill>;
 const clips=p.clips.map(clip=><Sequence key={clip.start} from={clip.start} durationInFrames={clip.frames}>
  <Media name={clip.file} alpha={p.presenter}/></Sequence>);
 return <AbsoluteFill style={{background:'#07080e',overflow:'hidden',fontFamily:'Body'}}>
 <Fonts/>
 {!p.presenter&&clips}
 {p.scenes.map((s,i)=><Sequence key={i} from={s.start} durationInFrames={s.end-s.start} name={s.line}>
   {p.story?<StoryScene p={p} s={s} index={i}/>:<Scene p={p} s={s} index={i}/>}</Sequence>)}
 {p.presenter&&clips}
 <Emulsion/>
 {p.captions.length>0&&<div style={{...fill,background:'linear-gradient(transparent 58%,#04051177 79%,transparent 96%)'}}/>}
 {p.captions.map((cap,index)=>f>=cap.start-4&&f<cap.end+6?<Caption key={index} cap={cap} p={p} f={f} index={index}/>:null)}
 <Audio src={staticFile('mix.wav')}/>
 </AbsoluteFill>;
}
