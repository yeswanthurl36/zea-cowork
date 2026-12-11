import type { SourceArtifact } from './sourceArtifacts';
import type { WebsiteProject } from './websiteProject';

export const canPreviewReact = (artifact: SourceArtifact | undefined): boolean =>
	!!artifact &&
	artifact.type === 'source' &&
	(['tsx', 'jsx', 'typescriptreact', 'javascriptreact'].includes(artifact.language ?? '') ||
		/\bfrom\s*['"](?:react|next\/[^'"]+)['"]/.test(artifact.content)) &&
	(/\bexport\s+default\b/.test(artifact.content) ||
		(!!artifact.filename?.includes('/') &&
			/\.(?:tsx|jsx)$/.test(artifact.filename ?? '') &&
			/\bexport\s+(?:const|function|class)\s+[A-Z][A-Za-z0-9_$]*\b/.test(artifact.content)));

const runtimeFiles = [
	'react.production.min.js',
	'react-dom.production.min.js',
	'typescript.js',
	'index.global.js',
	'lucide-react.min.js',
	'framer-motion.js',
	'confetti.browser.js'
];
let runtime: Promise<string[]> | undefined;

function loadRuntime() {
	if (!runtime)
		runtime = Promise.all(
			runtimeFiles.map(async (file) => {
				const response = await fetch('/artifact-runtime/' + file);
				if (!response.ok) throw new Error('Local preview runtime is not available.');
				return response.text();
			})
		)
			.then((scripts) => [scripts[0], 'window.react=window.React;', ...scripts.slice(1)])
			.catch((error) => {
				runtime = undefined;
				throw error;
			});
	return runtime;
}

type PreviewRegistry = Record<string, string>;
let registryPromise: Promise<PreviewRegistry> | undefined;
const packageScripts = new Map<string, Promise<string>>();
const builtInPackages = new Set([
	'react',
	'react-dom',
	'react-dom/client',
	'next/link',
	'next/navigation',
	'next/router',
	'next/image',
	'next/font/google',
	'next/font/local',
	'next/dynamic',
	'lucide-react',
	'framer-motion',
	'motion/react',
	'canvas-confetti'
]);
function getPreviewRegistry() {
	if (!registryPromise)
		registryPromise = fetch('/artifact-runtime/packages/manifest.json')
			.then(async (response) => {
				if (!response.ok)
					throw Error('Local preview package registry is unavailable. Rebuild the application.');
				const value = await response.json();
				const result = Object.create(null) as PreviewRegistry;
				for (const [name, file] of Object.entries(value ?? {})) {
					if (typeof file === 'string' && /^[a-z0-9-]+\.js$/i.test(file)) result[name] = file;
				}
				return result;
			})
			.catch((error) => {
				registryPromise = undefined;
				throw error;
			});
	return registryPromise;
}
function listExternalImports(sources: string[]): Set<string> {
	const result = new Set<string>();
	for (const code of sources) {
		for (const match of code.matchAll(
			/\b(?:import|export)\s+(?!type\s)(?:[^'";]+?\s+from\s*)?['"]([^'"]+)['"]|\b(?:require|import)\s*\(\s*['"]([^'"]+)['"]\s*\)/g
		)) {
			const name = match[1] ?? match[2];
			if (name && !name.startsWith('.') && !name.startsWith('@/') && !name.startsWith('/'))
				result.add(name);
		}
	}
	return result;
}
export async function getPreviewDependencyReport(project: WebsiteProject) {
	const registry = await getPreviewRegistry();
	const names = listExternalImports(
		Object.entries(project.files)
			.filter(
				([file]) =>
					/\.(?:tsx|jsx|ts|js)$/.test(file) &&
					!file.endsWith('.d.ts') &&
					!/\/(?:api\/|route\.)/.test(file) &&
					!/(?:^|\/)(?:next|tailwind|postcss)\.config\./.test(file)
			)
			.map(([, code]) => code)
	);
	const supported = [...names].filter(
		(name) => builtInPackages.has(name) || Object.prototype.hasOwnProperty.call(registry, name)
	);
	const unsupported = [...names].filter(
		(name) =>
			name !== 'next' &&
			!builtInPackages.has(name) &&
			!Object.prototype.hasOwnProperty.call(registry, name)
	);
	return { supported, unsupported };
}
export type PreviewSyntaxIssue = { file: string; line: number | null; message: string };
export function validatePreviewProject(project: WebsiteProject): Promise<PreviewSyntaxIssue[]> {
	return new Promise((resolve, reject) => {
		const worker = new Worker('/artifact-runtime/validate-worker.js');
		const finish = () => {
			clearTimeout(timer);
			worker.terminate();
		};
		const timer = setTimeout(() => {
			finish();
			reject(Error('Source validation timed out'));
		}, 30000);
		worker.onmessage = (event) => {
			finish();
			if (event.data?.error) reject(Error(event.data.error));
			else resolve(event.data?.issues ?? []);
		};
		worker.onerror = () => {
			finish();
			reject(Error('Local source validator is unavailable'));
		};
		worker.postMessage({ files: project.files });
	});
}
async function loadDependencyScripts(sources: string[]) {
	const registry = await getPreviewRegistry();
	const names = listExternalImports(sources);
	// The manifest is generated from a trusted build-time allowlist. Model code
	// never controls the URL or triggers a package install.
	const scripts = await Promise.all(
		[...names]
			.filter((name) => Object.prototype.hasOwnProperty.call(registry, name))
			.map((name) => {
				const filename = registry[name];
				if (!packageScripts.has(filename)) {
					packageScripts.set(
						filename,
						fetch('/artifact-runtime/packages/' + filename)
							.then(async (response) => {
								if (!response.ok) throw Error('Local preview package is unavailable: ' + name);
								return response.text();
							})
							.catch((error) => {
								packageScripts.delete(filename);
								throw error;
							})
					);
				}
				return packageScripts.get(filename)!;
			})
	);
	return scripts;
}
const storageBootstrap = `
 // Storage in an opaque-origin sandbox is unavailable. Provide ephemeral
 // in-memory storage for client apps without granting same-origin access.
 for(const key of ['localStorage','sessionStorage']){
  try{void window[key].length}catch{
   const values=new Map();
   const storage={get length(){return values.size},key:i=>[...values.keys()][i]??null,getItem:k=>values.get(String(k))??null,setItem:(k,v)=>values.set(String(k),String(v)),removeItem:k=>values.delete(String(k)),clear:()=>values.clear()};
   try{Object.defineProperty(window,key,{value:storage,configurable:true})}catch{}
  }
 }`;
