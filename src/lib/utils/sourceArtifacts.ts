export type SourceArtifact = {
	type: string;
	content: string;
	language?: string;
	filename?: string;
	messageId?: string;
	complete?: boolean;
};

const extensions: Record<string, string> = {
	python: 'py',
	javascript: 'js',
	typescript: 'ts',
	jsx: 'jsx',
	tsx: 'tsx',
	'c++': 'cpp',
	cpp: 'cpp',
	'c#': 'cs',
	csharp: 'cs',
	ruby: 'rb',
	rust: 'rs',
	kotlin: 'kt',
	swift: 'swift',
	bash: 'sh',
	shell: 'sh',
	powershell: 'ps1',
	markdown: 'md',
	yaml: 'yaml',
	html: 'html',
	csv: 'csv',
	tsv: 'tsv',
	json: 'json',
	css: 'css',
	javascriptreact: 'jsx',
	typescriptreact: 'tsx',
	plaintext: 'txt',
	text: 'txt',
	go: 'go',
	java: 'java',
	sql: 'sql',
	php: 'php',
	dart: 'dart',
	perl: 'pl',
	lua: 'lua',
	scala: 'scala',
	r: 'r',
	dockerfile: 'dockerfile',
	makefile: 'makefile',
	haskell: 'hs',
	c: 'c',
	objectivec: 'm',
	objc: 'm',
	elixir: 'ex',
	erlang: 'erl',
	clojure: 'clj',
	fsharp: 'fs',
	visualbasic: 'vb',
	assembly: 'asm',
	zig: 'zig',
	vue: 'vue',
	svelte: 'svelte',
	astro: 'astro',
	julia: 'jl',
	nim: 'nim',
	crystal: 'cr',
	solidity: 'sol',
	fortran: 'f90',
	cobol: 'cob',
	ocaml: 'ml',
	toml: 'toml',
	xml: 'xml',
	graphql: 'graphql'
};

// Accept relative project filenames only; never export traversal or absolute paths.
export function safeArtifactPath(path: string): string | undefined {
	const parts = path.replace(/\\/g, '/').split('/');
	if (
		parts.some(
			(part) =>
				!part ||
				part === '.' ||
				part === '..' ||
				!/^[a-zA-Z0-9_.@()+\[\]-]+$/.test(part) ||
				/[. ]$/.test(part) ||
				/^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)/i.test(part)
		)
	)
		return;
	return parts.join('/');
}

export function extractSourceArtifacts(text: string): SourceArtifact[] {
	const result: SourceArtifact[] = [];
	const fences = /^([ 	]{0,3})(`{3,}|~{3,})([^\r\n]*)\r?\n/gm;
	let opening: RegExpExecArray | null;
	while ((opening = fences.exec(text))) {
		const marker = opening[2];
		const closing = new RegExp(
			'^[ \\t]{0,3}' + marker[0] + '{' + marker.length + ',}[ \\t]*\\r?$',
			'gm'
		);
		closing.lastIndex = fences.lastIndex;
		const end = closing.exec(text);
		if (!end) break;
		const info = opening[3].trim();
		const language = (info.split(/\s+/)[0] || 'text').toLowerCase();
		const content = text.slice(fences.lastIndex, end.index).replace(/\r?\n$/, '');
		fences.lastIndex = closing.lastIndex;
		if (!content.trim()) continue;
		const supplied = info.match(/(?:^|\s)(?:filename|file|path)=["']?([^\s"']+)/i)?.[1];
		const ext = extensions[language] ?? (/^[a-z0-9]{1,12}$/.test(language) ? language : 'txt');
		// Models commonly put the filename in a Markdown heading before the fence.
		const preceding = text.slice(0, opening.index).trimEnd().split(/\r?\n/).slice(-4).reverse();
		const headerPath = preceding
			.filter((line) => /^\s*(?:#{1,6}\s|(?:\*\*)?(?:file|path|filename)\s*:|`)/i.test(line))
			.map(
				(line) =>
					line.match(
						/(?:`|\b)((?:src\/)?(?:app|pages|components|lib|hooks|styles|utils|data|types|context|contexts|providers|services|assets|stores|store|features|modules|config|constants|routes)\/[a-zA-Z0-9_.@()+\[\]/-]+\.[a-zA-Z0-9]+|(?:package\.json|tsconfig\.json|next\.config\.[a-z]+|tailwind\.config\.[a-z]+|postcss\.config\.[a-z]+|index\.html))/
					)?.[1]
			)
			.find((path) => path?.toLowerCase().endsWith('.' + ext));
		const commentPath = content.match(
			/^\s*\/\/\s*((?:src\/)?(?:app|pages|components|lib|hooks|styles|utils|data|types|context|contexts|providers|services|assets|stores|store|features|modules|config|constants|routes)\/[a-zA-Z0-9_.@()+\[\]/-]+\.[a-zA-Z0-9]+)/
		)?.[1];
		const inferredPath = [headerPath, commentPath].find((path) =>
			path?.toLowerCase().endsWith('.' + ext)
		);
		result.push({
			type: 'source',
			content,
			language,
			filename:
				(supplied && safeArtifactPath(supplied)) ||
				(inferredPath && safeArtifactPath(inferredPath)) ||
				`source-${result.length + 1}.${ext}`
		});
	}
	if (!result.length && !opening) {
		const raw = detectRawReactComponent(text);
		if (raw) result.push(raw);
	}
	return result;
}

/** Recognize an unfenced, standalone client component, not ordinary prose. */
export function detectRawReactComponent(text: string): SourceArtifact | undefined {
	const code = text.trim();
	if (
		!/^(?:['"]use client['"]\s*;?\s*)?import\s/.test(code) ||
		!/\bexport\s+default\b/.test(code) ||
		!/<[A-Za-z][\w.:-]*(?:\s|>|\/)/.test(code) ||
		!/(?:\}|;)\s*$/.test(code) ||
		/^`{3,}|^~{3,}/m.test(code)
	)
		return;
	return { type: 'source', language: 'tsx', filename: 'component.tsx', content: code };
}

/** Terminal instructions still appear in chat, but are not delivered project source. */
export function isSourceFileArtifact(item: SourceArtifact): boolean {
	if (item.type !== 'source' || !item.content.trim()) return false;
	const shell = /^(?:bash|sh|shell|powershell|ps1|cmd|console|terminal|zsh|fish)$/i.test(
		item.language ?? ''
	);
	if (shell && (!item.filename || /^source-\d+\./i.test(item.filename))) return false;
	return !/^\s*\.\.\.\s*$/.test(item.content);
}
