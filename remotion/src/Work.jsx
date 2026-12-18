import React from 'react';
import {AbsoluteFill,useCurrentFrame,random} from 'remotion';
import {grain,fill,abs,center,mono,bold,title,serif,black,red,paper,Line,Logo,Dust,clamp,E,S,range,beat,Field} from './design';
const entries=[['INV–017','Paid','1,850'],['INV–018','Open','2,150'],['INV–019','Paid','4,830'],['INV–020','Open','1,340'],['INV–021','Paid','3,700'],['INV–022','Paid','1,675']];
function Report({today,f}){
 return <div style={{...abs,width:804,height:685,left:138,top:676,background:'#f9f5eb',boxShadow:'4px 5px 2px #928271,8px 28px 65px #24150e55',padding:43,boxSizing:'border-box',transform:`translate(${(today?1:-1)*(70+35*S(f/45))}px,${(today?1:-1)*(125+f*1.45)-(!today?0:930*(1-E((f+2)/14)))}px) rotate(${today?6:-8}deg)`}}>
 <div style={{...bold,fontSize:54,display:'flex',justifyContent:'space-between',alignItems:'center',marginBottom:23}}>{today?'Today':'Yesterday'}<span style={{...mono,fontSize:23}}>REPORT.XLSX</span></div>
 {entries.map(([id,status,total],i)=><div key={i} style={{display:'grid',gridTemplateColumns:'1.12fr 1fr .68fr',...mono,fontSize:31,padding:'18px 14px',borderTop:'2px solid #2b2623',background:today&&i===1?'#ff3742':'transparent',color:today&&i===1?'white':black}}><span>{id}</span><span>{today&&i===1?'Paid':status}</span><span style={{textAlign:'right'}}>{total}</span></div>)}
 <div style={{...fill,backgroundImage:grain,opacity:.09,mixBlendMode:'multiply'}}/>
 </div>
}
export function Compare(){const f=useCurrentFrame();return <AbsoluteFill style={{background:'linear-gradient(140deg,#e7d8c5,#fcf7ea 56%,#cabaac)',color:black}}>
 <Line x={79} y={219} size={104} text="Workflow" f={f+7} style={serif} color={black} align="left"/>
 <Line x={75} y={337} size={160} text="AUTOMATION" f={f+2} color={black} align="left" sx={.98}/>
 <div style={{...fill,transform:`perspective(1800px) rotateX(${9-f*.15}deg) rotateY(${-12+f*.38}deg) scale(${.86+f*.0026+.26*S((f-37)/8)})`}}><Report f={f}/><Report f={f} today/></div>
 <div style={{...abs,left:0,top:564+935*S((f-5)/34),width:1080,height:4,background:red,boxShadow:'0 0 15px red,0 0 38px red',opacity:E(f/8)*(1-S((f-35)/9))}}/>
 </AbsoluteFill>}
export function Match(){const f=useCurrentFrame(),p=E((f+1)/14),k=E((f-15)/15);return <AbsoluteFill style={{background:'linear-gradient(124deg,#f7f3ea,#e7ddcf)',color:black}}>
 <div style={{...fill,transform:`rotate(${-6+6*p}deg) scale(${1.41-.41*p+f*.0009})`}}>
 {range(11,i=>{const here=i===5,t=(i+2)%6;return <div key={i} style={{...abs,top:848+193*(i-5),width:'100%',height:188,boxSizing:'border-box',padding:'0 67px',background:here?'#e41831':'transparent',color:here?'white':black,opacity:here?1:.25-.19*k,borderTop:'2px solid #615d56',display:'flex',alignItems:'center',justifyContent:'space-between',...mono,fontSize:45,transform:'translateX('+(here?0:(i%2?-1:1)*k*230)+'px)'}}><span>{entries[t][0]}</span>{here?<span style={{display:'flex',alignItems:'center',gap:21,...bold,fontSize:65}}>Open<span style={{fontFamily:'Body'}}>→</span><span style={{opacity:clamp(f/6)}}>Paid</span></span>:<><span>{entries[t][1]}</span><span>{entries[t][2]}</span></>}</div>})}
 </div>
 <div style={{...fill,background:'linear-gradient(#eee6d9 15%,#eee6d900 43%,#eee6d900 56%,#ece4d8 83%)'}}/>
 <Line x={72} y={422} f={f} text="Review only" size={126} align="left" color={black} style={bold}/>
 <Line x={66} y={558} f={f-5} text="what changed." size={132} align="left" color={'#c51029'} style={serif}/>
 <svg width="1080" height="1920" style={fill}><path d="M682 1048 Q748 1082 918 1055" stroke="#c61022" strokeWidth="9" strokeLinecap="round" fill="none" strokeDasharray="370" strokeDashoffset={370*(1-E((f-14)/12))}/></svg>
 <div style={{...abs,top:1210,left:0,width:'100%',textAlign:'center',opacity:k,transform:'translateY('+(1-k)*44+'px)',...mono,fontSize:31}}>1 change found</div>
 <div style={{...abs,top:0,left:0,width:1080,height:1920,background:black,transform:'translateY('+(100*(1-S((f-67)/8)))+'%)'}}/>
 </AbsoluteFill>}
