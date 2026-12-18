import React from 'react';
import {AbsoluteFill,Img,OffthreadVideo,staticFile,useCurrentFrame,spring} from 'remotion';
import {abs,fill,center,clamp,E,S,range,bold} from './design';

const ink='#0a0a0d',paper='#f7f3ea';
const pop=f=>spring({fps:30,frame:Math.max(0,f),config:{mass:.86,stiffness:125,damping:18}});
const rgba=(hex,a)=>hex+Math.round(clamp(a)*255).toString(16).padStart(2,'0');

function Typeset({line,w,h,c,f,light=false,align='center',max=3}){
 const tokens=line.split(/\s+/);
 const lines=[];
 const goal=Math.max(9,Math.ceil(line.length/max));
 for(const t of tokens){
  const tail=lines.length-1;
  if(!lines.length||lines[tail].length+t.length>goal+1)lines.push(t);
  else lines[tail]+=' '+t;
 }
 const longest=Math.max(1,...lines.map(s=>[...s].reduce((v,ch)=>v+('WMW@#'.includes(ch)?.96:'ltiI. ,!'.includes(ch)?.32:/[A-Z0-9]/.test(ch)?.76:.58),0)));
 const size=Math.min(w*.19,w*.94/longest,h*.90/lines.length);
 return <div style={{width:w,height:h,display:'flex',flexDirection:'column',justifyContent:'center',textAlign:align,...bold,fontSize:size,lineHeight:1.02,letterSpacing:'-.047em',color:light?ink:paper}}>
 {lines.map((text,i)=>{
  const a=E((f+3-i*2)/14);
  return <div key={i} style={{overflow:'hidden',paddingBottom:'.09em',marginBottom:'-.09em'}}>
  <div style={{whiteSpace:'nowrap',transform:'translateY('+(1-a)*100+'%)',opacity:clamp(a*1.8),color:i===lines.length-1&&lines.length>1?(light?'#99202d':c):undefined}}>{text}</div></div>
 })}
 </div>;
}

function Orbit({f,c,size}){
 return <svg style={{...abs,width:size,height:size,top:'50%',left:'50%',transform:'translate(-50%,-50%)',overflow:'visible'}} viewBox="-500 -500 1000 1000">
 {range(17,i=><ellipse key={i} rx={474-i*6} ry={235+110*Math.sin(i*.20+f*.013)} transform={'rotate('+(f*.46+i*6.3)+')'} fill="none" stroke={c} opacity={.07+i*.018} strokeWidth={i===12?2:1}/>)}
 {range(4,i=><circle key={i} r={i===0?7:3} cx={430*Math.cos(f*.026+i*1.57)} cy={365*Math.sin(f*.026+i*1.57)} fill={paper}/>)}
 </svg>
}

function Signoff({p,s,f,d}){
 const c=s.accent,w=p.width,h=p.height,m=Math.min(w,h),z=pop(f+1);
 const title=s.line&&s.line.toLowerCase()!==p.brand?.toLowerCase()&&s.line.toLowerCase()!==p.domain?.toLowerCase()?s.line:'';
 return <AbsoluteFill style={{background:ink,...center}}>
 <div style={{...fill,background:'radial-gradient(ellipse at 50% 46%, '+rgba(c,.19)+', transparent 60%)'}}/>
 <div style={{...fill,opacity:.7,transform:'scale('+(.76+.24*z+f*.0009)+')'}}><Orbit c={c} f={f} size={m*1.44}/></div>
 <div style={{...abs,left:0,width:w,top:h*.39,transform:'translateY(-50%) scale('+(.82+.18*z)+')',...center}}>
 {p.logo?<Img src={staticFile(p.logo)} style={{width:Math.min(w*.75,m*.92),height:h*.225,objectFit:'contain',clipPath:'inset(0 '+100*(1-E((f+2)/18))+'% 0 0)'}}/>:
 <Typeset line={p.brand||p.domain||s.line} w={w*.84} h={h*.24} f={f} c={c}/>}</div>
 <div style={{...abs,top:h*.565,...center,flexDirection:'column',width:w,opacity:E((f-5)/12),transform:'translateY('+(1-E((f-5)/16))*24+'px)'}}>
 {title&&<Typeset line={title} w={w*.8} h={h*.105} max={2} f={f-5} c={paper}/>}
 {p.domain&&<div style={{fontFamily:'Heavy',letterSpacing:'-.02em',fontSize:Math.min(m*.064,w*1.28/p.domain.length),color:paper,marginTop:h*.03}}>{p.domain}</div>}
 <div style={{background:c,marginTop:m*.018,height:Math.max(2,m*.004),width:m*.35*E((f-13)/16),boxShadow:'0 0 20px '+c}}/>
 </div>
 </AbsoluteFill>
}

