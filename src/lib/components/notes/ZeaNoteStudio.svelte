<script lang="ts">
	// Note Studio: cover & mood, templates, focus mode, word goal, writing sprint, writing prompt.
	import { onDestroy, getContext } from 'svelte';
	import { toast } from 'svelte-sonner';
	import {
		noteStyles,
		styleFor,
		setNoteStyle,
		focusNoteId,
		MOODS,
		EMOJIS,
		TEMPLATES,
		PROMPTS,
		type NoteMood
	} from './zeaNoteStudio';

	const i18n = getContext<any>('i18n');

	export let noteId: string;
	export let editor: any = null;
	export let wordCount = 0;
	export let editable = true;

	let open = false;
	let panelTop = 0;
	let panelLeft = 0;
	let root: HTMLDivElement;
	let tab: 'look' | 'write' | 'templates' = 'look';

	$: style = styleFor($noteStyles, noteId);
	$: readMinutes = Math.max(1, Math.round(wordCount / 220));
	$: goalProgress = style.goal > 0 ? Math.min(1, wordCount / style.goal) : 0;
	$: focusing = $focusNoteId === noteId;

	// Celebrate once when the goal is crossed upward.
	let lastWords: number | null = null;
	let lastNote = '';
	let celebratedFor = '';
	function checkGoal(words: number, goal: number, note: string) {
		// Only an increase while writing counts; opening a note that is already past its goal does not.
		const previous = note === lastNote ? lastWords : null;
		lastWords = words;
		lastNote = note;
		if (
			goal > 0 &&
			previous !== null &&
			previous < goal &&
			words >= goal &&
			celebratedFor !== `${note}:${goal}`
		) {
			celebratedFor = `${note}:${goal}`;
			celebrate();
			toast.success(`🎉 Goal reached: ${goal} words`);
		}
	}
	$: checkGoal(wordCount, style.goal, noteId);

	// ---------- Writing sprint ----------
	let sprintEnd = 0;
	let sprintStartWords = 0;
	let now = Date.now();
	let ticker: ReturnType<typeof setInterval> | null = null;
	$: sprintLeft = sprintEnd ? Math.max(0, sprintEnd - now) : 0;
	$: sprintWords = sprintEnd ? Math.max(0, wordCount - sprintStartWords) : 0;
	const mmss = (ms: number) => {
		const s = Math.ceil(ms / 1000);
		return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
	};
	function startSprint(minutes: number) {
		sprintStartWords = wordCount;
		sprintEnd = Date.now() + minutes * 60_000;
		now = Date.now();
		ticker && clearInterval(ticker);
		ticker = setInterval(() => {
			now = Date.now();
			if (sprintEnd && now >= sprintEnd) finishSprint();
		}, 500);
		open = false;
		if (!focusing) toggleFocus();
	}
	function finishSprint(cancelled = false) {
		const words = Math.max(0, wordCount - sprintStartWords);
		sprintEnd = 0;
		ticker && clearInterval(ticker);
		ticker = null;
		if (!cancelled) {
			toast.success(`⏱️ Sprint done: ${words} new word${words === 1 ? '' : 's'}`);
			if (words > 0) celebrate();
		}
	}

	// ---------- Focus mode (typewriter scrolling, current paragraph highlighted) ----------
	function setFocusRule(css: string) {
		if (typeof document === 'undefined') return;
		let tag = document.getElementById('zea-focus-line-rule');
		if (!tag) {
			tag = document.createElement('style');
			tag.id = 'zea-focus-line-rule';
			document.head.appendChild(tag);
		}
		if (tag.textContent !== css) tag.textContent = css;
	}
	function markLine() {
		if (!editor || !focusing) return;
		const { from } = editor.state.selection;
		const pm: HTMLElement = editor.view.dom;
		const at = editor.view.domAtPos(from);
		// When the caret sits between top-level blocks, ProseMirror reports the editor itself plus a child index.
		let node: Node | null =
			at?.node === pm ? (pm.childNodes[at.offset] ?? pm.lastChild) : (at?.node ?? null);
		while (node && node.parentNode && node.parentNode !== pm) node = node.parentNode;
		const line = node instanceof Element && node.parentNode === pm ? node : null;
		// A style rule by position, not a class: ProseMirror redraws its blocks and would drop a class.
		const index = line ? Array.prototype.indexOf.call(pm.children, line) + 1 : 0;
		setFocusRule(
			index
				? `#note-content-container .ProseMirror > :nth-child(${index}){opacity:1 !important}`
				: ''
		);
		const container = document.getElementById('note-content-container');
		if (container) {
			const caret = editor.view.coordsAtPos(from);
			const box = container.getBoundingClientRect();
			const target = caret.top - box.top - box.height * 0.42;
			if (Math.abs(target) > 24) container.scrollBy({ top: target, behavior: 'smooth' });
		}
	}
	let boundEditor: any = null;
	$: if (editor !== boundEditor) {
		boundEditor?.off?.('selectionUpdate', markLine);
		boundEditor?.off?.('update', markLine);
		editor?.on?.('selectionUpdate', markLine);
		editor?.on?.('update', markLine);
		boundEditor = editor;
	}
	function toggleFocus() {
		focusNoteId.set(focusing ? null : noteId);
	}
	$: if (typeof document !== 'undefined') {
		if (focusing) {
			document.documentElement.dataset.zeaNoteFocus = 'on';
			setTimeout(() => {
				editor?.commands?.focus?.();
				markLine();
			}, 50);
		} else {
			delete document.documentElement.dataset.zeaNoteFocus;
			setFocusRule('');
		}
	}
	function onKey(event: KeyboardEvent) {
		if (event.key === 'Escape' && open) open = false;
		else if (event.key === 'Escape' && focusing) focusNoteId.set(null);
		if ((event.ctrlKey || event.metaKey) && event.shiftKey && event.key.toLowerCase() === 'f') {
			event.preventDefault();
			toggleFocus();
		}
	}
	function onPointer(event: PointerEvent) {
		if (open && root && !root.contains(event.target as Node)) open = false;
	}

	// ---------- Templates & prompts ----------
	function insertTemplate(html: string) {
		if (!editor || !editable) return;
		const empty = editor.state.doc.textContent.trim().length === 0;
		if (empty) editor.chain().focus().setContent(html).run();
		else editor.chain().focus('end').insertContent(html).run();
		editor.view.dom.dispatchEvent(new Event('input', { bubbles: true }));
		open = false;
	}
	let prompt = PROMPTS[Math.floor(Math.random() * PROMPTS.length)];
	function shufflePrompt() {
		let next = prompt;
		while (next === prompt) next = PROMPTS[Math.floor(Math.random() * PROMPTS.length)];
		prompt = next;
	}
	function usePrompt() {
		if (!editor || !editable) return;
		editor
			.chain()
			.focus('end')
			.insertContent(`<blockquote><p>✨ ${prompt}</p></blockquote><p></p>`)
			.run();
		open = false;
	}

	// ---------- Confetti ----------
	let burst: { id: number; x: number; y: number; r: number; c: string; d: number }[] = [];
	function celebrate() {
		if (
			typeof window === 'undefined' ||
			window.matchMedia('(prefers-reduced-motion: reduce)').matches
		)
			return;
		const colours = ['#ff3b30', '#ff9f0a', '#ffd60a', '#34c759', '#0a84ff', '#bf5af2', '#3dd56d'];
		burst = Array.from({ length: 46 }, (_, i) => ({
			id: Date.now() + i,
			x: (Math.random() - 0.5) * 520,
			y: -(120 + Math.random() * 260),
			r: Math.random() * 720 - 360,
			c: colours[i % colours.length],
			d: Math.random() * 0.25
		}));
		setTimeout(() => (burst = []), 1800);
	}

	const GOALS = [0, 250, 500, 1000, 2000];
	onDestroy(() => {
		ticker && clearInterval(ticker);
		boundEditor?.off?.('selectionUpdate', markLine);
		boundEditor?.off?.('update', markLine);
		if (focusing) focusNoteId.set(null);
	});
