import React from 'react';
import {AbsoluteFill,useCurrentFrame,random} from 'remotion';
import {grain,fill,abs,center,mono,bold,title,serif,black,red,paper,Line,Logo,Dust,clamp,E,S,range,beat} from './design';
const rows=[['INV–017','Paid','1,850'],['INV–018','Open','2,150'],['INV–019','Paid','4,830'],['INV–020','Review','1,340'],['INV–021','Paid','3,700'],['INV–022','Matched','1,675'],['INV–023','Pending','2,840'],['INV–024','Paid','2,250'],['INV–025','Matched','1,380'],['INV–026','Paid','6,400']];
export function Ledger({version=1,stamp=1,shadow=true}){
 return <div style={{position:'relative',width:834,height:1184,boxSizing:'border-box',padding:57,background:'linear-gradient(136deg,#fffcf0 4%,#ece5d5 47%,#fffcf2 68%,#c2b8a7)',color:'#252222',boxShadow:shadow?'0 3px 2px #797260,0 18px 32px #1a0b0599,0 66px 130px #14050677':undefined}}>
 <div style={{...mono,fontSize:21,display:'flex',justifyContent:'space-between',borderBottom:'3px solid',paddingBottom:11}}><span>ACCOUNTS / RECONCILIATION</span><span>0{version} — 24</span></div>
 <div style={{...title,fontSize:86,marginTop:33}}>Monthly report</div>
 <div style={{...mono,fontSize:36,margin:'0 0 29px 0'}}>FINAL{version>1?'_v'+version:''}.xlsx</div>
 <div style={{...mono,fontSize:24,borderBottom:'1.8px solid #807c75'}}>{[['RECORD','STATUS','TOTAL'],...rows].map(([n,v,t],i)=><div key={i} style={{display:'grid',gridTemplateColumns:'1fr 1.1fr .75fr',lineHeight:'62px',background:i===0?'#262525':'transparent',color:i===0?paper:black,borderTop:'1.8px solid #958b7f'}}>{[n,v,t].map((z,k)=><div key={k} style={{padding:'0 13px',textAlign:k===2?'right':'left',borderLeft:k?'1.5px solid #847e78':''}}>{z}</div>)}</div>)}</div>
 <div style={{...abs,bottom:57,left:57,right:57,display:'flex',justifyContent:'space-between',alignItems:'center'}}><div style={{width:256,height:57,background:'repeating-linear-gradient(90deg,#282421 0 2px,transparent 2px 5px,#282421 5px 9px,transparent 9px 14px,#282421 14px 21px,transparent 21px 23px)'}}/><div style={{...mono,fontSize:22}}>REV. 0{version} / INTERNAL</div></div>
 <div style={{...abs,top:477,left:84,width:640,border:'13px solid #c31426',outline:'4px solid #c31426',outlineOffset:9,textAlign:'center',color:'#c31426',mixBlendMode:'multiply',transform:'rotate(-16deg) scale('+(1+.76*(1-stamp))+')',opacity:clamp(stamp*2),background:'#ffeceb50',...title,fontSize:version===1?216:160,lineHeight:'1.05',paddingTop:23}}>FINAL{version===1?'':' V'+version}</div>
 <div style={{...fill,backgroundImage:grain,opacity:.22,mixBlendMode:'multiply'}}/>
 </div>
}
export function Desk(){const f=useCurrentFrame();
 const stack=[0,23,45,60,75,83],i=stack.filter(n=>n<=f).length-1;
 const zoom=f<45?1.28-.32*E((f+2)/20)+.06*f/45:.89-.19*S((f-45)/44);
 return <AbsoluteFill style={{background:'radial-gradient(ellipse at 34% 35%,#b22729,#611019 58%,#220608)',perspective:1900}}>
 <div style={{...fill,transformStyle:'preserve-3d',transform:`rotateX(${12-6*f/90}deg) rotateY(-8deg) rotateZ(${-12+f*.28}deg) scale(${zoom}) translateY(${f<45?0:18}px)`}}>
 {range(6,j=>{if(j>i)return null;const t=f-stack[j],z=E((t+1)/6),rot=[-3,14,-18,8,-7,18][j];return <div key={j} style={{...abs,left:123+Math.sin(j*6.7)*65,top:348+j*8,transform:`translateZ(${j*11+(1-z)*(j?1220:150)}px) rotate(${rot+13*(1-z)}deg)`,opacity:j?clamp((t+1)/3):1}}>
 <Ledger version={[1,2,3,4,6,7][j]} stamp={j===0?1:E((t-2)/4)}/></div>})}</div>
 <div style={{...fill,background:`linear-gradient(${122+f*.04}deg,rgba(23,10,6,.68) 0%,transparent ${25+f*.08}%,transparent 57%,rgba(10,5,4,.5) 89%)`}}/>
 <Dust f={f} count={25}/>
 </AbsoluteFill>}
