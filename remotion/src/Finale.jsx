import React from 'react';
import {AbsoluteFill,useCurrentFrame} from 'remotion';
import {fill,abs,center,mono,bold,title,serif,black,red,paper,Line,Logo,Dust,Eclipse,clamp,E,S,range,beat,Field} from './design';
export function Ident(){
 const f=useCurrentFrame(),p=E((f+3)/29);
 return <AbsoluteFill style={{background:'#070609'}}>
 <Eclipse f={f} x={540+210*(1-p)} y={856} r={442+669*(1-p)+.42*f} tilt={-9}/><Dust f={f} count={126} hot/>
 <div style={{...abs,top:605,left:0,width:1080,height:500,...center,transform:`perspective(1600px) rotateY(${(1-p)*67}deg) scale(${.92+(1-p)*2.5+f*.0026})`}}>
 {range(7,i=><div key={i} style={{...abs,transform:'translate('+((6-i)*-1.7)+'px,'+(6-i)*2+'px)',filter:i===6?'none':'brightness('+(i*.085+.09)+')'}}><Logo width={697} progress={E((f+3)/19)}/></div>)}</div>
 <div style={{...abs,width:1080,textAlign:'center',fontSize:42,...mono,letterSpacing:-1,color:paper,top:1446,opacity:E((f-10)/16),transform:'translateY('+(1-E((f-10)/16))*50+'px)'}}>Independent software studio</div>
 </AbsoluteFill>
}
const cursor=<svg width="88" height="106" viewBox="0 0 66 76" style={{filter:'drop-shadow(0 6px 11px #0009)'}}><path fill="white" stroke="#151515" strokeWidth="3.5" d="M4 3L58 40L35 43L47 66L34 72L22 48L5 63Z"/></svg>;
export function Site({f,contact=false}){
 const p=E((f+2)/21),click=E((f-30)/19);
 return <div style={{width:792,height:1078,position:'relative',background:'#0c0c0f',color:paper,boxSizing:'border-box',overflow:'hidden',borderRadius:36,border:'4px solid #424047',boxShadow:'inset 3px 2px 4px #ffffff40, 6px 14px 0 #171619,20px 42px 61px #18091566'}}>
 <div style={{height:83,...center,...mono,fontSize:29,color:'#dfdadd',background:'#242326',borderBottom:'2px solid #47444a'}}>d4vnci.tech</div>
 <div style={{padding:'42px 53px',position:'relative',zIndex:2}}>
 <div style={{display:'flex',justifyContent:'space-between',alignItems:'center'}}><Logo width={216}/><div style={{height:20,width:54,borderTop:'4px solid',borderBottom:'4px solid'}}/></div>
 {!contact?<><div style={{...bold,lineHeight:1.015,fontSize:96,marginTop:88}}>Stop doing<br/>the same<br/>work <span style={{color:red}}>twice.</span></div>
 <div style={{fontSize:38,lineHeight:1.2,color:'#ded9d8',maxWidth:590,marginTop:38}}>Automate reconciliation. Review only the exceptions.</div>
 <div style={{...bold,marginTop:57,...center,width:368,borderRadius:12,background:f>=52?paper:red,color:f>=52?black:paper,fontSize:43,height:99,transform:'scale('+(f>=52?.94:1)+')'}}>Start a project ↗</div></>
 :<><div style={{...bold,fontSize:81,marginTop:70,lineHeight:1.03}}>What do you do<br/>by hand <span style={{color:red}}>every week?</span></div>
 {['Your name','Email','What takes too long?'].map((n,i)=><div key={i} style={{fontSize:34,color:'#e6e3df',borderBottom:'2px solid #656566',padding:'28px 0',marginTop:25,opacity:E((f+4-i*3)/13)}}>{n}</div>)}
 <div style={{...center,...bold,width:325,height:94,fontSize:39,background:red,borderRadius:12,marginTop:51,opacity:E((f-7)/13)}}>Get in touch ↗</div></>}
 </div>
 <div style={{...abs,left:0,top:0,opacity:.51,transform:'translate(-85px,-60px) scale(.82)',transformOrigin:'top left'}}><Field f={f}/></div>
 {!contact&&<div style={{...abs,left:678-click*342,top:1020-click*201,zIndex:4,opacity:E((f-27)/8)}}>{cursor}</div>}
 </div>
}
export function Web({contact=false}){
 const f=useCurrentFrame(),p=E((f+1)/28),q=S((f-36)/23);
 return <AbsoluteFill style={{background:contact?'linear-gradient(135deg,#fd4040,#bb1025)':'linear-gradient(130deg,#f8f0df 10%,#d5c9b6 85%)',color:black}}>
 <div style={{...fill,background:'linear-gradient(155deg,transparent 45%,#411a1120 45.4%,transparent 67%)'}}/>
 <div style={{...fill,opacity:1-S((f-34)/10),transform:'translateY('+(-84*S((f-34)/10))+'px)'}}>{contact?<><Line y={212} text="From click" style={bold} size={124} f={f+5}/><Line y={354} text="to contact." style={serif} size={141} f={f+1}/></>:<><Line x={74} y={188} text="Web" size={128} f={f+6} style={serif} align="left" color={black}/><Line x={66} y={330} text="APPLICATIONS" f={f+2} size={145} sx={.97} align="left" color={black}/></>}</div>
 <div style={{...abs,top:581,left:144,transform:`perspective(2300px) translate(${(1-p)*(contact?-300:330)+q*42}px,${(1-p)*190-q*163}px) rotateY(${(contact?-1:1)*(17-11*p)-q*10}deg) rotateX(${9-6*p}deg) rotateZ(${(contact?-1:1)*(12-8*p)-q*5}deg) scale(${.93+p*.06+q*.20})`}}><Site f={f} contact={contact}/></div>
 </AbsoluteFill>}
