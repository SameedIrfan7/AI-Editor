const fs = require('node:fs'), path = require('node:path');
const {bundle} = require('@remotion/bundler');
const {getCompositions, renderFrames, renderMedia, ensureBrowser} = require('@remotion/renderer');
const registration=require('./renderer.json');
const [action='list',id='D4vnci',out,selection]=process.argv.slice(2);
async function main(){
 if (require('remotion').VERSION!==registration.version) throw Error('Unexpected Remotion version');
 if(!['list','proof','render','direct'].includes(action)) throw Error('Use list, proof or render.');
 if(action!=='list'&&(!out||fs.existsSync(out))) throw Error('Choose a new output path');
 const direct=action==='direct';
 const inputProps=direct?{project:JSON.parse(fs.readFileSync(selection,'utf8'))}:{};
 const publicDir=direct?path.join(path.dirname(selection),'public'):path.join(__dirname,'public');
 if (direct && id!=='Director') throw Error('Use Director for local plans');
 if (!direct && id==='Director' && action!=='list') throw Error('Use vlog create for the Director composition');
 const onBrowserDownload=()=>{throw Error('Install the Remotion browser locally with remotion browser ensure before rendering.')};
 const serveUrl=await bundle({entryPoint:path.join(__dirname,'src/index.jsx'),publicDir});

 try {
  let browserExecutable;
  const shell=path.join(__dirname,'node_modules/.remotion/chrome-headless-shell/linux64/chrome-headless-shell-linux64/chrome-headless-shell');
  if(!fs.existsSync(shell) && fs.existsSync('/usr/bin/chromium')){
    browserExecutable='/usr/bin/chromium';
    console.log('Using local Chromium');
  }else await ensureBrowser({onBrowserDownload});

  const opts={browserExecutable,inputProps,timeoutInMilliseconds:90000};
  const compositions=await getCompositions(serveUrl,opts);
  console.log('Remotion',registration.version,compositions.map(c=>[c.id,c.width,c.height,c.fps,c.durationInFrames]));
  if(action==='list')return;
  const composition=compositions.find(c=>c.id===id);
  if(!composition)throw Error('Unknown composition '+id);
  // Match Remotion's CPU constraints, including cpusets and explicit OpenMP limits.
  let workers=Math.min(3,require('node:os').availableParallelism?.()??require('node:os').cpus().length);
  try{
   const allowed=Number(require('node:child_process').execFileSync('nproc',[],{encoding:'utf8'}).trim());
   if(Number.isInteger(allowed)&&allowed>0)workers=Math.min(workers,allowed);
  }catch{/* Remotion also falls back to the Node CPU count when nproc is unavailable. */}
  console.log('Local render workers',workers);
  const common={...opts,serveUrl,composition,concurrency:workers};
  fs.mkdirSync(path.dirname(out),{recursive:true});
  if(action==='proof'){
   const frames=selection?selection.split(',').map(x=>/^\d+$/.test(x)?Number(x):NaN):[0,Math.floor(composition.durationInFrames/2),composition.durationInFrames-1];
   if(frames.some(n=>!Number.isInteger(n)||n<0||n>=composition.durationInFrames))throw Error('Frame outside composition');
   fs.mkdirSync(out);
   await renderFrames({...common,frames:[...new Set(frames)].sort((a,b)=>a-b),imageFormat:'png',outputDir:out,muted:true,onStart:()=>{},onFrameUpdate:n=>{if(n%10===0)console.log(n,'frames checked')}});
  }else{
   let step=-1;
   await renderMedia({...common,outputLocation:out,codec:'h264',crf:15,pixelFormat:'yuv420p',colorSpace:'bt709',imageFormat:'jpeg',jpegQuality:98,audioBitrate:'320k',sampleRate:48000,x264Preset:'fast',overwrite:false,licenseKey:null,
    onProgress:({progress,renderedFrames})=>{let p=Math.floor(progress*20);if(p!==step){step=p;console.log(p*5+'%',renderedFrames,'frames')}}});
  }
 }finally{

  if(serveUrl.startsWith(require('os').tmpdir()+'/remotion-webpack-bundle-'))fs.rmSync(serveUrl,{recursive:true,force:true});
 }
}
main().catch(e=>{console.error(e);process.exitCode=1});
