import { safeArtifactPath, type SourceArtifact } from './sourceArtifacts';

const excluded = new Set([
	'node_modules',
	'.next',
	'.git',
	'dist',
	'build',
	'coverage',
	'__pycache__'
]);
const supported =
	/\.(?:tsx|jsx|ts|js|mjs|cjs|css|scss|html|json|md|txt|csv|tsv|svg|yaml|yml|py|pyi|c|h|cpp|cc|cxx|hpp|cs|java|kt|kts|go|rs|rb|php|swift|dart|lua|r|sql|sh|ps1|bash|zsh|pl|scala|ex|exs|erl|hrl|hs|clj|cljs|fs|fsx|vb|asm|s|zig|vue|svelte|astro|toml|xml|ini|gradle|cmake|proto|graphql|gql|ipynb|mod|sum|lock|tex|m|mm|ml|mli|f90|f95|cob|sol|jl|nim|cr|v|wat)$/i;
const limit = 1_000_000;
export function allowedProjectFile(path: string): boolean {
	return (
		!!safeArtifactPath(path) &&
		path.split('/').every((part) => !part.startsWith('.') && !excluded.has(part.toLowerCase())) &&
		(supported.test(path) ||
			/(?:^|\/)(?:Dockerfile|Makefile|CMakeLists\.txt|Gemfile|Rakefile|Procfile|Cargo\.toml|go\.mod|go\.sum)$/i.test(
				path
			)) &&
		!/(?:^|\/)(?:credentials|secrets|service-account)(?:[.-]|$)/i.test(path)
	);
}
function artifact(path: string, content: string): SourceArtifact {
	return {
		type: 'source',
		filename: path,
		language: path.split('.').pop()?.toLowerCase() ?? 'text',
		content
	};
}
export async function importLocalProject(files: FileList | File[]): Promise<SourceArtifact[]> {
	const result: SourceArtifact[] = [];
	let bytes = 0;
	for (const file of Array.from(files)) {
		const path = file.webkitRelativePath?.split('/').slice(1).join('/') || file.name;
		if (!allowedProjectFile(path)) continue;
		if (result.length >= 100 || bytes + file.size > limit)
			throw Error('Project exceeds 100 files or 1 MB of source.');
		bytes += file.size;
		try {
			result.push(
				artifact(path, new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer()))
			);
		} catch {
			continue;
		}
	}
	if (!result.length) throw Error('No supported source files found in the folder.');
	return result;
}
export async function importInterpreterProject(
	worker: Worker,
	folder: string
): Promise<SourceArtifact[]> {
	const root = folder
		.trim()
		.replace(/\/$/, '')
		.replace(/^\/mnt\/uploads\//, '');
	if (!/^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,79}$/.test(root) || root === '.' || root === '..')
		throw Error('Enter one project folder directly under /mnt/uploads.');
	const base = '/mnt/uploads/' + root;
	const request = (type: string, path: string) =>
		new Promise<any>((resolve, reject) => {
			const id = 'zea-project-' + crypto.randomUUID();
			const cleanup = () => {
				clearTimeout(timeout);
				worker.removeEventListener('message', handler);
			};
			const handler = (event: MessageEvent) => {
				if (event.data?.id !== id) return;
				cleanup();
				if (event.data.error || event.data.stderr)
					reject(Error(String(event.data.error ?? event.data.stderr)));
				else resolve(event.data);
			};
			const timeout = setTimeout(() => {
				cleanup();
				reject(Error('Interpreter file request timed out.'));
			}, 30000);
			worker.addEventListener('message', handler);
			worker.postMessage({ id, type, path });
		});
	const result: SourceArtifact[] = [];
	let bytes = 0,
		visited = 0;
	async function walk(relative: string, depth: number) {
		if (depth > 8 || ++visited > 100) throw Error('Project directory exceeds traversal limits.');
		const listing = await request('fs:list', base + (relative ? '/' + relative : ''));
		for (const item of listing.entries ?? []) {
			if (
				typeof item.name !== 'string' ||
				!safeArtifactPath(item.name) ||
				item.name.includes('/') ||
				item.name.startsWith('.') ||
				excluded.has(item.name.toLowerCase())
			)
				continue;
			const path = (relative ? relative + '/' : '') + item.name;
			if (item.type === 'directory') {
				await walk(path, depth + 1);
				continue;
			}
			if (item.type !== 'file' || !allowedProjectFile(path)) continue;
			if (
				result.length >= 100 ||
				!Number.isFinite(item.size) ||
				item.size < 0 ||
				bytes + item.size > limit
			)
				throw Error('Project exceeds 100 files or 1 MB of source.');
			const res = await request('fs:read', base + '/' + path);
			if (!(res.data instanceof ArrayBuffer) || bytes + res.data.byteLength > limit)
				throw Error('Invalid or oversized interpreter file.');
			bytes += res.data.byteLength;
			result.push(artifact(path, new TextDecoder('utf-8', { fatal: true }).decode(res.data)));
		}
	}
	await walk('', 0);
	if (!result.length)
		throw Error(
			'No source files found. The model may have described files without creating them, or the interpreter session may have ended.'
		);
	return result;
}