export function Wave({f}){
 return <svg style={{...abs,left:0,top:0}} viewBox="0 0 1080 1920" width="1080" height="1920">
 {range(74,i=>{const q=i/73,t=f*.046+q*2.3;let d='';
 for(let j=0;j<=65;j++){const x=-110+j*20,s=x/1080,y=1040+350*(q-.5)+Math.sin(5*s+t)*260*Math.sin(q*2.4+.3)+Math.cos(s*8-t*1.5)*125+Math.sin(s*12+q*5+t)*85*(.8+.24*beat(f));d+=(j?'L':'M')+x+' '+y.toFixed(1)}
 return <path key={i} d={d} fill="none" stroke={i%13===0?'#fff1d8':i%4===0?'#ff9773':'#fc1738'} strokeWidth={i%13===0?3.6:2.1} opacity={.32+.64*Math.sin(Math.PI*q)}/>})}</svg>
}
export function AI(){const f=useCurrentFrame();return <AbsoluteFill style={{background:'radial-gradient(ellipse at 54% 57%,#63081a,#17030a 40%,#09080b 75%)'}}>
 <div style={{...fill,transform:`translateY(29px) scale(${1.38-.38*E((f+1)/24)+.11*S((f-42)/18)}) rotate(${-28+f*.38}deg)`}}><Wave f={f}/></div><Dust f={f} hot count={105}/>
 <Line text="Local AI" x={74} align="left" size={144} y={210} f={f+6} style={serif}/>
 <Line text="TOOLS" x={65} align="left" size={246} y={346} f={f+1}/>
 <Line text="Your notes. Offline." y={1515} size={72} f={f-14} style={bold}/>
 </AbsoluteFill>}
export function Study(){const f=useCurrentFrame(),k=E((f+1)/21);
 return <AbsoluteFill style={{background:'radial-gradient(ellipse at 12% 85%,#87091b,#1b0910 43%,#070609 80%)'}}>
 <Field f={f} alpha={.77}/><Field f={f+60} alpha={.32} flip={-1}/>
 <div style={{...fill,transform:`perspective(1700px) translateY(${(1-k)*140-28*f/90}px) rotateX(${-24*(1-k)+6}deg) rotateY(${26*(1-k)-7+10*f/90}deg) rotateZ(${8*(1-k)-3}deg) scale(${.88+.1*k+.06*f/90})`}}>
 {range(3,i=><div key={i} style={{...abs,left:104,top:372,width:872,height:1120,borderRadius:42,transform:`translateY(${(2-i)*-(35+f*.3)}px) rotate(${(2-i)*(-3-f*.018)}deg)`,background:'linear-gradient(120deg,#50484e,#151317 57%)',border:'2px solid #746569',boxShadow:'0 24px 85px #0008'}}/>)}
 <div style={{...abs,left:104,top:372,width:872,height:1120,boxSizing:'border-box',padding:58,color:paper,borderRadius:42,background:'linear-gradient(140deg,#29262c,#101013 56%,#211318)',border:'3px solid #736367'}}>
 <div style={{...mono,fontSize:30,display:'flex',justifyContent:'space-between',alignItems:'center'}}><span>Weak-Spot Drill</span><span style={{color:'#ff837d'}}>● OFFLINE</span></div>
 <div style={{height:5,background:'#ffffff2b',marginTop:42}}><div style={{height:5,width:(32+E((f-46)/17)*35)+'%',background:red}}/></div>
 <div style={{...bold,fontSize:62,marginTop:56,lineHeight:1.07}}>When can Raft commit a current-term entry?</div>
 {['As soon as the leader writes it','After replication to a majority','Only when every server replies'].map((text,i)=>{const a=E((f-4-i*7)/17),sel=i===1&&f>=45;return <div key={i} style={{marginTop:i?20:52,display:'flex',alignItems:'center',height:126,padding:'0 25px',gap:24,fontSize:36,lineHeight:1.07,background:sel?'#e21a35':'#ffffff08',border:sel?'2px solid #ff7181':'2px solid #ffffff35',borderRadius:19,opacity:a,transform:`translateX(${(1-a)*110}px) scale(${sel?1+.055*Math.exp(-(f-45)*.12):1})`}}><div style={{...mono,fontSize:32,borderRadius:44,width:58,height:58,flexShrink:0,...center,background:sel?paper:'#ffffff19',color:sel?black:paper}}>{sel?'✓':'ABC'[i]}</div><div>{text}</div></div>})}
 <div style={{...mono,fontSize:25,marginTop:56,opacity:.75}}>REVIEW / DISTRIBUTED SYSTEMS</div>
 </div></div>
 <div style={{...abs,top:1612,width:1080,textAlign:'center',...serif,fontSize:82,color:paper,opacity:E((f-12)/22)}}>Review what you missed.</div>
 </AbsoluteFill>}
