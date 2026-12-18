import React from 'react';
import {AbsoluteFill,staticFile,delayRender,continueRender,cancelRender,useCurrentFrame,random} from 'remotion';
export const W=1080,H=1920,red='#fd253d',paper='#f2eee2',black='#0c0c0e';
export const abs={position:'absolute'},fill={...abs,inset:0},center={display:'flex',alignItems:'center',justifyContent:'center'};
export const clamp=x=>Math.min(1,Math.max(x,0)), E=x=>1-(1-clamp(x))**4,S=x=>{const p=clamp(x);return p*p*(3-2*p)},range=(n,fn)=>Array.from({length:n},(_,i)=>fn(i));
export const beat=(f,n=15)=>Math.exp(-(f%n)/3.5);
export const mono={fontFamily:'Mono',letterSpacing:1},bold={fontFamily:'Heavy',letterSpacing:'-.045em'},title={fontFamily:'Poster',lineHeight:1,letterSpacing:'-.042em'},serif={fontFamily:'Poet',letterSpacing:'-.055em',lineHeight:1.04};
export function Fonts(){
 const [wait]=React.useState(()=>delayRender('Loading the local typefaces'));
 React.useEffect(()=>{let active=true;Promise.all([['Poster','title.otf'],['Poet','italic.otf'],['Heavy','Lato-Black.ttf'],['Body','Lato-Regular.ttf'],['Mono','mono.ttf']].map(async ([face,file])=>{
  const font=await new FontFace(face,'url('+staticFile('fonts/'+file)+')').load();document.fonts.add(font);
 })).then(()=>{if(active)continueRender(wait)}).catch(cancelRender);return()=>{active=false}},[wait]);
 return null;
}
export const grain='url('+staticFile('grain.png')+')';
export function Emulsion(){const f=useCurrentFrame();return <>
 <div style={{...fill,background:'radial-gradient(ellipse 80% 68% at 48% 48%, transparent 43%, rgba(5,1,2,.13) 76%, rgba(5,1,2,.4))'}}/>
 <div style={{...fill,backgroundImage:grain,backgroundPosition:(f*163%512)+'px '+(f*57%512)+'px',opacity:.063,mixBlendMode:'overlay'}}/>
 </>}