function Identity({p,s,f}){
 const c=s.accent,w=p.width,h=p.height,m=Math.min(w,h),a=pop(f+3);
 return <AbsoluteFill style={{background:ink,overflow:'hidden',...center}}>
  <div style={{...fill,background:'radial-gradient(ellipse at 50% 50%, '+rgba(c,.25)+', transparent 66%)'}}/>
  <svg style={{...abs,width:m*1.35,height:m*1.35,transform:'rotate('+(f*.2)+'deg)'}} viewBox="-500 -500 1000 1000">
   {range(68,i=><path key={i} d={'M 0 -'+(392-(i%4?8:32))+' V -397'} stroke={i%4?paper:c} strokeWidth={i%4?1.4:3} opacity={.6*E((f-i*.22)/11)} transform={'rotate('+i*360/68+')'}/>)}
   {range(5,i=><circle key={i} r={420+15*i} fill="none" stroke={c} opacity={.52-i*.09} pathLength="1" strokeDasharray={E((f+4-i*2)/30)+' 1'} transform={'rotate('+(i*73+f*.4)+')'}/>)}
  </svg>
  <Img src={staticFile(p.logo)} style={{width:m*.79,transform:'scale('+(.48+.52*a+.0006*f)+')',clipPath:'inset(0 '+100*(1-E((f+1)/14))+'% 0 0)'}}/>
  {s.line&&<div style={{...abs,top:h*.66}}><Typeset line={s.line} w={w*.8} h={h*.13} f={f-5} c={c}/></div>}
 </AbsoluteFill>
}

function FileMotion({p,s,f,d}){
 const w=p.width,h=p.height,m=Math.min(w,h),c=s.accent,labels=s.documents;
 const beat=Math.floor(f/15),pulse=Math.exp(-(f%15)/3.4);
 const count=labels.length;
 const n=pop(f+1);
 return <AbsoluteFill style={{background:ink,overflow:'hidden'}}>
  <div style={{...fill,background:'radial-gradient(ellipse at 48% 45%, '+rgba(c,.16)+', transparent 61%)'}}/>
  <div style={{...fill,opacity:.23,transform:'scale(1.16)'}}>
   <OffthreadVideo muted src={staticFile(s.file)} style={{width:w,height:h,objectFit:'cover',filter:'blur(9px)'}}/>
  </div>
  <div style={{...fill,transform:'perspective('+m+'px) rotateX(20deg) rotateZ(-12deg) scale(1.45)',opacity:.24}}>
   {range(17,j=><div key={j} style={{...abs,top:(j*6.5-3)+'%',left:-(m*.24)+f*(j%2?1:-1)*m*.0013,...bold,fontSize:m*.050,whiteSpace:'nowrap',color:j%3?paper:c,opacity:.27}}>
      {range(5,i=><span key={i} style={{marginRight:m*.07}}>{labels[(i+j)%count]}</span>)}
   </div>)}
  </div>
  <div style={{...abs,top:'49%',left:'50%',transform:'translate(-50%,-50%) rotate('+(-4+f/d*6)+'deg)'}}>
   {range(5,j=>{
    const i=4-j,enter=pop(f+1-i*4);
    return <div key={j} style={{...abs,width:m*.82,height:m*.46,borderRadius:m*.034,background:i===0?'#f6f2e9':i%2?'#28272d':c,
     boxShadow:'0 20px 40px #0006',border:'1px solid #ffffff23',transform:'translate(-50%,-50%) translateY('+(-m*.032*i*enter)+'px) rotate('+(-i*6*enter)+'deg) scale('+(.81+.19*n+(.02*pulse))+')',opacity:enter}}>
     {!i&&<><svg viewBox="0 0 100 100" style={{...abs,top:'13%',left:'8%',width:m*.101,height:m*.101}}>
      <path fill={c} d="M13 3h51l24 24v70H13Z"/><path fill="#4b111f" d="M64 3v25h24Z"/><path stroke={paper} strokeWidth="5" d="M28 50h44M28 64h44M28 78h27"/>
     </svg>
     {labels.map((label,k)=>{
      const at=k===0?0:Math.max(15,Math.round((d*k/count)/15)*15);
      const exit=k===count-1?d+8:Math.max(15,Math.round((d*(k+1)/count)/15)*15);
      const a=E((f-at+3)/9),b=E((f-exit+3)/7);
      return <div key={k} style={{...abs,left:'8%',bottom:'23%',...bold,color:ink,fontSize:Math.min(m*.105,m*1.12/label.length),opacity:a*(1-b),transform:'translateY('+((1-a-b)*65)+'%)'}}>{label}</div>
     })}
     <div style={{...abs,left:'8%',bottom:'14%',height:m*.006,width:'84%',background:'#1c192522'}}><div style={{height:'100%',width:(100*f/d)+'%',background:c}}/></div></>}
    </div>
   })}
  </div>
  {range(8,i=><div key={i} style={{...abs,left:w*(.08+i*.115),top:h*.81,width:m*.03,height:m*.005,background:i===beat%8?c:'#ffffff38'}}/>)}
 </AbsoluteFill>
}

