import type { SourceArtifact } from './sourceArtifacts';
import type { WebsiteProject } from './websiteProject';

export const canPreviewReact = (artifact: SourceArtifact | undefined): boolean =>
	!!artifact && artifact.type === 'source' &&
	(['tsx', 'jsx', 'typescriptreact', 'javascriptreact'].includes(artifact.language ?? '') ||
	 /\bfrom\s*['"](?:react|next\/[^'"]+)['"]/.test(artifact.content)) &&
	(/\bexport\s+default\b/.test(artifact.content) ||
		(!!artifact.filename?.includes('/') && /\.(?:tsx|jsx)$/.test(artifact.filename ?? '') &&
			/\bexport\s+(?:const|function|class)\s+[A-Z][A-Za-z0-9_$]*\b/.test(artifact.content)));

const runtimeFiles = ['react.production.min.js', 'react-dom.production.min.js', 'typescript.js', 'index.global.js'];
let runtime: Promise<string[]> | undefined;

function loadRuntime() {
	if (!runtime) runtime = Promise.all(runtimeFiles.map(async (file) => {
		const response = await fetch('/artifact-runtime/' + file);
		if (!response.ok) throw new Error('Local preview runtime is not available.');
		return response.text();
	})).catch((error) => { runtime = undefined; throw error; });
	return runtime;
}

// Only trusted local runtime scripts are embedded. Model code is serialized as data,
// then compiled and executed exclusively inside a unique-origin sandboxed iframe.
const script = (body: string) => '<script>' + body.replace(/<\/script/gi, '<\\/script') + '</script>';

const previewHtml = (scripts: string[], body: string) =>
	'<!doctype html><html><head><meta charset="utf-8">' +
	'<meta name="viewport" content="width=device-width, initial-scale=1">' +
	'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\'; style-src \'unsafe-inline\'; img-src data: blob:; font-src data:; connect-src \'none\'; base-uri \'none\'; form-action \'none\'; object-src \'none\'; frame-src \'none\'">' +
	'<style>body{margin:0;background:#0f172a;color:#f8fafc;font-family:system-ui,sans-serif}#preview-error{white-space:pre-wrap;padding:16px;color:#fecaca;background:#450a0a}</style>' +
	scripts.map(script).join('') + '</head><body><pre id="preview-error" hidden></pre><div id="root"></div>' +
	script(body) + '</body></html>';