</script>

<svelte:window on:keydown={onKey} on:pointerdown={onPointer} />

<div class="zns" bind:this={root}>
	<button
		type="button"
		class="zns-trigger"
		class:on={open}
		aria-expanded={open}
		aria-haspopup="dialog"
		title="Note Studio"
		on:click={(event) => {
			const box = event.currentTarget.getBoundingClientRect();
			panelTop = box.bottom + 8;
			panelLeft = Math.max(12, Math.min(box.left, window.innerWidth - 372));
			open = !open;
		}}
	>
		<span aria-hidden="true">✦</span>
		<span>Studio</span>
		{#if style.goal > 0}
			<svg class="zns-ring" viewBox="0 0 20 20" aria-label={`${wordCount} of ${style.goal} words`}>
				<circle cx="10" cy="10" r="8" />
				<circle
					cx="10"
					cy="10"
					r="8"
					class="fill"
					style:stroke-dashoffset={50.3 * (1 - goalProgress)}
				/>
			</svg>
		{/if}
	</button>
	<span class="zns-meta">{readMinutes} min read</span>
	{#if sprintEnd}
		<button
			type="button"
			class="zns-sprint"
			title="Stop sprint"
			on:click={() => finishSprint(true)}
		>
			⏱ {mmss(sprintLeft)} · +{sprintWords}
		</button>
	{/if}

	{#if open}
		<div
			class="zns-panel"
			role="dialog"
			aria-label="Note Studio"
			style:top="{panelTop}px"
			style:left="{panelLeft}px"
		>
			<div class="zns-tabs" role="tablist">
				<button
					type="button"
					role="tab"
					aria-selected={tab === 'look'}
					class:on={tab === 'look'}
					on:click={() => (tab = 'look')}>🎨 Look</button
				>
				<button
					type="button"
					role="tab"
					aria-selected={tab === 'write'}
					class:on={tab === 'write'}
					on:click={() => (tab = 'write')}>✍️ Write</button
				>
				<button
					type="button"
					role="tab"
					aria-selected={tab === 'templates'}
					class:on={tab === 'templates'}
					on:click={() => (tab = 'templates')}>📄 Templates</button
				>
			</div>

			{#if tab === 'look'}
				<h4>Cover mood</h4>
				<div class="zns-moods">
					{#each MOODS as mood}
						<button
							type="button"
							class="zns-mood"
							class:on={style.mood === mood.id}
							title={mood.label}
							aria-label={mood.label}
							style:background={mood.id === 'none' ? '' : mood.gradient}
							on:click={() => setNoteStyle(noteId, { mood: mood.id as NoteMood })}
							>{mood.id === 'none' ? '∅' : ''}</button
						>
					{/each}
				</div>
				<h4>Icon</h4>
				<div class="zns-emojis">
					<button
						type="button"
						class:on={!style.emoji}
						on:click={() => setNoteStyle(noteId, { emoji: '' })}
						aria-label="No icon">∅</button
					>
					{#each EMOJIS as emoji}
						<button
							type="button"
							class:on={style.emoji === emoji}
							on:click={() => setNoteStyle(noteId, { emoji })}>{emoji}</button
						>
					{/each}
				</div>
			{:else if tab === 'write'}
				<div class="zns-row">
					<button
						type="button"
						class="zns-big"
						class:on={focusing}
						on:click={() => {
							toggleFocus();
							open = false;
						}}
					>
						<b>{focusing ? 'Exit focus mode' : 'Focus mode'}</b>
						<small>Distraction-free, typewriter scrolling · Ctrl+Shift+F</small>
					</button>
				</div>
				<h4>
					Word goal {#if style.goal}<small>{wordCount} / {style.goal}</small>{/if}
				</h4>
				<div class="zns-chips">
					{#each GOALS as goal}
						<button
							type="button"
							class:on={style.goal === goal}
							on:click={() => setNoteStyle(noteId, { goal })}>{goal === 0 ? 'Off' : goal}</button
						>
					{/each}
				</div>
				<h4>Writing sprint</h4>
				<div class="zns-chips">
					{#each [5, 15, 25] as minutes}
						<button type="button" disabled={!editable} on:click={() => startSprint(minutes)}
							>{minutes} min</button
						>
					{/each}
					{#if sprintEnd}<button type="button" on:click={() => finishSprint(true)}>Stop</button
						>{/if}
				</div>
				<h4>Spark a thought</h4>
				<div class="zns-prompt">
					<p>“{prompt}”</p>
					<div>
						<button type="button" on:click={shufflePrompt} aria-label="Another prompt">↻</button>
						<button type="button" class="primary" disabled={!editable} on:click={usePrompt}
							>Add to note</button
						>
					</div>
				</div>
			{:else}
				<div class="zns-templates">
					{#each TEMPLATES as template}
						<button
							type="button"
							disabled={!editable || !editor}
							on:click={() => insertTemplate(template.html())}
						>
							<span class="icon">{template.icon}</span>
							<span><b>{template.label}</b><small>{template.detail}</small></span>
						</button>
					{/each}
				</div>
				<p class="zns-hint">
					Empty notes are replaced; otherwise the template is added at the end.
				</p>
			{/if}
		</div>
	{/if}
</div>

{#if focusing}
	<div class="zns-focusbar" role="status">
		<span>Focus</span>
		<span
			>{wordCount} words{#if style.goal}
				/ {style.goal}{/if}</span
		>
		{#if sprintEnd}<span>⏱ {mmss(sprintLeft)} · +{sprintWords}</span>{/if}
		<button type="button" on:click={() => focusNoteId.set(null)}>Exit · Esc</button>
	</div>
{/if}

{#if burst.length}
	<div class="zns-confetti" aria-hidden="true">
		{#each burst as p (p.id)}
			<i style="--x:{p.x}px;--y:{p.y}px;--r:{p.r}deg;--c:{p.c};animation-delay:{p.d}s"></i>
		{/each}
	</div>
{/if}

<style>
	.zns {
		position: relative;
		display: flex;
		align-items: center;
		gap: 6px;
		min-width: fit-content;
		padding: 0 4px;
	}
	.zns-trigger {
		display: inline-flex;
		align-items: center;
		gap: 5px;
		height: 22px;
		padding: 0 9px;
		border-radius: 999px;
		border: 1px solid color-mix(in srgb, var(--zea-accent, #007aff) 35%, transparent);
		background: color-mix(in srgb, var(--zea-accent, #007aff) 10%, transparent);
		color: var(--zea-accent, #007aff);
		font-weight: 600;
		font-size: 11px;
		transition: background 0.15s;
	}
	.zns-trigger:hover,
	.zns-trigger.on {
		background: color-mix(in srgb, var(--zea-accent, #007aff) 20%, transparent);
	}
	.zns-ring {
		width: 14px;
		height: 14px;
		transform: rotate(-90deg);
	}
	.zns-ring circle {
		fill: none;
		stroke: color-mix(in srgb, currentColor 25%, transparent);
		stroke-width: 3;
	}
	.zns-ring circle.fill {
		stroke: currentColor;
		stroke-dasharray: 50.3;
		stroke-linecap: round;
		transition: stroke-dashoffset 0.4s;
	}
	.zns-meta {
		white-space: nowrap;
	}
	.zns-sprint {
		height: 22px;
		padding: 0 9px;
		border-radius: 999px;
		background: #ff9f0a;
		color: #1d1d1f;
		font-weight: 700;
		font-size: 11px;
		font-variant-numeric: tabular-nums;
	}
	.zns-panel {
		position: fixed;
		z-index: 60;
		width: min(360px, calc(100vw - 24px));
		max-height: min(70vh, 560px);
		overflow: auto;
		padding: 12px;
		border-radius: 14px;
		border: 1px solid var(--zea-line, rgba(0, 0, 0, 0.1));
		background: var(--zea-panel, #fff);
		color: var(--app-fg, #1d1d1f);
		box-shadow: 0 24px 60px -20px rgba(0, 0, 0, 0.45);
		-webkit-backdrop-filter: blur(24px) saturate(170%);
		backdrop-filter: blur(24px) saturate(170%);
		font-size: 12.5px;
	}
	:global(.dark) .zns-panel {
		background: color-mix(in srgb, var(--zea-panel, #1c1c1e) 92%, transparent);
	}
	.zns-tabs {
		display: flex;
		gap: 2px;
		padding: 2px;
		margin-bottom: 10px;
		border-radius: 9px;
		background: color-mix(in srgb, var(--app-fg, #000) 7%, transparent);
	}
	.zns-tabs button {
		flex: 1;
		height: 28px;
		border-radius: 7px;
		font-weight: 600;
		font-size: 12px;
	}
	.zns-tabs button.on {
		background: var(--zea-panel, #fff);
		box-shadow: 0 1px 3px rgba(0, 0, 0, 0.18);
	}
	h4 {
		margin: 12px 0 6px;
		display: flex;
		justify-content: space-between;
		font-size: 11px;
		font-weight: 700;
		text-transform: uppercase;
		letter-spacing: 0.05em;
		opacity: 0.7;
	}
	h4 small {
		text-transform: none;
		letter-spacing: 0;
		font-variant-numeric: tabular-nums;
	}
	.zns-moods {
		display: grid;
		grid-template-columns: repeat(8, 1fr);
		gap: 6px;
	}
	.zns-mood {
		aspect-ratio: 1;
		border-radius: 9px;
		border: 1px solid var(--zea-line, rgba(0, 0, 0, 0.12));
		font-size: 13px;
		opacity: 0.9;
	}
	.zns-mood.on {
		outline: 2px solid var(--zea-accent, #007aff);
		outline-offset: 2px;
		opacity: 1;
	}
	.zns-emojis {
		display: grid;
		grid-template-columns: repeat(9, 1fr);
		gap: 4px;
	}
	.zns-emojis button {
		aspect-ratio: 1;
		border-radius: 8px;
		font-size: 17px;
		line-height: 1;
	}
	.zns-emojis button:hover {
		background: color-mix(in srgb, var(--app-fg, #000) 8%, transparent);
	}
	.zns-emojis button.on {
		background: color-mix(in srgb, var(--zea-accent, #007aff) 20%, transparent);
	}
	.zns-big {
		width: 100%;
		display: flex;
		flex-direction: column;
		align-items: flex-start;
		gap: 2px;
		padding: 10px 12px;
		border-radius: 10px;
		background: color-mix(in srgb, var(--zea-accent, #007aff) 12%, transparent);
		border: 1px solid color-mix(in srgb, var(--zea-accent, #007aff) 30%, transparent);
		text-align: left;
	}
	.zns-big small,
	.zns-templates small {
		opacity: 0.65;
		font-size: 11px;
	}
	.zns-chips {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
	}
	.zns-chips button {
		height: 26px;
		padding: 0 11px;
		border-radius: 999px;
		background: color-mix(in srgb, var(--app-fg, #000) 7%, transparent);
		font-weight: 600;
		font-variant-numeric: tabular-nums;
	}
	.zns-chips button.on {
		background: var(--zea-accent-fill, var(--zea-accent, #007aff));
		color: #fff;
	}
	.zns-chips button:disabled,
	.zns-templates button:disabled {
		opacity: 0.45;
		cursor: not-allowed;
	}
	.zns-prompt {
		padding: 10px 12px;
		border-radius: 10px;
		background: color-mix(in srgb, var(--app-fg, #000) 5%, transparent);
	}
	.zns-prompt p {
		margin: 0 0 8px;
		font-style: italic;
		line-height: 1.45;
	}
	.zns-prompt div {
		display: flex;
		justify-content: flex-end;
		gap: 6px;
	}
	.zns-prompt button {
		height: 26px;
		padding: 0 10px;
		border-radius: 7px;
		background: color-mix(in srgb, var(--app-fg, #000) 8%, transparent);
		font-weight: 600;
	}
	.zns-prompt button.primary {
		background: var(--zea-accent-fill, var(--zea-accent, #007aff));
		color: #fff;
	}
	.zns-templates {
		display: grid;
		gap: 4px;
	}
	.zns-templates button {
		display: flex;
		align-items: center;
		gap: 10px;
		padding: 8px 10px;
		border-radius: 9px;
		text-align: left;
	}
	.zns-templates button:not(:disabled):hover {
		background: color-mix(in srgb, var(--zea-accent, #007aff) 12%, transparent);
	}
	.zns-templates .icon {
		display: grid;
		place-items: center;
		width: 32px;
		height: 32px;
		flex: none;
		border-radius: 8px;
		background: color-mix(in srgb, var(--app-fg, #000) 6%, transparent);
		font-size: 17px;
	}
	.zns-templates span:last-child {
		display: flex;
		flex-direction: column;
	}
	.zns-hint {
		margin: 8px 2px 0;
		font-size: 11px;
		opacity: 0.6;
	}
	.zns-focusbar {
		position: fixed;
		z-index: 70;
		left: 50%;
		top: 14px;
		transform: translateX(-50%);
		display: flex;
		align-items: center;
		gap: 12px;
		padding: 7px 8px 7px 14px;
		border-radius: 999px;
		border: 1px solid var(--zea-line, rgba(0, 0, 0, 0.1));
		background: color-mix(in srgb, var(--zea-panel, #fff) 85%, transparent);
		-webkit-backdrop-filter: blur(20px);
		backdrop-filter: blur(20px);
		box-shadow: 0 14px 40px -16px rgba(0, 0, 0, 0.5);
		font-size: 12px;
		font-variant-numeric: tabular-nums;
		color: var(--app-fg, #1d1d1f);
		animation: zns-rise 0.35s ease both;
	}
	.zns-focusbar span:first-child {
		font-weight: 800;
		color: var(--zea-accent, #007aff);
	}
	.zns-focusbar button {
		height: 26px;
		padding: 0 12px;
		border-radius: 999px;
		background: color-mix(in srgb, var(--app-fg, #000) 8%, transparent);
		font-weight: 600;
	}
	@keyframes zns-rise {
		from {
			opacity: 0;
			transform: translate(-50%, -12px);
		}
	}
	.zns-confetti {
		position: fixed;
		z-index: 80;
		left: 50%;
		top: 45%;
		pointer-events: none;
	}
	.zns-confetti i {
		position: absolute;
		width: 8px;
		height: 12px;
		border-radius: 2px;
		background: var(--c);
		animation: zns-pop 1.5s cubic-bezier(0.2, 0.7, 0.3, 1) both;
	}
	@keyframes zns-pop {
		0% {
			transform: translate(0, 0) rotate(0) scale(0.6);
			opacity: 1;
		}
		60% {
			opacity: 1;
		}
		100% {
			transform: translate(var(--x), calc(var(--y) + 380px)) rotate(var(--r)) scale(1);
			opacity: 0;
		}
	}

	/* Focus mode: hide the app chrome, centre a calm, wide-margined page. */
	:global(html[data-zea-note-focus='on'] #sidebar),
	:global(html[data-zea-note-focus='on'] .zea-companion),
	:global(html[data-zea-note-focus='on'] [class*='zea-sidebar-status']) {
		display: none !important;
	}
	:global(html[data-zea-note-focus='on']) {
		--sidebar-width: 0px;
	}
	:global(html[data-zea-note-focus='on'] .app [class*='max-w-[calc(100%-var(--sidebar-width))]']) {
		max-width: 100% !important;
	}
	:global(html[data-zea-note-focus='on'] #note-content-container .ProseMirror) {
		max-width: 720px;
		margin-inline: auto;
		padding-top: 18vh;
		padding-bottom: 45vh;
		font-size: 1.08em;
		line-height: 1.85;
	}
	:global(html[data-zea-note-focus='on'] #note-content-container .ProseMirror > *) {
		opacity: 0.28;
		transition: opacity 0.35s ease;
	}
	:global(html[data-zea-note-focus='on'] #note-content-container .ProseMirror > .zea-focus-line) {
		opacity: 1;
	}

	/* Kali: terminal flavour. */
	:global(html[data-zea-theme='kali']) .zns-trigger,
	:global(html[data-zea-theme='kali']) .zns-panel,
	:global(html[data-zea-theme='kali']) .zns-focusbar {
		font-family: var(--kali-mono, ui-monospace, monospace);
	}
	:global(html[data-zea-theme='kali']) .zns-panel {
		border-color: var(--kali-edge, #2f8cff);
		border-radius: 8px;
		box-shadow:
			0 0 30px -10px rgba(47, 140, 255, 0.6),
			0 24px 60px -20px #000;
	}
	:global(html[data-zea-theme='kali']) .zns-trigger {
		border-radius: 4px;
		color: #3dd56d;
		border-color: rgba(61, 213, 109, 0.45);
		background: rgba(61, 213, 109, 0.08);
	}
	:global(html[data-zea-theme='kali']) .zns-focusbar span:first-child {
		color: #3dd56d;
	}
	:global(html[data-zea-theme='kali']) .zns-focusbar span:first-child::before {
		content: '└─$ ';
		color: #3f8cff;
	}
</style>