const frameworkAdapters = `
 const previewFont = () => ({className:'',variable:'',style:{fontFamily:'system-ui, sans-serif'}});
 const previewFonts = new Proxy({},{get:(_,name)=>name==='__esModule'?true:previewFont});
 const previewDynamic = (loader, options={}) => {
  const Component=React.lazy(async()=>{const value=await loader();return {default:value.default||value}});
  return props=>React.createElement(React.Suspense,{fallback:options.loading?React.createElement(options.loading):null},React.createElement(Component,props));
 };
`;
const importHoistBootstrap = `
// ES module imports are initialized before the module body even when an import
// is written after a declaration. TypeScript's CommonJS emitter preserves the
// textual position; hoist static imports/re-exports before transpiling.
const hoistModuleImports = (context => root => {
 const directives = [], imports = [], body = [];
 let inPrologue = true;
 for (const statement of root.statements) {
  if (inPrologue && ts.isExpressionStatement(statement) && ts.isStringLiteral(statement.expression)) { directives.push(statement); continue; }
  inPrologue = false;
  if (ts.isImportDeclaration(statement) || ts.isImportEqualsDeclaration(statement) ||
      (ts.isExportDeclaration(statement) && statement.moduleSpecifier)) imports.push(statement);
  else body.push(statement);
 }
 return context.factory.updateSourceFile(root, [...directives, ...imports, ...body]);
});
`;
// Only trusted local runtime scripts are embedded. Model code is serialized as data,
// then compiled and executed exclusively inside a unique-origin sandboxed iframe.
const script = (body: string) =>
	'<script>' + body.replace(/<\/script/gi, '<\\/script') + '</script>';