export function Burst(){const f=useCurrentFrame(),p=E((f+1)/12);return <AbsoluteFill style={{background:'#09080b'}}>
 <Field f={f} alpha={.62}/><Field f={f+50} alpha={.25} flip={-1}/><Dust f={f} hot/>
 <div style={{...fill,transform:'rotate(-6deg) scale('+(.89+.09*p+.0016*f)+')'}}>
 {[['STOP',509,0],['DOING IT',812,15],['TWICE.',1054,30]].map(([t,y,d],i)=><Line key={t} f={f+5} delay={d} text={t} y={y} size={i===1?238:306} sx={i===1?.91:.94} color={i===1?red:paper}/>)}
 </div></AbsoluteFill>}
export function Question(){const f=useCurrentFrame();return <AbsoluteFill style={{background:'#090709'}}>
 <Eclipse f={76+f*.45} x={545} y={935} r={548-55*E(f/44)} power={.74} tilt={-30}/><Dust f={f} count={75}/>
 <div style={{...fill,transform:'scale('+(.96+.0017*f)+')'}}>
 <Line text="What takes you" size={101} style={bold} y={778} f={f+4}/><Line text="too long?" size={202} y={919} style={serif} f={f-12} color={'#ff4050'}/>
 </div></AbsoluteFill>}
export function End({domain}){const f=useCurrentFrame(),p=E((f+3)/40),s=S((f-47)/20);
 return <AbsoluteFill style={{background:'#070608'}}>
 <Eclipse f={f+11} x={540} y={1053+1047*s} r={530+559*(1-p)+640*s} power={1-.27*s} tilt={f*.32-16}/>
 <Dust f={f} hot count={113}/>
 <div style={{...abs,left:0,width:1080,top:719-150*s,height:438,...center,transform:`scale(${1.07-.15*p-.14*s+.0008*f}) rotateY(${60*(1-p)}deg)`}}><Logo width={882} progress={p}/></div>
 <Line text={domain} size={123} y={1037} style={bold} f={f-56}/>
 <div style={{...abs,left:115,top:1227,width:850,height:3,background:red,transform:'scaleX('+E((f-68)/18)+')'}}/>
 <Line text="Tell us what you want to build." y={1299} size={56} style={{fontFamily:'Body',letterSpacing:-1}} f={f-84}/>
 </AbsoluteFill>}