export function Vortex(){let f=useCurrentFrame();
 return <AbsoluteFill style={{background:'radial-gradient(ellipse,#180509 8%,#550713 40%,#c51a2d 70%,#46030b)'}}>
 <div style={{...fill,transform:'rotate('+(-f*.95)+'deg) scale('+(1+.065*beat(f))+')'}}>
 {range(38,i=>{const t=(random('v'+i)+f*.0045)%1,a=i*2.4+t*1.5,r=273+t*t*965,z=.15+t*t*1.15;
 return <div key={i} style={{...abs,left:390+r*Math.cos(a),top:750+r*Math.sin(a)*1.32,transform:`perspective(800px) rotate(${a*57-28}deg) rotateY(${66*Math.sin(t*5+i)}deg) rotateX(${48*Math.cos(i+f*.03)}deg) scale(${z})`,opacity:clamp(t*3+.12),width:300,height:420,background:'linear-gradient(120deg,#91867d,#ffffed 47%,#b6a896 90%)',boxShadow:'0 16px 39px #1f0007cc'}}>
 <div style={{...abs,inset:24,background:'repeating-linear-gradient(#352c2b 0 2px,transparent 2px 22px),repeating-linear-gradient(90deg,#4a413a88 0 1px,transparent 1px 63px)',borderTop:'28px solid #34211c'}}/><div style={{...abs,left:45,top:163,border:'6px solid #c11326',color:'#be1324',...title,padding:'7px 14px 0',fontSize:73,transform:'rotate(-12deg)'}}>FINAL</div></div>})}</div>
 <div style={{...fill,background:'radial-gradient(ellipse 560px 640px at center,#0a0305 13%,#0c0206c9 50%,transparent 100%)'}}/>
 <div style={{...fill,transform:'scale('+(1+.2*(1-E(f/12))+.0009*f)+')'}}>
 <Line text="STILL DOING" y={753} size={159} f={f+5} sx={.94}/>
 <Line text="THIS" y={908} size={246} f={f+2}/></div>
 <div style={{...fill,background:red,clipPath:`inset(${(1-S((f-39)/6))*100}% 0 0 0)`}}/>
 </AbsoluteFill>}
export function ByHand(){const f=useCurrentFrame();return <AbsoluteFill style={{background:'radial-gradient(circle at 40% 30%,#ff5145,#ed112b 59%,#920117)',color:black}}>
 <div style={{...fill,transform:'rotate(-8deg) scale('+(1+.12*(1-E((f+2)/12))-.035*f/45)+')'}}>
 {range(7,i=><div key={i} style={{...abs,...title,top:97+i*250,left:-140,width:1400,textAlign:'center',fontSize:255,whiteSpace:'nowrap',color:i===3?paper:'transparent',WebkitTextStroke:i===3?'':'2px #ffd6c87d',transform:'translateX('+((i%2?-1:1)*Math.max(0,Math.abs(i-3))*(f-17)*1.7)+'px)'}}>BY HAND?</div>)}</div>
 <div style={{...fill,background:black,opacity:S((f-37)/7)}}/>
 </AbsoluteFill>}
