import React from 'react';
import {AbsoluteFill,Audio,Composition,Sequence,staticFile,registerRoot} from 'remotion';
import {z} from 'zod';
import {Fonts,Emulsion,black,paper} from './design';
import {Desk,Vortex,ByHand} from './Paper';
import {Compare,Match,AI,Study} from './Work';
import {Ident,Web,Burst,Question,End} from './Finale';
const schema=z.object({domain:z.string(),score:z.string()});
const Trailer=({domain,score})=><AbsoluteFill style={{background:black,color:paper,fontFamily:'Body',overflow:'hidden'}}>
 <Fonts/>
 <Sequence name="Final, again" from={0} durationInFrames={90}><Desk/></Sequence>
 <Sequence name="Paper vortex" from={90} durationInFrames={45}><Vortex/></Sequence>
 <Sequence name="By hand?" from={135} durationInFrames={45}><ByHand/></Sequence>
 <Sequence name="Studio reveal" from={180} durationInFrames={60}><Ident/></Sequence>
 <Sequence name="Compare sheets" from={240} durationInFrames={45}><Compare/></Sequence>
 <Sequence name="Review one change" from={285} durationInFrames={75}><Match/></Sequence>
 <Sequence name="Local AI" from={360} durationInFrames={60}><AI/></Sequence>
 <Sequence name="Offline drill" from={420} durationInFrames={90}><Study/></Sequence>
 <Sequence name="Web applications" from={510} durationInFrames={60}><Web/></Sequence>
 <Sequence name="Project inquiry" from={570} durationInFrames={60}><Web contact/></Sequence>
 <Sequence name="Less repeat work" from={630} durationInFrames={60}><Burst/></Sequence>
 <Sequence name="What takes too long?" from={690} durationInFrames={60}><Question/></Sequence>
 <Sequence name="Domain reveal" from={750} durationInFrames={150}><End domain={domain}/></Sequence>
 <Emulsion/><Audio src={staticFile(score)}/>
</AbsoluteFill>;
import {Director} from './Director';
registerRoot(()=> <>
 <Composition id="Director" component={Director} width={1080} height={1920} fps={30} durationInFrames={90}
 defaultProps={{project:null}} calculateMetadata={({props})=>props.project?{width:props.project.width,height:props.project.height,durationInFrames:props.project.frames}:{} }/>
 <Composition id="D4vnci" component={Trailer} width={1080} height={1920} fps={30} durationInFrames={900} schema={schema} defaultProps={{domain:'d4vnci.tech',score:'Second-Hand.wav'}}/></>);