// Large isolated details use the original frame as a moving field, with chrome removed.
function Detail({p,s,f,index,d}){
 const w=p.width,h=p.height,c=s.accent,m=Math.min(w,h);
 const flip=index%2===1,n=pop(f+3),cy=s.embedded?.49:flip?.61:.39;
 const focus=s.contentCenter??.5;
 const scale=1.01+.055*f/d+.05*(1-n);
 const videoH=w/s.sourceAspect;
 const y=h*cy-videoH*focus;
 const top=flip?.203:.75;
 const open=E((f+3)/16);
 const y0=h*cy;
 return <AbsoluteFill style={{overflow:'hidden',background:'#09090b'}}>
  <div style={{...abs,width:w,height:videoH,top:y,left:0,transformOrigin:'50% '+focus*100+'%',transform:'scale('+scale+')',
   maskImage:'linear-gradient(to bottom,transparent,black 13%,black 87%,transparent)',opacity:clamp((f+4)/10)}}>
    <OffthreadVideo src={staticFile(s.file)} muted style={{width:'100%',height:'100%'}}/>
  </div>
  <div style={{...fill,background:'radial-gradient(ellipse at 50% '+cy*100+'%,transparent 20%,#07070ae8 63%)'}}/>
  <svg width={w} height={h} style={fill}>
   {range(3,i=><ellipse key={i} cx={w/2} cy={y0} rx={m*(.73+.045*i)} ry={m*(.31+.052*i)} fill="none"
   transform={'rotate('+((flip?-9:9)+Math.sin(f*.052+i)*3)+' '+w/2+' '+y0+')'} pathLength="1" strokeDasharray={open*.42+' .08'} stroke={c} strokeWidth={m*.0019} opacity={.61-i*.17}/>)}
   {range(12,i=><circle key={i} cx={w*(.08+.84*i/11)} cy={h*(flip?.86:.136)} r={m*(i===Math.floor(f/4)%12?.005:.0017)} fill={c}/>)}
  </svg>
  {s.line&&!s.embedded&&<div style={{...abs,top:top*h,left:w*.075,transform:'translateY(-50%)'}}><Typeset line={s.line} w={w*.85} h={h*.25} f={f} c={c} max={3} align={index%3===0?'left':'center'}/></div>}
  <div style={{...abs,top:y0-m*.032,left:(w+m*.22)*open-m*.22,width:m*.18,height:m*.064,background:c,opacity:1-open,filter:'blur(20px)'}}/>
 </AbsoluteFill>
}