export function Line({text,f=30,delay=0,x=0,y,w=1080,size=160,style=title,color=paper,align='center',sx=1,rotate=0,blur=0}){
 const p=E((f-delay)/14);return <div style={{...abs,top:y,left:x,width:w,height:size*1.29,overflow:'hidden',transform:'rotate('+rotate+'deg)'}}>
 <div style={{...style,fontSize:size,textAlign:align,transformOrigin:align+' center',whiteSpace:'nowrap',color,opacity:clamp(p*2),transform:'translateY('+((1-p)*105)+'%) scaleX('+sx+')',filter:blur?'blur('+blur+'px)':undefined}}>{text}</div></div>
}
export function Logo({width=800,dark=false,icon=false,progress=1,solid=false}){
 const white=dark?black:paper,accent=solid?white:red,p=clamp(progress);
 return <svg style={{display:'block',overflow:'visible'}} viewBox={icon?'17 7 104 118':'17 5 378 122'} width={width} fill="none">
 <g stroke={white} strokeWidth="9" strokeLinejoin="miter" strokeDasharray={260} strokeDashoffset={260*(1-p)}><path d="M76 22L30 68v10h68M76 22v92" /></g>
 <path fill={accent} d="M94 63l24 15-24 15zM76 9l11 11-11 11-11-11z"/><path fill={white} d="M30 62l11 11-11 11-11-11zM76 101l11 11-11 11-11-11z"/>
 {!icon&&<g transform="translate(130 22)" opacity={clamp(p*2)}><g strokeWidth="8" strokeLinejoin="miter" strokeLinecap="square"><path stroke={white} d="M48 20v56H20l-8-8V52l8-8h28"/><path stroke={accent} d="M90 76V22L66 61h36"/><path stroke={white} d="M115 44l13 32 13-32M160 76V44h22l8 8v24M236 44h-24l-8 8v16l8 8h24M254 44v32"/></g><path fill={accent} d="M254 16l8 8-8 8-8-8z"/></g>}</svg>
}
export function Dust({f,count=62,hot=false}){return <svg width={1080} height={1920} style={fill}>{range(count,i=>{
 const r=random('d'+i),x=(random('x'+i)*1250+f*(.15+r*.52))%1250-50,y=(random('y'+i)*2150-f*(.6+1.6*r)+4300)%2150-80;
 return <circle key={i} cx={x} cy={y} r={.8+r*r*2.8} fill={hot&&i%3?'#ff573c':'#fff6de'} opacity={.16+.5*Math.sin(r*8+f*.026)**2}/>
})}</svg>}
export function Eclipse({f,x=540,y=950,r=428,power=1,tilt=0}){
 const a=(f*.012)-1.12;
 return <div style={{...abs,left:x,top:y,transform:'rotate('+tilt+'deg) scale('+r/450+')',opacity:power}}>
 <div style={{...abs,left:-960,top:-960,width:1920,height:1920,background:'radial-gradient(circle,#a30c18 0 26%,#950515 32%,#4e050f 38%,#20050a 49%,transparent 70%)'}}/>
 <div style={{...abs,left:-454,top:-454,width:908,height:908,borderRadius:'50%',background:'conic-gradient(from '+(a*57.296+90)+'deg,#fff5df,#ff6034 4%,#e2041c 16%,#4f0815 29%,#17060a 54%,#f10d30 90%,#fff5df)',boxShadow:'0 0 24px #fb152a,0 0 86px #ed002877'}}/>
 <div style={{...abs,left:-450,top:-450,width:900,height:900,borderRadius:'50%',background:'radial-gradient(circle at 45% 90%,#17070d,#060508 68%)',boxShadow:'inset 0 0 38px #a1091c88'}}/>
 <svg viewBox="-880 -880 1760 1760" style={{...abs,left:-880,top:-880,width:1760,height:1760}}>{range(30,i=>{
 let rr=465+i*4.3+9*Math.sin(i*.19+f*.033);return <ellipse key={i} rx={rr} ry={rr*(.94+.07*Math.sin(i*.24))} transform={'rotate('+(i*5+f*.33)+')'} fill="none" stroke={i%4?'#ff3b37':'#ff927a'} strokeWidth={i%8===0?1.75:.85} opacity={.08+(i%5)*.039} strokeDasharray={(60+9*i)+' '+(46+i*2)+' 432 63'} strokeDashoffset={f*(i%2?2:-3)}/>
 })}</svg>
 <div style={{...abs,transform:'translate('+450*Math.cos(a)+'px,'+450*Math.sin(a)+'px)'}}><div style={{...abs,left:-230,top:-230,width:460,height:460,background:'radial-gradient(#fff8db 0%,#ffc88a 2%,#ff5a32aa 8%,#ff0c2438 32%,transparent 66%)'}}/><div style={{...abs,left:-640,top:-3,width:1280,height:6,background:'linear-gradient(90deg,transparent,#ff543838 27%,#fff9d7 50%,#ff371327 76%,transparent)'}}/></div>
 </div>
}
export function Field({f,alpha=1,flip=1}){
 return <svg viewBox="0 0 1080 1920" style={{...fill,width:1080,height:1920,opacity:alpha,transform:'scaleY('+flip+')'}}>
 {range(62,i=>{let t=f*.032+i*.019;return <path key={i} d={`M-180 ${1220+i*12} C 230 ${1260+320*Math.sin(t)} 720 ${1990-15*i+125*Math.cos(t)} 1330 ${1000+i*10+180*Math.sin(t+.77)}`} stroke={i%11===0?'#ffac7a':red} strokeWidth={i%11?1.25:2.7} opacity={.18+.46*(1-i/62)} fill="none"/>})}</svg>
}
