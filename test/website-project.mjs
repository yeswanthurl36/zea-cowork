import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';
registerHooks({ resolve(specifier, context, next) {
	return next(specifier === './sourceArtifacts' ? specifier + '.ts' : specifier, context);
}});
const { extractSourceArtifacts } = await import('../src/lib/utils/sourceArtifacts.ts');
const { collectWebsiteProject } = await import('../src/lib/utils/websiteProject.ts');
const fence = String.fromCharCode(96).repeat(3);
const block = (header, language, code) => [header, '*Generated file.*', '', fence + language, code, fence].join('\n');
const source = [
	block('### Root layout (`app/layout.tsx`)', 'tsx', 'export default function Layout({children}) { return <body>{children}</body>; }'),
	block('### Homepage (`app/page.tsx`)', 'tsx', 'export default function Home() {return <div>Home</div>}'),
	block('### Cart (`app/cart/page.tsx`)', 'tsx', 'export default function Cart() {return <div>Cart</div>}'),
	block('### Run locally', 'bash', 'npm run dev'),
	block('### Updated cart (`app/cart/page.tsx`)', 'tsx', 'export default function Cart() {return <div>Updated</div>}')
].join('\n\n');
const extracted = extractSourceArtifacts(source);
assert.equal(extracted[0].filename, 'app/layout.tsx');
assert.equal(extracted[2].filename, 'app/cart/page.tsx');
const project = collectWebsiteProject(extracted);
assert.deepEqual(Object.keys(project.routes).sort(), ['/', '/cart']);
assert.equal(Object.keys(project.files).length, 3);
assert.match(project.files['app/cart/page.tsx'], /Updated/);
assert.equal(collectWebsiteProject([{type:'source',filename:'app/homepage.tsx',content:'not a page'}]), undefined);
const componentsOnly = collectWebsiteProject([
	{type:'source',filename:'components/Projects.tsx',content:'import ProjectCard from "@/components/ProjectCard";'},
	{type:'source',filename:'components/ProjectCard.tsx',content:'export default function ProjectCard(){ return <div>Card</div>; }'},
	{type:'source',filename:'lib/data.ts',content:'export const projects = [];'}
], true);
assert.equal(Object.keys(componentsOnly.files).length, 3);
assert.equal(Object.keys(componentsOnly.routes).length, 0);
const incompatible = collectWebsiteProject([
	{type:'source',filename:'app/page.tsx',content:'import { projects } from "@/lib/data"; export default function Home(){return <div>{projects.map(x=>x.name)}</div>}'},
	{type:'source',filename:'lib/data.ts',content:'export const projects = [{name:"demo"}];'},
	{type:'source',filename:'lib/data.ts',content:'export async function getProjects() {return [];}'}
]);
assert.match(incompatible.files['lib/data.ts'], /export const projects/);
assert.match(incompatible.warnings[0], /lib\/data.ts/);
const compatible = collectWebsiteProject([
	{type:'source',filename:'app/page.tsx',content:'import { projects } from "@/lib/data"; export default function Home(){return null}'},
	{type:'source',filename:'lib/data.ts',content:'export const projects = [1];'},
	{type:'source',filename:'lib/data.ts',content:'export const projects = [2];'}
]);
assert.match(compatible.files['lib/data.ts'], /\[2\]/);
assert.equal(compatible.warnings, undefined);
console.log('Website project collection tests passed');