const previewHtml = (scripts: string[], body: string) =>
	'<!doctype html><html><head><meta charset="utf-8">' +
	'<meta name="viewport" content="width=device-width, initial-scale=1">' +
	"<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'; object-src 'none'; frame-src 'none'\">" +
	'<style>@layer base{body{margin:0;background:#0f172a;color:#f8fafc;font-family:system-ui,sans-serif}}#preview-error{white-space:pre-wrap;padding:16px;color:#fecaca;background:#450a0a}</style>' +
	scripts.map(script).join('') +
	'</head><body><pre id="preview-error" hidden></pre><div id="root"></div>' +
	script(body) +
	'</body></html>';

/** Multi-file client-side website simulator. No npm install, server processes, or host filesystem access. */
export async function createWebsitePreview(
	project: WebsiteProject,
	images: Record<string, string> = {},
	entry?: string,
	initialRoute?: string
): Promise<string> {
	if (
		Object.keys(project.files).length > 100 ||
		Object.values(project.files).reduce((size, content) => size + content.length, 0) > 1_000_000
	) {
		throw new Error('Website exceeds the preview size limit.');
	}
	const scripts = [
		...(await loadRuntime()),
		storageBootstrap,
		...(await loadDependencyScripts(Object.values(project.files)))
	];
	const data = JSON.stringify(project).replace(/</g, '\\u003c');
	if (Object.values(images).reduce((size, value) => size + value.length, 0) > 32_000_000)
		throw new Error('Generated image assets exceed the preview size limit.');
	const imageData = JSON.stringify(images).replace(/</g, '\\u003c');
	if (entry && !Object.prototype.hasOwnProperty.call(project.files, entry))
		throw new Error('The selected component is not in the project.');
	const entryData = JSON.stringify(entry ?? null).replace(/</g, '\\u003c');
	return previewHtml(
		scripts,
		`
		(() => {
			const project = ${data};
			const entry = ${entryData};
            const preferredRoute = ${JSON.stringify(initialRoute ?? null).replace(/</g, '\\u003c')};
			const imageUrls = Object.entries(${imageData}).map(([source, data]) => {
				const match = data.match(/^data:(image[/](?:png|jpeg|webp));base64,([A-Za-z0-9+/=]+)$/);
				if (!match) return null;
				const bytes = Uint8Array.from(atob(match[2]), char => char.charCodeAt(0));
				return [source, URL.createObjectURL(new Blob([bytes], {type: match[1]}))];
			}).filter(Boolean).sort((a,b)=>b[0].length-a[0].length);
			const factories = Object.create(null), cache = Object.create(null);
            const loading = [];
            ${importHoistBootstrap}
            ${frameworkAdapters}
            // Read only literal Tailwind theme values; never execute generated config scripts.
            const literal = node => {
              if (!node) return undefined;
              if(ts.isStringLiteralLike(node)||ts.isNumericLiteral(node))return node.text;
              if(ts.isArrayLiteralExpression(node))return node.elements.map(literal);
              if(ts.isObjectLiteralExpression(node)){
                const obj=Object.create(null);
                for(const prop of node.properties){
                  if(!ts.isPropertyAssignment(prop))continue;
                  const key=prop.name?.text;
                  if(typeof key==='string'&&key!=='__proto__')obj[key]=literal(prop.initializer);
                }
                return obj;
              }
              return undefined;
            };
            const themeCss = () => {
              const path=Object.keys(project.files).find(p=>/^tailwind[.]config[.](?:js|ts|mjs|cjs)$/.test(p));
              if(!path)return '';
              const ast=ts.createSourceFile(path,project.files[path],ts.ScriptTarget.Latest,true);
              let config;
              for(const stmt of ast.statements){
                if(ts.isExportAssignment(stmt))config=literal(stmt.expression);
                else if(ts.isExpressionStatement(stmt)&&ts.isBinaryExpression(stmt.expression)&&stmt.expression.left.getText(ast)==='module.exports')config=literal(stmt.expression.right);
              }
              const theme=config?.theme?.extend??config?.theme;
              if(!theme)return '';
              const validKey=k=>/^[a-zA-Z0-9_-]+$/.test(k);
              const validValue=v=>typeof v==='string'&&v.length<300&&!/[{};<>]/.test(v)&&!/url[(]/i.test(v);
              const vars=[],frames=[];
              const flatten=(obj,prefix)=>{for(const [key,value] of Object.entries(obj??{})){if(!validKey(key))continue;const token=prefix+(key==='DEFAULT'?'':'-'+key);if(validValue(value))vars.push('--'+token+':'+value+';');else if(value&&typeof value==='object'&&!Array.isArray(value))flatten(value,token);}};
              flatten(theme.colors,'color');flatten(theme.spacing,'spacing');flatten(theme.borderRadius,'radius');flatten(theme.animation,'animate');
              for(const [key,value] of Object.entries(theme.fontFamily??{})){const text=Array.isArray(value)?value.join(','):value;if(validKey(key)&&validValue(text))vars.push('--font-'+key+':'+text+';');}
              for(const [name,steps] of Object.entries(theme.keyframes??{})){
                if(!validKey(name)||!steps||typeof steps!=='object')continue;
                const rules=[];
                for(const [step,props] of Object.entries(steps)){
                  if(!/^(?:from|to|[0-9]{1,3}%)$/.test(step))continue;
                  const declarations=Object.entries(props??{}).filter(([k,v])=>validKey(k)&&validValue(v)).map(([k,v])=>k.replace(/[A-Z]/g,c=>'-'+c.toLowerCase())+':'+v+';');
                  if(declarations.length)rules.push(step+'{'+declarations.join('')+'}');
                }
                if(rules.length)frames.push('@keyframes '+name+'{'+rules.join('')+'}');
              }
              return '@theme{'+vars.join('')+frames.join('')+'}';
            };
            const theme=themeCss();
            if(theme){const style=document.createElement('style');style.type='text/tailwindcss';style.textContent=theme;document.head.appendChild(style);}
			window.__zeaProjectFactories = factories;
			const own = (object, key) => Object.prototype.hasOwnProperty.call(object, key);
			const showError = message => {
				const box = document.getElementById('preview-error');
				box.hidden = false; box.textContent = String(message);
			};
			window.addEventListener('error', e => showError(e.message));
			window.addEventListener('unhandledrejection', e => showError(e.reason));
			const allRoutes = Object.keys(project.routes).sort();
            const routes = allRoutes.filter(path=>!path.includes('['));
			if (entry) routes.unshift('#component');
			let route = entry ? '#component' : routes.includes('/') ? '/' : routes[0];
			let changeRoute = () => {};
			const normalize = name => {
				const parts = [];
				for (const part of name.split('/')) {
					if (!part || part === '.') continue;
					if (part === '..') { if (!parts.length) return ''; parts.pop(); }
					else parts.push(part);
				}
				return parts.join('/');
			};
			const resolveFile = (from, name) => {
				let bases = [];
				if (name.startsWith('.')) bases = [normalize(from.split('/').slice(0,-1).join('/') + '/' + name)];
				else if (name.startsWith('@/')) bases = [name.slice(2), 'src/' + name.slice(2)];
				else return;
				for (const base of bases) {
					if (!base) continue;
					for (const candidate of [base, ...['.tsx','.ts','.jsx','.js','.mjs','.cjs','.css','.json','/index.tsx','/index.ts','/index.jsx','/index.js','/index.mjs','/index.cjs'].map(ext => base+ext)]) {
						if (own(project.files,candidate)) return candidate;
					}
				}
			};
			            const matchRoute = path => {
              if(own(project.routes,path))return {file:project.routes[path],params:{}};
              const parts=path.split('/').filter(Boolean);
              for(const pattern of allRoutes.filter(p=>p.includes('['))){
                const segments=pattern.split('/').filter(Boolean);
                if(segments.length!==parts.length)continue;
                const params=Object.create(null);let matches=true;
                for(let i=0;i<segments.length;i++){
                  const seg=segments[i];
                  if(seg.startsWith('[')&&seg.endsWith(']')&&!seg.includes('...')){
                    try{params[seg.slice(1,-1)]=decodeURIComponent(parts[i]);}catch{matches=false;break;}
                  }else if(seg!==parts[i]){matches=false;break;}
                }
                if(matches)return {file:project.routes[pattern],params};
              }
              return null;
            };
            if(!entry&&typeof preferredRoute==='string'&&matchRoute(preferredRoute))route=preferredRoute;
            const reportRoute=()=>{try{parent.postMessage({type:'zea-artifact-route',route},'*')}catch{}};
            const navigate = href => {
				const target = typeof href === 'string' ? href : href?.pathname;
				if (!target || !target.startsWith('/') || target.startsWith('//')) return;
				const path = target.split(/[?#]/)[0].replace(/\\/$/,'') || '/';
				if (matchRoute(path)) {const error=document.getElementById('preview-error');error.hidden=true;error.textContent=''; route=path; changeRoute(path); reportRoute(); }
				else showError('Page not generated: '+path);
			};
			const Link = ({href, children, onClick, ...props}) => React.createElement('a', {
				...props, href: typeof href==='string' ? href : '#',
				onClick: event => { event.preventDefault(); onClick?.(event); navigate(href); }
			},children);
			const router = {push:navigate, replace:navigate, back:()=>navigate('/'), refresh:()=>changeRoute(route)};
			document.addEventListener('click', event => {
				const anchor=event.target.closest?.('a');
				if (!anchor || event.defaultPrevented) return;
				event.preventDefault(); navigate(anchor.getAttribute('href'));
			});
			function load(path) {
				if (own(cache,path)) return cache[path].exports;
				let source = project.files[path];
				for (const [ref, url] of imageUrls) source = source.split(ref).join(url);
				if (path.endsWith('.css')) {
					const style=document.createElement('style'); style.type='text/tailwindcss';style.textContent=source.replace(/@tailwind[ ]+(?:base|components|utilities)[ ]*;/g,''); document.head.appendChild(style);
					cache[path]={exports:{}}; return cache[path].exports;
				}
				if (path.endsWith('.json')) { cache[path]={exports:JSON.parse(source)}; return cache[path].exports; }
				const transformLayout = context => root => {
					const visit = node => {
						if ((ts.isJsxOpeningElement(node)||ts.isJsxClosingElement(node)||ts.isJsxSelfClosingElement(node)) &&
							ts.isIdentifier(node.tagName) && ['html','body'].includes(node.tagName.text)) {
							const tag=ts.factory.createIdentifier('div');
							if(ts.isJsxOpeningElement(node)) return ts.factory.updateJsxOpeningElement(node,tag,node.typeArguments,node.attributes);
							if(ts.isJsxClosingElement(node)) return ts.factory.updateJsxClosingElement(node,tag);
							return ts.factory.updateJsxSelfClosingElement(node,tag,node.typeArguments,node.attributes);
						}
						return ts.visitEachChild(node,visit,context);
					};
					return ts.visitNode(root,visit);
				};
				const compiled=ts.transpileModule(source,{
					fileName:path,reportDiagnostics:true,
					compilerOptions:{jsx:ts.JsxEmit.React,target:ts.ScriptTarget.ES2020,module:ts.ModuleKind.CommonJS,esModuleInterop:true},
					transformers:{before:[hoistModuleImports,transformLayout]}
				});
				const errors=(compiled.diagnostics||[]).filter(d=>d.category===ts.DiagnosticCategory.Error);
				if(errors.length) throw Error(path+': '+errors.map(d=>ts.flattenDiagnosticMessageText(d.messageText,'\\n')).join('\\n'));
				const node=document.createElement('script');
				node.textContent='window.__zeaProjectFactories['+JSON.stringify(path)+']=function(module,exports,require){\\n'+compiled.outputText+'\\n};';
				document.body.appendChild(node); node.remove();
				const module={exports:{}}; cache[path]=module;
				const require = name => {
					if(name==='react')return React;
					if(name==='react-dom'||name==='react-dom/client')return ReactDOM;
                    if(name==='lucide-react')return window.LucideReact;
                    if(name==='framer-motion'||name==='motion/react')return window.Motion;
                    if(name==='canvas-confetti')return window.confetti;
                    if(name==='next/font/google'||name==='next/font/local')return previewFonts;
                    if(name==='next/dynamic')return previewDynamic;
                    if(window.__zeaPreviewPackages&&Object.prototype.hasOwnProperty.call(window.__zeaPreviewPackages,name))return window.__zeaPreviewPackages[name];
					if(name==='next/link')return Link;
					if(name==='next/navigation'||name==='next/router')return {useRouter:()=>router,usePathname:()=>route,useSearchParams:()=>new URLSearchParams(),useParams:()=>matchRoute(route)?.params??{},notFound:()=>{throw Error('Page not found')},redirect:navigate};
					if(name==='next/image')return ({src,alt,...props})=>React.createElement('img',{...props,src:typeof src==='string'?src:src?.src,alt});
					const file=resolveFile(path,name);
					if(file)return load(file);

					// create-next-app's default CSS is optional; the local Tailwind runtime supplies utilities.
					if(name==='./globals.css'){
						const styles=Object.keys(project.files).filter(p=>p.endsWith('/globals.css'));
						if(styles.length===1)return load(styles[0]);
						return {};
					}
					if(name.startsWith('.')||name.startsWith('@/'))throw Error(path+': missing local project file '+name);
                    throw Error(path+': unsupported preview dependency '+name+' (not in the local browser package registry)');
				};
				if(typeof factories[path]!=='function')throw Error('Could not compile '+path);
				loading.push(path);
                try { factories[path](module,module.exports,require); }
                catch(error) {
                    delete cache[path];
                    const message = error instanceof Error ? error.message : String(error);
                    throw Error(path+': '+message+(loading.length>1?' (import chain: '+loading.join(' -> ')+')':''));
                }
                finally { loading.pop(); }
				// A common generated-project mismatch is a named component export
				// imported as default. Adapt only the exact filename-matched component.
				const componentName = path.split('/').pop().replace(/\\.(?:tsx|jsx)$/,'');
				if ((path.endsWith('.tsx') || path.endsWith('.jsx')) &&
					!own(module.exports,'default') && own(module.exports,componentName)) {
					const component=module.exports[componentName];
					if(typeof component==='function' || (component && typeof component==='object')) module.exports.default=component;
				}
				return module.exports;
			}
			function Website(){
                const [path,setPath]=React.useState(route);
                changeRoute=setPath;
                return React.createElement(React.Fragment,null,
                    React.createElement('div',{style:{position:'fixed',right:'12px',bottom:'12px',zIndex:2147483647,display:'flex',gap:'8px',alignItems:'center',padding:'8px 12px',borderRadius:'8px',background:'#172033',color:'#fff',fontSize:'12px',boxShadow:'0 4px 20px #0005'}},
                        React.createElement('span',null,path==='#component'?'Component preview':'Website preview'),
                        React.createElement('select',{value:path,onChange:e=>{if(e.target.value==='#component'){route='#component';changeRoute(route)}else navigate(e.target.value)},style:{background:'#263348',color:'#fff',padding:'4px 8px'}},(routes.includes(path)?routes:[...routes,path]).map(p=>React.createElement('option',{key:p,value:p},p==='#component'?entry:p)))),
                    React.createElement(RouteBoundary,{key:path},React.createElement(RoutePage,{path})));
            }
            class RouteBoundary extends React.Component{
                constructor(props){super(props);this.state={error:null}}
                static getDerivedStateFromError(error){return {error}}
                render(){return this.state.error?React.createElement('section',{style:{padding:'20px',background:'#450a0a',color:'#fecaca',whiteSpace:'pre-wrap',fontFamily:'monospace'}},'This route could not render: '+this.state.error.message+'\\nUse the route picker to open another page. Repair the named source file in the workbench.'):this.props.children}
            }
            function RoutePage({path}){
                const componentMode=path==='#component' && entry;
                const matched=componentMode?{file:entry,params:{}}:matchRoute(path);
                const file=matched?.file;
                if(!file)throw Error('Page not generated: '+path);
                const Component=load(file).default;
                if(typeof Component!=='function' && typeof Component!=='object')throw Error('No default page component in '+file);
                const props={key:path,params:matched.params,searchParams:{}};
                const asyncPage=typeof Component==='function'&&Component.constructor?.name==='AsyncFunction';
                const [resolved,setResolved]=React.useState(null);
                React.useEffect(()=>{
                  if(!asyncPage)return;
                  let cancelled=false;
                  setResolved(null);
                  Promise.resolve().then(()=>Component(props)).then(value=>{if(!cancelled)setResolved({path,value});}).catch(error=>{if(!cancelled)showError(error.message||error)});
                  return()=>{cancelled=true};
                },[path,Component]);
                let page=asyncPage?(resolved?.path===path?resolved.value:React.createElement('p',{style:{padding:16}},'Preparing route...')):React.createElement(Component,props);
                const appRoot=file.startsWith('src/app/')?'src/app':'app';
                const folders=file.slice(appRoot.length+1).split('/').slice(0,-1);
                for(let i=folders.length;!componentMode && (file.startsWith('app/')||file.startsWith('src/app/')) && i>=0;i--){
                    const dir=[appRoot,...folders.slice(0,i)].join('/');
                    const layout=['.tsx','.jsx','.ts','.js'].map(ext=>dir+'/layout'+ext).find(p=>own(project.files,p));
                    if(layout){const Layout=load(layout).default;if(Layout)page=React.createElement(Layout,null,page);}
                }
                return page;
            }
            try { ReactDOM.createRoot(document.getElementById('root')).render(React.createElement(Website)); reportRoute(); }
			catch(error){showError(error.message);}
		})();
	`
	);
}