/** Multi-file client-side website simulator. No npm install, server processes, or host filesystem access. */
export async function createWebsitePreview(project: WebsiteProject, images: Record<string, string> = {}, entry?: string): Promise<string> {
	if (Object.keys(project.files).length > 100 ||
		Object.values(project.files).reduce((size, content) => size + content.length, 0) > 1_000_000) {
		throw new Error('Website exceeds the preview size limit.');
	}
	const scripts = await loadRuntime();
	const data = JSON.stringify(project).replace(/</g, '\\u003c');
	if (Object.values(images).reduce((size, value) => size + value.length, 0) > 32_000_000)
		throw new Error('Generated image assets exceed the preview size limit.');
	const imageData = JSON.stringify(images).replace(/</g, '\\u003c');
	if (entry && !Object.prototype.hasOwnProperty.call(project.files, entry)) throw new Error('The selected component is not in the project.');
	const entryData = JSON.stringify(entry ?? null).replace(/</g, '\\u003c');
	return previewHtml(scripts, `
		(() => {
			const project = ${data};
			const entry = ${entryData};
			const imageUrls = Object.entries(${imageData}).map(([source, data]) => {
				const match = data.match(/^data:(image[/](?:png|jpeg|webp));base64,([A-Za-z0-9+/=]+)$/);
				if (!match) return null;
				const bytes = Uint8Array.from(atob(match[2]), char => char.charCodeAt(0));
				return [source, URL.createObjectURL(new Blob([bytes], {type: match[1]}))];
			}).filter(Boolean).sort((a,b)=>b[0].length-a[0].length);
			const factories = Object.create(null), cache = Object.create(null);
			window.__zeaProjectFactories = factories;
			const own = (object, key) => Object.prototype.hasOwnProperty.call(object, key);
			const showError = message => {
				const box = document.getElementById('preview-error');
				box.hidden = false; box.textContent = String(message);
			};
			window.addEventListener('error', e => showError(e.message));
			window.addEventListener('unhandledrejection', e => showError(e.reason));
			const routes = Object.keys(project.routes).sort();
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
					for (const candidate of [base, ...['.tsx','.ts','.jsx','.js','.css','.json','/index.tsx','/index.ts','/index.jsx','/index.js'].map(ext => base+ext)]) {
						if (own(project.files,candidate)) return candidate;
					}
				}
			};
			const navigate = href => {
				const target = typeof href === 'string' ? href : href?.pathname;
				if (!target || !target.startsWith('/') || target.startsWith('//')) return;
				const path = target.split(/[?#]/)[0].replace(/\\/$/,'') || '/';
				if (own(project.routes,path)) { route=path; changeRoute(path); }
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
					const style=document.createElement('style'); style.textContent=source; document.head.appendChild(style);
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
					transformers:{before:[transformLayout]}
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
					if(name==='next/link')return Link;
					if(name==='next/navigation'||name==='next/router')return {useRouter:()=>router,usePathname:()=>route,useSearchParams:()=>new URLSearchParams()};
					if(name==='next/image')return ({src,alt,...props})=>React.createElement('img',{...props,src:typeof src==='string'?src:src?.src,alt});
					const file=resolveFile(path,name);
					if(file)return load(file);
					// create-next-app's default CSS is optional; the local Tailwind runtime supplies utilities.
					if(name==='./globals.css'){
						const styles=Object.keys(project.files).filter(p=>p.endsWith('/globals.css'));
						if(styles.length===1)return load(styles[0]);
						return {};
					}
					throw Error(path+': missing or unsupported dependency '+name);
				};
				if(typeof factories[path]!=='function')throw Error('Could not compile '+path);
				factories[path](module,module.exports,require);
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
				const componentMode=path==='#component' && entry;
				const file=componentMode?entry:project.routes[path];
				const Component=load(file).default;
				if(typeof Component!=='function' && typeof Component!=='object')throw Error('No default page component in '+file);
				let page=React.createElement(Component,{key:path});
				const appRoot=file.startsWith('src/app/')?'src/app':'app';
				const folders=file.slice(appRoot.length+1).split('/').slice(0,-1);
				for(let i=folders.length;!componentMode && i>=0;i--){
					const dir=[appRoot,...folders.slice(0,i)].join('/');
					const layout=['.tsx','.jsx','.ts','.js'].map(ext=>dir+'/layout'+ext).find(p=>own(project.files,p));
					if(layout){ const Layout=load(layout).default; if(Layout)page=React.createElement(Layout,null,page); }
				}
				return React.createElement(React.Fragment,null,
					React.createElement('div',{style:{display:'flex',gap:'8px',alignItems:'center',padding:'8px 12px',background:'#172033',color:'#fff',fontSize:'12px'}},
						React.createElement('span',null,componentMode?'Component preview':'Website preview'),
						React.createElement('select',{value:path,onChange:e=>{if(e.target.value==='#component'){route='#component';changeRoute(route)}else navigate(e.target.value)},style:{background:'#263348',color:'#fff',padding:'4px 8px'}},routes.map(p=>React.createElement('option',{key:p,value:p},p==='#component'?entry:p)))),
					page);
			}
			try { ReactDOM.createRoot(document.getElementById('root')).render(React.createElement(Website)); }
			catch(error){showError(error.message);}
		})();
	`);
}

export async function createReactPreview(source: string): Promise<string> {
	if (source.length > 200_000) throw new Error('Component exceeds the preview size limit.');
	const scripts = await loadRuntime();
	const encodedSource = JSON.stringify(source).replace(/</g, '\\u003c');
	const bootstrap = `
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
				}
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
		window.previewRequire = function(name) {
			if (name === 'react') return React;
			if (name === 'react-dom') return ReactDOM;
			if (name === 'next/link') return function Link({href, children, ...props}) {
				return React.createElement('a', {...props, href: '#', onClick: e => e.preventDefault()}, children);
			};
			throw new Error('Unsupported preview dependency: ' + name + '. Download the project to run it with Next.js.');
		};
	`;
	return '<!doctype html><html><head><meta charset="utf-8">' +
		'<meta name="viewport" content="width=device-width, initial-scale=1">' +
		'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\'; style-src \'unsafe-inline\'; img-src data: blob:; font-src data:; connect-src \'none\'; base-uri \'none\'; form-action \'none\'; object-src \'none\'; frame-src \'none\'">' +
		'<style>body{margin:0;background:#0f172a;color:#f8fafc;font-family:system-ui,sans-serif}#preview-error{white-space:pre-wrap;padding:16px;color:#fecaca;background:#450a0a}</style>' +
		scripts.map(script).join('') + '</head><body><pre id="preview-error" hidden></pre><div id="root"></div>' +
		script(adapter) + script(bootstrap) + '</body></html>';
}
