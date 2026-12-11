import { build } from 'esbuild';
import { mkdir, readFile, writeFile, readdir } from 'node:fs/promises';
import path from 'node:path';

// Trusted build-time allowlist. Generated projects never install packages or run lifecycle scripts.
export const packages = [
 'clsx','tailwind-merge','class-variance-authority',
 '@radix-ui/react-slot','@radix-ui/react-dialog','@radix-ui/react-dropdown-menu',
 '@radix-ui/react-select','@radix-ui/react-tabs','@radix-ui/react-popover',
 '@radix-ui/react-tooltip','@radix-ui/react-label','@radix-ui/react-switch',
 '@radix-ui/react-checkbox','@radix-ui/react-accordion','@radix-ui/react-avatar',
 '@radix-ui/react-separator','date-fns','react-hook-form','zod','zustand','recharts',
 'react/jsx-runtime','react/jsx-dev-runtime','zustand/middleware','zustand/shallow','zustand/react/shallow','zustand/vanilla','zod/v3','zod/v4','date-fns/locale'
];
const outdir=path.resolve('static/artifact-runtime/packages');
await mkdir(outdir,{recursive:true});
const manifest=Object.create(null), licenses=new Set();
const reactGlobals={
 name:'shared-preview-react',
 setup(builder){
  builder.onResolve({filter:/^react$|^react-dom(?:\/client)?$/},args=>({path:args.path,namespace:'react-global'}));
  builder.onLoad({filter:/.*/,namespace:'react-global'},args=>({contents:'module.exports = window.'+(args.path==='react'?'React':'ReactDOM')+';',loader:'js'}));
 }
};
for (const name of packages){
 const filename=name.replace(/^@/,'').replaceAll('/','-')+'.js';
 const result=await build({
  stdin:{contents:'import * as pkg from '+JSON.stringify(name)+'; const modules=window.__zeaPreviewPackages||(window.__zeaPreviewPackages=Object.create(null)); modules['+JSON.stringify(name)+']=Object.assign(Object.create(null),pkg,{__esModule:true});',resolveDir:process.cwd(),sourcefile:'trusted-preview-package.js'},
  platform:'browser',format:'iife',bundle:true,minify:true,write:false,metafile:true,
  define:{'process.env.NODE_ENV':'"production"'},legalComments:'inline',plugins:[reactGlobals],
 });
 const code=result.outputFiles[0].text;
 if(code.length>2_000_000)throw Error('Preview package bundle exceeds size budget: '+name);
 await writeFile(path.join(outdir,filename),code);
 manifest[name]=filename;
 for(const input of Object.keys(result.metafile.inputs)){
  const normalized=input.replaceAll('\\','/');
  const index=normalized.lastIndexOf('node_modules/');
  if(index<0)continue;
  const rest=normalized.slice(index+'node_modules/'.length).split('/');
  const root=normalized.slice(0,index+'node_modules/'.length)+(rest[0].startsWith('@')?rest.slice(0,2).join('/'):rest[0]);
  licenses.add(root);
 }
}
await writeFile(path.join(outdir,'manifest.json'),JSON.stringify(manifest,null,2));
const notices=[];
for(const root of [...licenses].sort()){
 try {
  const metadata=JSON.parse(await readFile(path.join(root,'package.json'),'utf8'));
  const names=(await readdir(root)).filter(n=>/^(license|licence|notice|copying)(\.|$)/i.test(n));
  const texts=await Promise.all(names.map(async n=>[n,await readFile(path.join(root,n),'utf8')]));
  notices.push(metadata.name+' '+metadata.version+' ('+(metadata.license||'see package license')+')\n'+texts.map(([n,t])=>n+'\n'+t).join('\n'));
 }catch{}
}
await writeFile(path.join(outdir,'THIRD_PARTY_NOTICES.txt'),notices.join('\n\n========================================\n\n'));
console.log('Prepared '+packages.length+' trusted preview packages.');
