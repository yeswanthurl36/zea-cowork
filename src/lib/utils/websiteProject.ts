import { safeArtifactPath, type SourceArtifact } from './sourceArtifacts';

export type WebsiteProject = {
	files: Record<string, string>;
	routes: Record<string, string>;
	warnings?: string[];
};

function localModule(
	files: Record<string, string>,
	from: string,
	target: string
): string | undefined {
	let bases: string[];
	if (target.startsWith('@/')) bases = [target.slice(2), 'src/' + target.slice(2)];
	else if (target.startsWith('.')) {
		const parts = from.split('/').slice(0, -1);
		for (const part of target.split('/')) {
			if (!part || part === '.') continue;
			if (part === '..') {
				if (!parts.length) return;
				parts.pop();
			} else parts.push(part);
		}
		bases = [parts.join('/')];
	} else return;
	for (const base of bases) {
		for (const candidate of [
			base,
			...[
				'.tsx',
				'.jsx',
				'.ts',
				'.js',
				'.mjs',
				'.cjs',
				'.css',
				'.json',
				'/index.tsx',
				'/index.jsx',
				'/index.ts',
				'/index.js',
				'/index.mjs',
				'/index.cjs'
			].map((ext) => base + ext)
		]) {
			if (Object.prototype.hasOwnProperty.call(files, candidate)) return candidate;
		}
	}
}

function namedExports(code: string): Set<string> {
	const names = new Set<string>();
	for (const match of code.matchAll(
		/\bexport\s+(?:declare\s+)?(?:async\s+)?(?:const|let|var|function|class|enum)\s+([A-Za-z_$][\w$]*)\b/g
	))
		names.add(match[1]);
	for (const match of code.matchAll(/\bexport\s*\{([^}]+)\}/g)) {
		for (const part of match[1].split(',')) {
			const name = part
				.trim()
				.split(/\s+as\s+/)
				.pop();
			if (name && /^[A-Za-z_$][\w$]*$/.test(name)) names.add(name);
		}
	}
	return names;
}

function requiredNamedImports(files: Record<string, string>): Map<string, Set<string>> {
	const result = new Map<string, Set<string>>();
	for (const [from, source] of Object.entries(files)) {
		for (const match of source.matchAll(
			/\bimport\s+(?!type\s)(?:[\w$]+\s*,\s*)?\{([^}]+)\}\s*from\s*['"]([^'"]+)['"]/g
		)) {
			const path = localModule(files, from, match[2]);
			if (!path) continue;
			const names = result.get(path) ?? new Set<string>();
			for (const part of match[1].split(',')) {
				const item = part.trim();
				if (item.startsWith('type ')) continue;
				const name = item.split(/\s+as\s+/)[0];
				if (/^[A-Za-z_$][\w$]*$/.test(name)) names.add(name);
			}
			if (names.size) result.set(path, names);
		}
	}
	return result;
}

/** Assemble the latest named files from the active chat branch. Shell instructions never run. */
export function collectWebsiteProject(
	artifacts: SourceArtifact[],
	allowComponentsOnly = false
): WebsiteProject | undefined {
	const files = Object.create(null) as Record<string, string>;
	const revisions = new Map<string, string[]>();
	for (const artifact of artifacts) {
		if (artifact.type !== 'source' || !artifact.filename) continue;
		const path = safeArtifactPath(artifact.filename);
		if (
			!path ||
			path
				.split('/')
				.some(
					(part) =>
						part.startsWith('.') ||
						['node_modules', 'dist', 'build', 'coverage'].includes(part.toLowerCase())
				) ||
			/^source-\d+\./i.test(path) ||
			/(?:^|\/)(?:credentials|secrets|service-account)(?:[.-]|$)/i.test(path) ||
			!/\.(?:tsx|jsx|ts|js|mjs|cjs|css|json)$/.test(path)
		)
			continue;
		files[path] = artifact.content;
		const versions = revisions.get(path) ?? [];
		versions.push(artifact.content);
		revisions.set(path, versions);
	}
	// A later explanatory snippet can reuse a filename without being a complete
	// replacement. Keep a prior compatible file when the newest revision removes
	// named exports that the assembled project's components still import.
	const warnings = new Set<string>();
	for (let pass = 0; pass < 5; pass++) {
		let changed = false;
		for (const [path, required] of requiredNamedImports(files)) {
			const versions = revisions.get(path) ?? [];
			if (versions.length < 2) continue;
			const current = namedExports(files[path]);
			if ([...required].every((name) => current.has(name))) continue;
			const compatible = versions
				.slice()
				.reverse()
				.find((code) => {
					const exports = namedExports(code);
					return [...required].every((name) => exports.has(name));
				});
			if (compatible && compatible !== files[path]) {
				files[path] = compatible;
				warnings.add(
					`Using the last compatible revision of ${path} (the newer snippet removes required exports).`
				);
				changed = true;
			}
		}
		if (!changed) break;
	}
	// Static diagnostics: do not label this a successful Next.js build.
	for (const [from, code] of Object.entries(files)) {
		if (!/\.(?:tsx|jsx|ts|js)$/.test(from)) continue;
		for (const match of code.matchAll(
			/\b(?:import|export)\s+(?:[^'";\n]+?\s+from\s*)?['"]((?:@\/|\.\.?\/)[^'"]+)['"]/g
		)) {
			const name = match[1];
			if (!localModule(files, from, name) && !/\.(?:css|scss|png|jpg|jpeg|svg|webp)$/.test(name))
				warnings.add('Missing local import ' + name + ' in ' + from + '.');
		}
		if (/^\s*\.\.\.\s*$|\/\/\s*(?:TODO|implement (?:this|here)|rest of (?:the )?code)/im.test(code))
			warnings.add('Possible incomplete placeholder in ' + from + '.');
	}
	const routes = Object.create(null) as Record<string, string>;
	for (const path of Object.keys(files)) {
		const match = path.match(/^(?:src\/)?app\/((?:[^/]+\/)*)page\.(?:tsx|jsx|ts|js)$/);
		if (!match) continue;
		const segment = match[1].replace(/\/$/, '');
		if (segment.includes('(') || segment.includes('@')) continue;
		routes['/' + segment] = path;
	}
	// Basic Pages Router and standalone React app support.
	if (!Object.keys(routes).length) {
		for (const path of Object.keys(files)) {
			const match = path.match(/^(?:src\/)?pages\/([^\[\]]+)\.(?:tsx|jsx|ts|js)$/);
			if (!match || match[1].startsWith('_') || match[1].startsWith('api/')) continue;
			const page = match[1].replace(/(?:^|\/)index$/, '').replace(/\/$/, '');
			routes['/' + page] = path;
		}
		if (!Object.keys(routes).length) {
			const entry = [
				'src/App.tsx',
				'src/App.jsx',
				'App.tsx',
				'App.jsx',
				'src/app.tsx',
				'src/app.jsx',
				'app.tsx',
				'app.jsx'
			].find((path) => Object.prototype.hasOwnProperty.call(files, path));
			if (entry) routes['/'] = entry;
		}
	}
	if (!Object.keys(routes).length && (!allowComponentsOnly || !Object.keys(files).length)) return;
	return { files, routes, ...(warnings.size ? { warnings: [...warnings].slice(0, 20) } : {}) };
}