export async function createReactPreview(source: string): Promise<string> {
	if (source.length > 200_000) throw new Error('Component exceeds the preview size limit.');
	const scripts = [
		...(await loadRuntime()),
		storageBootstrap,
		...(await loadDependencyScripts([source]))
	];
	const encodedSource = JSON.stringify(source).replace(/</g, '\\u003c');
	const bootstrap = `
        ${importHoistBootstrap}
		const showError = (message) => {
			const box = document.getElementById('preview-error');
			box.hidden = false;
			box.textContent = String(message);
		};
		window.addEventListener('error', event => showError(event.message));
		window.addEventListener('unhandledrejection', event => showError(event.reason));
		try {
			const compiled = ts.transpileModule(${encodedSource}, {
				fileName: 'component.tsx', reportDiagnostics: true,
				compilerOptions: {
					jsx: ts.JsxEmit.React, target: ts.ScriptTarget.ES2020,
					module: ts.ModuleKind.CommonJS, esModuleInterop: true
				}, transformers:{before:[hoistModuleImports]}
			});
			const errors = (compiled.diagnostics || []).filter(d => d.category === ts.DiagnosticCategory.Error);
			if (errors.length) throw new Error(errors.map(d => ts.flattenDiagnosticMessageText(d.messageText, '\\n')).join('\\n'));
			const execute = document.createElement('script');
			execute.textContent = '(() => { const exports = {}; const module = { exports }; const require = window.previewRequire; ' +
				compiled.outputText + '\\n; const Component = module.exports.default || module.exports; ReactDOM.createRoot(document.getElementById("root")).render(React.createElement(Component)); })();';
			document.body.appendChild(execute);
		} catch (error) { showError(error.message); }
	`;
	const adapter = `
        ${frameworkAdapters}
		window.previewRequire = function(name) {
			if (name === 'react') return React;
			if (name === 'react-dom'||name==='react-dom/client') return ReactDOM;
            if(name==='lucide-react')return window.LucideReact;
            if(name==='framer-motion'||name==='motion/react')return window.Motion;
            if(name==='canvas-confetti')return window.confetti;
                    if(name==='next/font/google'||name==='next/font/local')return previewFonts;
                    if(name==='next/dynamic')return previewDynamic;
                    if(window.__zeaPreviewPackages&&Object.prototype.hasOwnProperty.call(window.__zeaPreviewPackages,name))return window.__zeaPreviewPackages[name];
			if (name === 'next/link') return function Link({href, children, ...props}) {
				return React.createElement('a', {...props, href: '#', onClick: e => e.preventDefault()}, children);
			};
			throw new Error('Unsupported preview dependency: ' + name + '. Download the project to run it with Next.js.');
		};
	`;
	return (
		'<!doctype html><html><head><meta charset="utf-8">' +
		'<meta name="viewport" content="width=device-width, initial-scale=1">' +
		"<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'; object-src 'none'; frame-src 'none'\">" +
		'<style>@layer base{body{margin:0;background:#0f172a;color:#f8fafc;font-family:system-ui,sans-serif}}#preview-error{white-space:pre-wrap;padding:16px;color:#fecaca;background:#450a0a}</style>' +
		scripts.map(script).join('') +
		'</head><body><pre id="preview-error" hidden></pre><div id="root"></div>' +
		script(adapter) +
		script(bootstrap) +
		'</body></html>'
	);
}
