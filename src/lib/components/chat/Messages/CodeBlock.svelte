<script lang="ts">
	import { highlightCodeBlock } from '$lib/utils/codeHighlight';
	import { toast } from 'svelte-sonner';
	import { getContext, onMount, tick, onDestroy } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { config, pyodideWorker as pyodideWorkerStore, visibleControls } from '$lib/stores';

	import { createPyodideWorker } from '$lib/pyodide/createPyodideWorker';
	import { executeCode } from '$lib/apis/utils';
	import {
		copyToClipboard,
		initMermaid,
		renderMermaidDiagram,
		renderVegaVisualization,
		unescapeHtml
	} from '$lib/utils';

	import 'highlight.js/styles/github-dark.min.css';
	import equal from 'fast-deep-equal';

	import CodeEditor from '$lib/components/common/CodeEditor.svelte';
	import DiffBlock from './DiffBlock.svelte';
	import SvgPanZoom from '$lib/components/common/SVGPanZoom.svelte';

	import ChevronUp from '$lib/components/icons/ChevronUp.svelte';
	import ChevronUpDown from '$lib/components/icons/ChevronUpDown.svelte';
	import CommandLine from '$lib/components/icons/CommandLine.svelte';
	import Cube from '$lib/components/icons/Cube.svelte';
	import Tooltip from '$lib/components/common/Tooltip.svelte';

	const i18n = getContext<Writable<i18nType>>('i18n');
	const markdown = getContext<{ allowRemoteContent: boolean; document?: boolean } | undefined>(
		'markdown'
	);

	export let id = '';
	export let edit = true;

	export let onSave = (e) => {};
	export let onUpdate = (e, codeBlockId = '') => {};
	export let onPreview = (e) => {};

	export let save = false;
	export let run = true;
	export let preview = false;
	export let collapsed = false;

	export let token;
	export let lang = '';
	$: sourceFilename =
		String(token?.lang ?? '').match(/(?:^|\s)(?:filename|file|path)=["']?([^\s"']+)/i)?.[1] ?? '';
	export let code = '';
	export let attributes = {};

	export let className = '';
	export let editorClassName = '';
	export let stickyButtonsClassName = 'top-0';

	let localPyodideWorker = null;

	let _code = '';
	$: _code = code;
	$: isDiff = ['diff', 'patch'].includes(lang.trim().toLowerCase());
	let editingDiff = false;

	let _token = null;

	let renderHTML = null;
	let renderError: { type: 'diagram' | 'visualization'; detail: string } | null = null;

	let highlightedCode: string | null = null;
	let highlightGeneration = 0;
	async function highlightDocument(code: string, language: string) {
		const generation = ++highlightGeneration;
		highlightedCode = null;
		try {
			const html = await highlightCodeBlock(code, language);
			if (generation === highlightGeneration) highlightedCode = html;
		} catch {
			// Keep the escaped source visible if a grammar cannot be loaded.
		}
	}
	$: if (markdown?.document && !edit && !isDiff) void highlightDocument(code, lang);
	let executing = false;

	let stdout = null;
	let stderr = null;
	let result = null;
	let files = null;

	let copied = false;
	let saved = false;

	let root: HTMLDivElement;
	let pointerFrame = 0;
	// Share the pointer position with the stylesheet, so the glass can light up beneath it.
	const track = (event: PointerEvent) => {
		if (event.pointerType === 'touch' || pointerFrame) return;
		const { clientX, clientY } = event;
		pointerFrame = requestAnimationFrame(() => {
			pointerFrame = 0;
			if (!root) return;
			const box = root.getBoundingClientRect();
			root.style.setProperty('--mx', `${clientX - box.left}px`);
			root.style.setProperty('--my', `${clientY - box.top}px`);
			root.style.setProperty('--glow', '1');
		});
	};
	const untrack = () => root?.style.setProperty('--glow', '0');

	const LANGUAGE_COLOURS: Record<string, string> = {
		bash: '#4ade80',
		sh: '#4ade80',
		shell: '#4ade80',
		zsh: '#4ade80',
		powershell: '#5aa9ff',
		python: '#fbd34d',
		py: '#fbd34d',
		javascript: '#f7df1e',
		js: '#f7df1e',
		typescript: '#4f9cff',
		ts: '#4f9cff',
		tsx: '#4f9cff',
		jsx: '#61dafb',
		html: '#ff8a4c',
		css: '#58a6ff',
		scss: '#f472b6',
		json: '#c4b5fd',
		yaml: '#f87171',
		yml: '#f87171',
		sql: '#38bdf8',
		java: '#fb923c',
		go: '#22d3ee',
		rust: '#f59e6c',
		c: '#93c5fd',
		cpp: '#7aa2f7',
		csharp: '#a78bfa',
		php: '#a5b4fc',
		ruby: '#fb7185',
		markdown: '#94a3b8',
		diff: '#fbbf24',
		svg: '#fbbf24',
		mermaid: '#f472b6'
	};
	const languageColour = (name: string) =>
		LANGUAGE_COLOURS[(name ?? '').trim().toLowerCase()] ?? 'var(--accent)';
	$: lineCount = (isDiff ? _code : code).replace(/\n$/, '').split('\n').length;
	// Syntax colours are for a dark surface, so the read-only highlighted block always gets one.
	$: hljsSurface = !(edit || markdown?.allowRemoteContent === false) && !markdown?.document;

	const collapseCodeBlock = () => {
		collapsed = !collapsed;
	};

	const saveCode = () => {
		saved = true;

		code = _code;
		onSave(code);

		setTimeout(() => {
			saved = false;
		}, 1000);
	};

	const copyCode = async () => {
		copied = true;
		await copyToClipboard(_code);

		setTimeout(() => {
			copied = false;
		}, 1000);
	};

	const previewCode = () => {
		onPreview(code);
	};

	const checkPythonCode = (str) => {
		// Check if the string contains typical Python syntax characters
		const pythonSyntax = [
			'def ',
			'else:',
			'elif ',
			'try:',
			'except:',
			'finally:',
			'yield ',
			'lambda ',
			'assert ',
			'nonlocal ',
			'del ',
			'True',
			'False',
			'None',
			' and ',
			' or ',
			' not ',
			' in ',
			' is ',
			' with '
		];

		for (let syntax of pythonSyntax) {
			if (str.includes(syntax)) {
				return true;
			}
		}

		// If none of the above conditions met, it's probably not Python code
		return false;
	};

	const executePython = async (code) => {
		result = null;
		stdout = null;
		stderr = null;
		files = null;

		executing = true;

		if ($config?.code?.engine === 'jupyter') {
			const output = await executeCode(localStorage.token, code).catch((error) => {
				toast.error(`${error}`);
				return null;
			});

			if (output) {
				if (output['stdout']) {
					stdout = output['stdout'];
					const stdoutLines = stdout.split('\n');

					for (const [idx, line] of stdoutLines.entries()) {
						if (line.startsWith('data:image/png;base64')) {
							if (files) {
								files.push({
									type: 'image/png',
									data: line
								});
							} else {
								files = [
									{
										type: 'image/png',
										data: line
									}
								];
							}

							if (stdout.includes(`${line}\n`)) {
								stdout = stdout.replace(`${line}\n`, ``);
							} else if (stdout.includes(`${line}`)) {
								stdout = stdout.replace(`${line}`, ``);
							}
						}
					}
				}

				if (output['result']) {
					result = output['result'];
					const resultLines = result.split('\n');

					for (const [idx, line] of resultLines.entries()) {
						if (line.startsWith('data:image/png;base64')) {
							if (files) {
								files.push({
									type: 'image/png',
									data: line
								});
							} else {
								files = [
									{
										type: 'image/png',
										data: line
									}
								];
							}

							if (result.includes(`${line}\n`)) {
								result = result.replace(`${line}\n`, ``);
							} else if (result.includes(`${line}`)) {
								result = result.replace(`${line}`, ``);
							}
						}
					}
				}

				output['stderr'] && (stderr = output['stderr']);
			}

			executing = false;
		} else {
			executePythonAsWorker(code);
		}
	};

	const executePythonAsWorker = async (code) => {
		let packages = [
			/\bimport\s+requests\b|\bfrom\s+requests\b/.test(code) ? 'requests' : null,
			/\bimport\s+bs4\b|\bfrom\s+bs4\b/.test(code) ? 'beautifulsoup4' : null,
			/\bimport\s+numpy\b|\bfrom\s+numpy\b/.test(code) ? 'numpy' : null,
			/\bimport\s+pandas\b|\bfrom\s+pandas\b/.test(code) ? 'pandas' : null,
			/\bimport\s+matplotlib\b|\bfrom\s+matplotlib\b/.test(code) ? 'matplotlib' : null,
			/\bimport\s+seaborn\b|\bfrom\s+seaborn\b/.test(code) ? 'seaborn' : null,
			/\bimport\s+sklearn\b|\bfrom\s+sklearn\b/.test(code) ? 'scikit-learn' : null,
			/\bimport\s+scipy\b|\bfrom\s+scipy\b/.test(code) ? 'scipy' : null,
			/\bimport\s+re\b|\bfrom\s+re\b/.test(code) ? 'regex' : null,
			/\bimport\s+seaborn\b|\bfrom\s+seaborn\b/.test(code) ? 'seaborn' : null,
			/\bimport\s+sympy\b|\bfrom\s+sympy\b/.test(code) ? 'sympy' : null,
			/\bimport\s+tiktoken\b|\bfrom\s+tiktoken\b/.test(code) ? 'tiktoken' : null,
			/\bimport\s+pytz\b|\bfrom\s+pytz\b/.test(code) ? 'pytz' : null,
			/\bimport\s+openpyxl\b|\bfrom\s+openpyxl\b/.test(code) ? 'openpyxl' : null,
			/\.(read|to)_excel\(|\.Excel(Writer|File)\(/.test(code) ? 'openpyxl' : null,
			/\bimport\s+pptx\b|\bfrom\s+pptx\b/.test(code) ? 'python-pptx' : null,
			/\bimport\s+docx\b|\bfrom\s+docx\b/.test(code) ? 'python-docx' : null
		].filter(Boolean);

		console.log(packages);

		// Reuse the shared Pyodide worker when code interpreter is active,
		// so files written here are immediately visible in PyodideFileNav.
		// Otherwise fall back to a throwaway worker.
		const sharedWorker = $pyodideWorkerStore;
		const isShared = !!sharedWorker;
		const worker = sharedWorker ?? createPyodideWorker();

		if (!isShared) {
			localPyodideWorker = worker;
		}

		worker.postMessage({
			id: id,
			code: code,
			packages: packages
		});

		const timeoutId = setTimeout(() => {
			if (executing) {
				executing = false;
				stderr = 'Execution Time Limit Exceeded';
				if (!isShared) {
					worker.terminate();
					localPyodideWorker = null;
				}
			}
		}, 60000);

		const handler = (event) => {
			// Ignore messages from other requests on the shared worker
			if (event.data?.id !== id) return;

			console.log('pyodideWorker.onmessage', event);
			const { id: _id, ...data } = event.data;

			console.log(_id, data);

			if (data['stdout']) {
				stdout = data['stdout'];
				const stdoutLines = stdout.split('\n');

				for (const [idx, line] of stdoutLines.entries()) {
					if (line.startsWith('data:image/png;base64')) {
						if (files) {
							files.push({
								type: 'image/png',
								data: line
							});
						} else {
							files = [
								{
									type: 'image/png',
									data: line
								}
							];
						}

						if (stdout.includes(`${line}\n`)) {
							stdout = stdout.replace(`${line}\n`, ``);
						} else if (stdout.includes(`${line}`)) {
							stdout = stdout.replace(`${line}`, ``);
						}
					}
				}
			}

			if (typeof data['result'] === 'string') {
				result = data['result'];
				const resultLines = result.split('\n');

				for (const [idx, line] of resultLines.entries()) {
					if (line.startsWith('data:image/png;base64')) {
						if (files) {
							files.push({
								type: 'image/png',
								data: line
							});
						} else {
							files = [
								{
									type: 'image/png',
									data: line
								}
							];
						}

						if (result.startsWith(`${line}\n`)) {
							result = result.replace(`${line}\n`, ``);
						} else if (result.startsWith(`${line}`)) {
							result = result.replace(`${line}`, ``);
						}
					}
				}
			}

			data['stderr'] && (stderr = data['stderr']);
			data['result'] && (result = data['result']);

			clearTimeout(timeoutId);
			worker.removeEventListener('message', handler);
			executing = false;

			// Signal PyodideFileNav to auto-refresh after execution
			window.dispatchEvent(new Event('pyodide:files'));
		};

		worker.addEventListener('message', handler);

		worker.onerror = (event) => {
			console.log('pyodideWorker.onerror', event);
			clearTimeout(timeoutId);
			worker.removeEventListener('message', handler);
			executing = false;
		};
	};

	let mermaid = null;
	const renderMermaid = async (code) => {
		if (!mermaid) {
			mermaid = await initMermaid();
		}
		return await renderMermaidDiagram(mermaid, code);
	};

	const render = async () => {
		onUpdate(token, id);
		if (markdown?.allowRemoteContent === false) return;
		if (
			lang === 'mermaid' &&
			(markdown?.document || (token?.raw ?? '').slice(-4).includes('```'))
		) {
			try {
				renderHTML = await renderMermaid(code);
			} catch (error) {
				console.error('Failed to render mermaid diagram:', error);
				const errorMsg = error instanceof Error ? error.message : String(error);
				renderError = { type: 'diagram', detail: errorMsg };
				renderHTML = null;
			}
		} else if (
			(lang === 'vega' || lang === 'vega-lite') &&
			(markdown?.document || (token?.raw ?? '').slice(-4).includes('```'))
		) {
			try {
				renderHTML = await renderVegaVisualization(code, lang);
			} catch (error) {
				console.error('Failed to render Vega visualization:', error);
				const errorMsg = error instanceof Error ? error.message : String(error);
				renderError = { type: 'visualization', detail: errorMsg };
				renderHTML = null;
			}
		}
	};

	$: if (token) {
		if (token.text !== _token?.text || token.raw !== _token?.raw) {
			_token = token;
		} else if (!equal(token, _token)) {
			_token = token;
		}
	}

	$: if (_token) {
		render();
	}

	$: if (attributes) {
		onAttributesUpdate();
	}

	const onAttributesUpdate = () => {
		if (attributes?.output) {
			try {
				const output = JSON.parse(unescapeHtml(attributes.output));
				stdout = output.stdout;
				stderr = output.stderr;
				result = output.result;
			} catch (error) {
				console.error('Error:', error);
			}
		}
	};

	onMount(async () => {
		if (token) {
			onUpdate(token, id);
		}
	});

	onDestroy(() => {
		cancelAnimationFrame(pointerFrame);
		highlightGeneration++;
		if (localPyodideWorker) {
			localPyodideWorker.terminate();
			localPyodideWorker = null;
		}
	});
</script>

<div>
	<div
		bind:this={root}
		class="zea-code {className}"
		class:hljs-surface={hljsSurface}
		style:--lang={languageColour(lang)}
		dir="ltr"
		role="presentation"
		on:pointermove={track}
		on:pointerleave={untrack}
	>
		{#if markdown?.allowRemoteContent !== false && ['mermaid', 'vega', 'vega-lite'].includes(lang)}
			{#if renderHTML}
				<SvgPanZoom
					className=" rounded-[20px] max-h-fit overflow-hidden"
					svg={renderHTML}
					content={_token.text}
				/>
			{:else}
				<div class="p-3">
					{#if renderError}
						<div
							class="flex gap-2.5 border px-4 py-3 border-red-600/10 bg-red-600/10 rounded-2xl mb-2"
						>
							{renderError.type === 'diagram'
								? $i18n.t('Failed to render diagram')
								: $i18n.t('Failed to render visualization')}: {renderError.detail}
						</div>
					{/if}
					<pre>{code}</pre>
				</div>
			{/if}
		{:else}
			<div class="sticky {stickyButtonsClassName} zea-code-bar">
				<div class="zea-code-title">
					<span class="zea-code-dot" aria-hidden="true"></span>
					<Tooltip content={sourceFilename || lang} placement="top-start">
						<span class="zea-code-lang">{sourceFilename || lang || 'code'}</span>
					</Tooltip>
					<span class="zea-code-lines"
						>{lineCount}
						{lineCount === 1 ? $i18n.t('line') : $i18n.t('lines')}</span
					>
				</div>

				<div class="buttons zea-code-actions">
					{#if isDiff && edit}
						<button
							class="zea-btn"
							aria-pressed={editingDiff}
							on:click={() => {
								editingDiff = !editingDiff;
								collapsed = false;
							}}
						>
							{editingDiff ? $i18n.t('Done') : $i18n.t('Edit')}
						</button>
					{/if}
					<button class="zea-btn" aria-expanded={!collapsed} on:click={collapseCodeBlock}>
						<svg
							class="icon"
							viewBox="0 0 16 16"
							fill="none"
							stroke="currentColor"
							stroke-width="1.6"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
							><path d={collapsed ? 'M4 6.5 8 10.5l4-4' : 'M4 9.5 8 5.5l4 4'} /></svg
						>
						<span>{collapsed ? $i18n.t('Expand') : $i18n.t('Collapse')}</span>
					</button>

					{#if ($config?.features?.enable_code_execution ?? true) && (lang.toLowerCase() === 'python' || lang.toLowerCase() === 'py' || (lang === '' && checkPythonCode(code)))}
						{#if executing}
							<div class="run-code-button zea-btn busy" aria-disabled="true">
								<span class="spinner" aria-hidden="true"></span>
								<span>{$i18n.t('Running')}</span>
							</div>
						{:else if run && markdown?.allowRemoteContent !== false}
							<button
								class="run-code-button zea-btn primary"
								on:click={async () => {
									code = _code;
									await tick();
									executePython(code);
								}}
							>
								<svg class="icon" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"
									><path
										d="M5.5 3.8v8.4a.6.6 0 0 0 .9.5l6.7-4.2a.6.6 0 0 0 0-1L6.4 3.3a.6.6 0 0 0-.9.5Z"
									/></svg
								>
								<span>{$i18n.t('Run')}</span>
							</button>
						{/if}
					{/if}

					{#if save}
						<button class="save-code-button zea-btn" class:done={saved} on:click={saveCode}>
							<svg
								class="icon"
								viewBox="0 0 16 16"
								fill="none"
								stroke="currentColor"
								stroke-width="1.5"
								stroke-linecap="round"
								stroke-linejoin="round"
								aria-hidden="true"
								>{#if saved}<path d="m3.5 8.5 3 3 6-6.5" />{:else}<path
										d="M3 3.5A.5.5 0 0 1 3.5 3h7.8l1.7 1.7v7.8a.5.5 0 0 1-.5.5h-9a.5.5 0 0 1-.5-.5Z"
									/><path d="M5.5 3v3h4V3M5.5 13v-3.5h5V13" />{/if}</svg
							>
							<span>{saved ? $i18n.t('Saved') : $i18n.t('Save')}</span>
						</button>
					{/if}

					<button class="copy-code-button zea-btn" class:done={copied} on:click={copyCode}>
						<svg
							class="icon"
							viewBox="0 0 16 16"
							fill="none"
							stroke="currentColor"
							stroke-width="1.5"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
							>{#if copied}<path d="m3.5 8.5 3 3 6-6.5" />{:else}<rect
									x="5.5"
									y="5.5"
									width="7"
									height="7.5"
									rx="1.8"
								/><path
									d="M10.5 5.5v-1A1.5 1.5 0 0 0 9 3H4.5A1.5 1.5 0 0 0 3 4.5V9a1.5 1.5 0 0 0 1.5 1.5h1"
								/>{/if}</svg
						>
						<span>{copied ? $i18n.t('Copied') : $i18n.t('Copy')}</span>
					</button>

					{#if preview && code.trim() && $visibleControls['chat.code_preview']}
						<button class="run-code-button zea-btn primary" on:click={previewCode}>
							<svg
								class="icon"
								viewBox="0 0 16 16"
								fill="none"
								stroke="currentColor"
								stroke-width="1.5"
								stroke-linecap="round"
								stroke-linejoin="round"
								aria-hidden="true"
								><path d="M8 2.2 9.4 6.6 13.8 8 9.4 9.4 8 13.8 6.6 9.4 2.2 8l4.4-1.4Z" /></svg
							>
							<span>{['html', 'svg'].includes(lang) ? $i18n.t('Preview') : 'Open artifact'}</span>
						</button>
					{/if}
				</div>
			</div>

			<div class="language-{lang} zea-code-body {editorClassName}">
				<div class="zea-code-spacer"></div>

				{#if !collapsed}
					{#if isDiff && !(edit && editingDiff)}
						<DiffBlock code={_code} />
					{:else if edit || markdown?.allowRemoteContent === false}
						<CodeEditor
							value={_code}
							readOnly={!edit}
							{id}
							ariaLabel={$i18n.t('Code Editor')}
							{lang}
							onSave={() => {
								saveCode();
							}}
							onChange={(value) => {
								_code = value;
							}}
						/>
					{:else if markdown?.document}
						<div class="document-code">
							{#if highlightedCode}
								{@html highlightedCode}
							{:else}
								<pre><code>{code}</code></pre>
							{/if}
						</div>
					{:else}
						<pre class=" hljs p-4 px-5 overflow-x-auto"><code
								class="language-{lang} rounded-t-none whitespace-pre text-sm"
								>{#await import('highlight.js')}{code}{:then { default: hljs }}{#if lang && hljs.getLanguage(lang)}{@html hljs.highlight(
											code,
											{
												language: lang,
												ignoreIllegals: true
											}
										).value}{:else}{code}{/if}{:catch}{code}{/await}</code
							></pre>
					{/if}
				{:else}
					<div class="zea-code-folded">
						<span>
							{$i18n.t('{{COUNT}} hidden lines', {
								COUNT: (isDiff ? _code : code).split('\n').length
							})}
						</span>
					</div>
				{/if}
			</div>

			{#if !collapsed}
				<div
					id="plt-canvas-{id}"
					class="zea-code-plot max-w-full overflow-x-auto scrollbar-hidden"
				/>

				{#if executing || stdout || stderr || result || files}
					<div class="zea-code-out">
						{#if executing}
							<div class=" ">
								<div class=" text-base-500 text-xs mb-1">{$i18n.t('STDOUT/STDERR')}</div>
								<div class="text-sm">{$i18n.t('Running...')}</div>
							</div>
						{:else}
							{#if stdout || stderr}
								<div class=" ">
									<div class=" text-base-500 text-xs mb-1">{$i18n.t('STDOUT/STDERR')}</div>
									<div
										class="text-sm font-mono whitespace-pre-wrap {stdout?.split('\n')?.length > 100
											? `max-h-96`
											: ''}  overflow-y-auto"
									>
										{`${stdout ?? ''}${stderr ?? ''}`}
									</div>
								</div>
							{/if}
							{#if result || files}
								<div class=" ">
									<div class=" text-base-500 text-xs mb-1">{$i18n.t('RESULT')}</div>
									{#if result}
										<div class="text-sm">{`${JSON.stringify(result)}`}</div>
									{/if}
									{#if files}
										<div class="flex flex-col gap-2">
											{#each files as file}
												{#if file.type.startsWith('image')}
													<img src={file.data} alt="Output" class=" w-full max-w-[36rem]" />
												{/if}
											{/each}
										</div>
									{/if}
								</div>
							{/if}
						{/if}
					</div>
				{/if}
			{/if}
		{/if}
	</div>
</div>

<style>
	/* Frosted-glass code card: concentric curves (card 26px > toolbar 18px, code panel 20px),
	   a floating toolbar, and a soft light that follows the pointer. Uses the Zea theme colours. */
	.zea-code {
		--accent: var(--zea-accent, #176b87);
		--warm: var(--zea-amber, #9a5b19);
		--glass: color-mix(in srgb, var(--accent) 7%, rgba(255, 255, 255, 0.64));
		--panel: rgba(255, 255, 255, 0.5);
		--panel-edge: rgba(20, 39, 51, 0.09);
		--bar: rgba(255, 255, 255, 0.62);
		--bar-edge: rgba(20, 39, 51, 0.12);
		--ink: #142733;
		--muted: rgba(20, 39, 51, 0.58);
		--chip: rgba(255, 255, 255, 0.55);
		--chip-hover: rgba(255, 255, 255, 0.95);
		--edge-hi: rgba(255, 255, 255, 0.95);
		--edge-lo: rgba(23, 107, 135, 0.14);
		--shadow: 0 16px 36px -22px rgba(18, 52, 70, 0.5);
		--done: #0a7d55;
		--lang: var(--accent);

		position: relative;
		display: flex;
		flex-direction: column;
		container: zeacode / inline-size;
		margin: 2px 0;
		padding: 6px;
		border-radius: 26px;
		overflow: clip;
		isolation: isolate;
		color: var(--ink);
		background:
			radial-gradient(
				120% 90% at 0% 0%,
				color-mix(in srgb, var(--accent) 17%, transparent),
				transparent 55%
			),
			radial-gradient(
				90% 80% at 100% 100%,
				color-mix(in srgb, var(--warm) 14%, transparent),
				transparent 60%
			),
			var(--glass);
		-webkit-backdrop-filter: blur(18px) saturate(160%);
		backdrop-filter: blur(18px) saturate(160%);
		box-shadow:
			var(--shadow),
			inset 0 1px 0 rgba(255, 255, 255, 0.5);
	}
	:global(.dark) .zea-code,
	.zea-code.hljs-surface {
		--glass: color-mix(in srgb, var(--accent) 6%, rgba(12, 19, 30, 0.6));
		--panel: rgba(3, 8, 15, 0.45);
		--panel-edge: rgba(255, 255, 255, 0.06);
		--bar: rgba(255, 255, 255, 0.07);
		--bar-edge: rgba(255, 255, 255, 0.13);
		--ink: #e6f1f7;
		--muted: rgba(230, 241, 247, 0.58);
		--chip: rgba(255, 255, 255, 0.07);
		--chip-hover: rgba(255, 255, 255, 0.15);
		--edge-hi: rgba(255, 255, 255, 0.36);
		--edge-lo: rgba(255, 255, 255, 0.05);
		--shadow: 0 20px 44px -22px rgba(0, 0, 0, 0.85);
		--done: #3ff0b0;
	}

	/* Gradient glass edge. */
	.zea-code::before {
		content: '';
		position: absolute;
		inset: 0;
		z-index: 4;
		padding: 1px;
		border-radius: inherit;
		pointer-events: none;
		background: linear-gradient(
			150deg,
			var(--edge-hi),
			var(--edge-lo) 38%,
			var(--edge-lo) 62%,
			color-mix(in srgb, var(--accent) 60%, transparent)
		);
		-webkit-mask:
			linear-gradient(#000 0 0) content-box,
			linear-gradient(#000 0 0);
		-webkit-mask-composite: xor;
		mask-composite: exclude;
	}
	/* The light that follows the pointer. */
	.zea-code::after {
		content: '';
		position: absolute;
		inset: 0;
		z-index: 0;
		pointer-events: none;
		background: radial-gradient(
			280px circle at var(--mx, 50%) var(--my, 0%),
			color-mix(in srgb, var(--accent) 22%, transparent),
			transparent 70%
		);
		opacity: var(--glow, 0);
		transition: opacity 0.35s ease;
	}
	.zea-code > :not(.zea-code-bar) {
		position: relative;
		z-index: 1;
	}

	.zea-code-bar {
		z-index: 3;
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 10px;
		height: 40px;
		padding: 0 6px 0 14px;
		border-radius: 18px;
		color: var(--ink);
		background: var(--bar);
		border: 1px solid var(--bar-edge);
		-webkit-backdrop-filter: blur(14px) saturate(170%);
		backdrop-filter: blur(14px) saturate(170%);
		box-shadow:
			inset 0 1px 0 rgba(255, 255, 255, 0.25),
			0 8px 18px -10px rgba(0, 0, 0, 0.45);
	}
	.zea-code-title {
		display: flex;
		align-items: center;
		gap: 9px;
		min-width: 0;
		flex: 1;
		overflow: hidden;
	}
	.zea-code-dot {
		flex: none;
		width: 8px;
		height: 8px;
		border-radius: 50%;
		background: var(--lang);
		box-shadow:
			0 0 0 3px color-mix(in srgb, var(--lang) 22%, transparent),
			0 0 12px var(--lang);
	}
	.zea-code-lang {
		display: block;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		font:
			600 12px/1 ui-monospace,
			'JetBrains Mono',
			monospace;
		letter-spacing: 0.04em;
	}
	.zea-code-lines {
		flex: none;
		padding: 3px 8px;
		border-radius: 999px;
		font:
			500 10.5px/1 ui-monospace,
			monospace;
		color: var(--muted);
		background: var(--chip);
	}
	.zea-code-actions {
		display: flex;
		align-items: center;
		gap: 5px;
		min-width: 0;
		max-width: 100%;
		flex: 0 1 auto;
		overflow-x: auto;
		scrollbar-width: none;
	}
	.zea-code-actions::-webkit-scrollbar {
		display: none;
	}

	.zea-btn {
		flex: none;
		display: inline-flex;
		align-items: center;
		justify-content: center;
		gap: 6px;
		height: 28px;
		padding: 0 12px 0 10px;
		border-radius: 999px;
		border: 1px solid transparent;
		font-size: 11.5px;
		font-weight: 500;
		line-height: 1;
		color: var(--ink);
		background: var(--chip);
		transition:
			transform 0.16s cubic-bezier(0.3, 1.4, 0.5, 1),
			background 0.16s ease,
			box-shadow 0.2s ease,
			border-color 0.2s ease,
			color 0.2s ease;
	}
	.zea-btn:hover {
		transform: translateY(-1px);
		background: var(--chip-hover);
		border-color: color-mix(in srgb, var(--accent) 45%, transparent);
		box-shadow: 0 8px 18px -10px var(--accent);
	}
	.zea-btn:active {
		transform: translateY(0) scale(0.96);
	}
	.zea-btn:focus-visible {
		outline: 2px solid var(--accent);
		outline-offset: 2px;
	}
	.zea-btn .icon {
		width: 14px;
		height: 14px;
		flex: none;
		opacity: 0.85;
	}
	.zea-btn.primary {
		border-color: color-mix(in srgb, var(--accent) 50%, transparent);
		background: linear-gradient(
			135deg,
			color-mix(in srgb, var(--accent) 34%, transparent),
			color-mix(in srgb, var(--warm) 26%, transparent)
		);
	}
	.zea-btn.done {
		color: var(--done);
		border-color: color-mix(in srgb, var(--done) 55%, transparent);
		background: color-mix(in srgb, var(--done) 16%, transparent);
		animation: zea-pop 0.38s cubic-bezier(0.3, 1.5, 0.5, 1);
	}
	.zea-btn.busy {
		cursor: progress;
		opacity: 0.8;
	}
	.spinner {
		width: 12px;
		height: 12px;
		border-radius: 50%;
		border: 2px solid color-mix(in srgb, var(--ink) 25%, transparent);
		border-top-color: var(--accent);
		animation: zea-spin 0.8s linear infinite;
	}
	@keyframes zea-pop {
		0% {
			transform: scale(0.88);
		}
		60% {
			transform: scale(1.08);
		}
		100% {
			transform: scale(1);
		}
	}
	@keyframes zea-spin {
		to {
			transform: rotate(360deg);
		}
	}

	.zea-code-body {
		margin-top: -40px;
		border-radius: 20px;
		overflow: hidden;
		background: var(--panel);
		box-shadow:
			inset 0 0 0 1px var(--panel-edge),
			inset 0 14px 26px -18px rgba(0, 0, 0, 0.4);
	}
	.zea-code-spacer {
		height: 46px;
	}
	.zea-code-folded {
		padding: 2px 18px 14px;
		font-size: 12px;
		font-style: italic;
		color: var(--muted);
	}
	.zea-code-plot:not(:empty),
	.zea-code-out {
		margin-top: 6px;
		padding: 10px 14px;
		border-radius: 18px;
		background: var(--panel);
		box-shadow: inset 0 0 0 1px var(--panel-edge);
		color: var(--ink);
		display: flex;
		flex-direction: column;
		gap: 8px;
	}

	/* Let the glass show through the editor and the highlighted block. */
	.zea-code :global(.cm-editor),
	.zea-code :global(.cm-gutters),
	.zea-code :global(pre.hljs) {
		background: transparent !important;
	}
	.zea-code :global(.cm-gutters) {
		color: var(--muted) !important;
		padding-left: 6px;
	}
	.zea-code :global(.cm-activeLine),
	.zea-code :global(.cm-activeLineGutter) {
		background: color-mix(in srgb, var(--accent) 9%, transparent) !important;
	}
	.zea-code :global(.cm-content) {
		padding-bottom: 12px;
	}
	.zea-code :global(pre.hljs) {
		margin: 0;
		border-radius: 0;
	}

	.document-code :global(pre) {
		margin: 0;
		padding: 0.75rem 1rem;
		overflow-x: auto;
		font-size: 0.8125rem;
		line-height: normal;
		background: transparent !important;
	}
	.document-code :global(code) {
		font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, monospace;
		font-size: inherit;
		white-space: pre;
	}
	:global(.dark) .document-code :global(.shiki),
	:global(.dark) .document-code :global(.shiki span) {
		color: var(--shiki-dark) !important;
		font-style: var(--shiki-dark-font-style) !important;
		font-weight: var(--shiki-dark-font-weight) !important;
		text-decoration: var(--shiki-dark-text-decoration) !important;
	}

	/* Sized by the card itself, so it also holds up in a narrow chat pane. */
	@container zeacode (max-width: 620px) {
		.zea-code-lines {
			display: none;
		}
	}
	@container zeacode (max-width: 500px) {
		.zea-btn:not(.primary) span {
			display: none;
		}
		.zea-btn:not(.primary) {
			padding: 0 9px;
		}
	}
	/* Phone width: every button is an icon, so the toolbar fits beside the language name. */
	@container zeacode (max-width: 420px) {
		.zea-btn span {
			display: none;
		}
		.zea-btn,
		.zea-btn.primary {
			padding: 0 9px;
		}
		.zea-code-actions {
			gap: 4px;
		}
	}
	@media (max-width: 520px) {
		.zea-code {
			border-radius: 22px;
		}
		.zea-code-lines {
			display: none;
		}
		.zea-btn {
			padding: 0 9px 0 8px;
		}
	}
	@media (prefers-reduced-motion: reduce) {
		.zea-code *,
		.zea-code::after {
			transition: none !important;
			animation: none !important;
		}
	}
	:global(html[data-zea-motion='off']) .zea-code *,
	:global(html[data-zea-motion='off']) .zea-code::after {
		transition: none !important;
		animation: none !important;
	}
</style>