export function StoryScene({p,s,index}){
 const f=useCurrentFrame(),d=s.end-s.start,t=f/d;
 const w=p.width,h=p.height,m=Math.min(w,h),wide=w>h*1.2;
 const k=s.look,c=s.accent;
 if(s.documents?.length&&s.file&&!p.captions.length)return <FileMotion p={p} s={s} f={f} d={d}/>;
 if(s.markFocus&&p.logo&&k!=='signature')return <Identity p={p} s={s} f={f}/>;
 if(k==='signature')return <Signoff p={p} s={s} f={f} d={d}/>;
 if(!wide&&s.file&&s.contentHeight<.385&&s.sourceAspect>.48&&s.sourceAspect<.9&&!p.captions.length)return <Detail p={p} s={s} f={f} index={index} d={d}/>;
 const paperScene=['triptych','typecut','stacked'].includes(k);
 const side=['splice','drift','panorama'].includes(k),flip=index%2===1;
 const n=pop(f+2),leave=S((f-d+9)/10);
 const sign=flip?-1:1;
 const availableH=wide?h*.84:h*(p.captions.length?.415:.556);
 const availableW=wide?w*.45:w*(side?.88:.83);
 const ratio=s.sourceAspect||availableW/availableH;
 const imageW=Math.min(availableW,availableH*ratio);
 const imageH=Math.min(availableH,availableW/ratio);
 const cx=wide?w*(flip?.28:.72):w*.5;
 const cy=wide?h*.5:h*(side?(p.captions.length?.515:.60):.365);
 const headingY=wide?h*.5:h*(side?.174:p.captions.length?.672:.78);
 const headingW=wide?w*.405:w*.87;
 const x=wide?w*(flip?.74:.26):w*.5;
 const angle=k==='drift'?sign*(8-11*t):k==='stacked'?sign*(-4+6*t):k==='splice'?sign*(2-3*t):0;
 const bg=paperScene?paper:ink;
 const travel=sign*(1-n)*m*.25;
 const visual={...abs,width:imageW,height:imageH,left:cx-imageW/2,top:cy-imageH/2,
  transform:`perspective(${m*2.4}px) translate3d(${side?travel:0}px,${side?0:travel*.48}px,0) rotateY(${angle*1.5}deg) rotateZ(${angle}deg) scale(${.94+.06*n+.033*t-.03*leave})`};
 const R=m*.035;
 return <AbsoluteFill style={{background:bg,overflow:'hidden'}}>
  <div style={{...fill,background:`radial-gradient(ellipse at ${50+25*Math.sin(f*.027)}% ${side?58:32}%, ${rgba(c,paperScene?.14:.28)}, transparent 65%)`}}/>
  {k==='orbit'&&<div style={{...fill,transform:'translateY('+(cy-h*.5)+'px)'}}><Orbit f={f} c={c} size={m*1.7}/></div>}
  {['splice','typecut'].includes(k)&&<div style={{...abs,top:cy-imageH*.27,width:w*1.7,height:imageH*.53,left:-w*.35,background:c,
   transform:'rotate('+(-12+4*t)+'deg) scaleX('+E((f+4)/18)+')'}}/>}
  {k==='panorama'&&<svg width={w} height={h} style={fill}>{range(18,i=><path key={i} d={`M0 ${cy+i*7} Q${w*.5} ${cy+m*.78*Math.cos(i*.08+f*.04)} ${w} ${cy-i*7}`} stroke={c} fill="none" opacity={.19+i*.025} strokeWidth={m*.0016}/>)}</svg>}
  {['lens','focus'].includes(k)&&<div style={{...abs,left:cx-m*.48,top:cy-m*.48,width:m*.96,height:m*.96,borderRadius:'50%',border:'2px solid '+c,opacity:1-clamp(f/30),transform:'scale('+(.35+E(f/30))+')'}}/>}
  {['lens','focus','drift','stacked'].includes(k)&&<svg width={w} height={h} style={fill}>
   {range(33,i=><path key={i} d={'M '+(cx-m*.82)+' '+(cy+(i-16)*m*.033)+' h '+m*1.64} opacity={.08+.1*Math.sin(f*.02+i*.1)**2} stroke={paperScene?ink:c} strokeWidth={m*.001} strokeDasharray={m*.003+' '+m*.019} strokeDashoffset={f*.82}/>)}
  </svg>}
  <div style={visual}>
   {['stacked','triptych'].includes(k)&&[-1,1].map(i=><div key={i} style={{...fill,borderRadius:R,background:i<0?c:'#24242b',transform:`translateX(${i*(k==='triptych'?13:6)*n}%) rotate(${i*(7-3*t)*n}deg)`,boxShadow:'0 14px 50px #0002'}}/>)}
   <div style={{...fill,borderRadius:R,padding:Math.max(1,m*.0025),background:`conic-gradient(from ${f*3}deg, #ffffff22, ${c}, #ffffff, #ffffff33 36%, #ffffff12 74%, ${c})`,
     boxShadow:'0 28px 70px #0005',clipPath:k==='lens'?'circle('+E((f+4)/17)*80+'% at center)':k==='splice'?'inset(0 '+(1-E((f+4)/14))*100+'% 0 0)':undefined}}>
    <div style={{position:'relative',width:'100%',height:'100%',overflow:'hidden',borderRadius:R-2,background:'#0b0b0e'}}>
    {s.file&&<OffthreadVideo muted src={staticFile(s.file)} style={{width:'100%',height:'100%',objectFit:'contain',transform:'scale('+(1+.016*Math.sin(Math.PI*t))+')'}}/>}
    {k==='focus'&&<div style={{...fill,background:'linear-gradient(110deg,transparent 39%,#ffffff16 48%,transparent 54%)',transform:'translateX('+(-125+260*E(f/38))+'%)'}}/>}
    </div>
   </div>
  </div>
  {s.line&&<div style={{...abs,left:x-headingW/2,top:headingY,transform:'translateY(-50%)'}}>
    <Typeset line={s.line} w={headingW} h={wide?h*.46:h*(p.captions.length?.14:.208)} f={f} c={c} light={paperScene} align={wide||k==='typecut'?'left':'center'}/></div>}
  {p.logo&&!paperScene&&!side&&<Img src={staticFile(p.logo)} style={{...abs,top:h*.026,left:w*.055,width:m*.2,height:m*.063,objectFit:'contain',opacity:.9}}/>}
  {index>0&&f<7&&<div style={{...fill,background:c,opacity:(1-E(f/7))*.42}}/>}
 </AbsoluteFill>
}
