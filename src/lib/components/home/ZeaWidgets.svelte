<script lang="ts">
	import { onMount, onDestroy } from 'svelte';
	import { goto } from '$app/navigation';

	type Size = 's' | 'm' | 'l';
	type Kind =
		| 'clock'
		| 'date'
		| 'battery'
		| 'todo'
		| 'notes'
		| 'ask'
		| 'links'
		| 'glyph'
		| 'counter'
		| 'timer'
		| 'world'
		| 'agenda';
	type Widget = { id: string; kind: Kind; size: Size };

	const CATALOG: Record<Kind, { name: string; sizes: Size[] }> = {
		clock: { name: 'Dot clock', sizes: ['s', 'm', 'l'] },
		date: { name: 'Date', sizes: ['s', 'm'] },
		battery: { name: 'Battery', sizes: ['s', 'm'] },
		todo: { name: 'To-do', sizes: ['m', 'l'] },
		notes: { name: 'Scratch note', sizes: ['m', 'l'] },
		ask: { name: 'Ask AI', sizes: ['s', 'm'] },
		links: { name: 'Quick links', sizes: ['s', 'm'] },
		glyph: { name: 'Glyph', sizes: ['s', 'm'] },
		counter: { name: 'Counter', sizes: ['s'] },
		timer: { name: 'Focus timer', sizes: ['s', 'm'] },
		world: { name: 'World clock', sizes: ['m'] },
		agenda: { name: 'Today agenda', sizes: ['m', 'l'] }
	};

	const DEFAULTS: Widget[] = [
		{ id: 'w1', kind: 'clock', size: 'm' },
		{ id: 'w2', kind: 'date', size: 's' },
		{ id: 'w3', kind: 'battery', size: 's' },
		{ id: 'w4', kind: 'todo', size: 'm' },
		{ id: 'w5', kind: 'ask', size: 'm' }
	];

	const GLYPHS: Record<string, string> = {
		'0': '01110100011001110101110011000101110',
		'1': '00100011000010000100001000010001110',
		'2': '01110100010000100010001000100011111',
		'3': '11110000010000101110000010000111110',
		'4': '00010001100101010010111110001000010',
		'5': '11111100001111000001000011000101110',
		'6': '00110010001000011110100011000101110',
		'7': '11111000010001000100010000100001000',
		'8': '01110100011000101110100011000101110',
		'9': '01110100011000101111000010001001100',
		':': '00000001000010000000001000010000000'
	};

	const read = <T,>(key: string, fallback: T): T => {
		try {
			const raw = localStorage.getItem(key);
			return raw ? (JSON.parse(raw) as T) : fallback;
		} catch {
			return fallback;
		}
	};
	const write = (key: string, value: unknown) => {
		try {
			localStorage.setItem(key, JSON.stringify(value));
		} catch {}
	};

	let widgets: Widget[] = DEFAULTS;
	let editing = false;
	let adding = false;
	let now = new Date();
	let battery = 100;
	let timer: ReturnType<typeof setInterval>;
	let dragId = '';
	let pulse = 0;
	let todos: Record<string, { t: string; d: boolean }[]> = {};
	let notes: Record<string, string> = {};
	let counts: Record<string, number> = {};
	let askText = '';
	// Focus timer (25 min), world clock zones and today's calendar events.
	let timerLeft = 25 * 60;
	let timerRunning = false;
	const ZONES: [string, string][] = [
		['LON', 'Europe/London'],
		['NYC', 'America/New_York'],
		['DEL', 'Asia/Kolkata'],
		['TYO', 'Asia/Tokyo']
	];
	let agenda: { title: string; time: string }[] = [];
	const zoneTime = (tz: string, d: Date) =>
		d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false, timeZone: tz });
	const timerText = (n: number) => `${pad(Math.floor(n / 60))}:${pad(n % 60)}`;

	onMount(() => {
		widgets = read('zeaWidgets', DEFAULTS);
		todos = read('zeaWidgetTodos', {});
		notes = read('zeaWidgetNotes', {});
		counts = read('zeaWidgetCounts', {});
		timer = setInterval(() => {
			now = new Date();
			pulse = (pulse + 1) % 8;
			if (timerRunning && timerLeft > 0) timerLeft -= 1;
			if (timerLeft === 0) timerRunning = false;
		}, 1000);
		loadAgenda();
		(navigator as any).getBattery?.().then((b: any) => {
			const update = () => (battery = Math.round(b.level * 100));
			update();
			b.onlevelchange = update;
		});
	});
	onDestroy(() => clearInterval(timer));

	async function loadAgenda() {
		try {
			const start = new Date();
			start.setHours(0, 0, 0, 0);
			const end = new Date(start.getTime() + 86400000);
			const res = await fetch(
				`/api/v1/calendar/events?start=${start.toISOString()}&end=${end.toISOString()}`,
				{ headers: { Authorization: `Bearer ${localStorage.token}` } }
			);
			if (!res.ok) return;
			const data = await res.json();
			const list = Array.isArray(data) ? data : (data.events ?? []);
			agenda = list.slice(0, 6).map((e: any) => ({
				title: e.title ?? e.name ?? 'Event',
				time: e.start_at
					? new Date(
							typeof e.start_at === 'number' ? e.start_at / 1e6 : e.start_at
						).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })
					: ''
			}));
		} catch {}
	}

	const save = () => write('zeaWidgets', widgets);
	const pad = (n: number) => String(n).padStart(2, '0');
	$: clockText = `${pad(now.getHours())}:${pad(now.getMinutes())}`;

	function add(kind: Kind) {
		widgets = [...widgets, { id: 'w' + Date.now(), kind, size: CATALOG[kind].sizes[0] }];
		adding = false;
		save();
	}
	function remove(id: string) {
		widgets = widgets.filter((w) => w.id !== id);
		save();
	}
	function resize(w: Widget) {
		const sizes = CATALOG[w.kind].sizes;
		w.size = sizes[(sizes.indexOf(w.size) + 1) % sizes.length];
		widgets = widgets;
		save();
	}
	function drop(targetId: string) {
		const from = widgets.findIndex((w) => w.id === dragId);
		const to = widgets.findIndex((w) => w.id === targetId);
		if (from < 0 || to < 0 || from === to) return;
		const next = [...widgets];
		const [moved] = next.splice(from, 1);
		next.splice(to, 0, moved);
		widgets = next;
		dragId = '';
		save();
	}
	function addTodo(id: string, e: KeyboardEvent) {
		const input = e.currentTarget as HTMLInputElement;
		if (e.key !== 'Enter' || !input.value.trim()) return;
		todos[id] = [...(todos[id] ?? []), { t: input.value.trim(), d: false }];
		input.value = '';
		todos = todos;
		write('zeaWidgetTodos', todos);
	}
	function toggleTodo(id: string, i: number) {
		todos[id][i].d = !todos[id][i].d;
		todos = todos;
		write('zeaWidgetTodos', todos);
	}
	function ask(e: KeyboardEvent) {
		if (e.key === 'Enter' && !e.shiftKey && askText.trim()) {
			e.preventDefault();
			void goto('/?q=' + encodeURIComponent(askText.trim()));
		}
	}
	const LINKS: [string, string][] = [
		['Chat', '/'],
		['Notes', '/notes'],
		['Automations', '/automations'],
		['Playground', '/playground']
	];
</script>

<section class="zw" class:editing aria-label="Widgets">
	<div class="zw-bar">
		<span class="zw-title">WIDGETS</span>
		<span class="zw-actions">
			<button type="button" on:click={() => (adding = !adding)}>+ Add</button>
			<button type="button" class:on={editing} on:click={() => (editing = !editing)}>
				{editing ? 'Done' : 'Edit'}
			</button>
		</span>
	</div>

	{#if adding}
		<div class="zw-picker">
			{#each Object.entries(CATALOG) as [kind, def]}
				<button type="button" on:click={() => add(kind as Kind)}>{def.name}</button>
			{/each}
		</div>
	{/if}

	<div class="zw-grid">
		{#each widgets as w (w.id)}
			<div
				class="zw-card {w.size}"
				role="group"
				draggable={editing}
				on:dragstart={() => (dragId = w.id)}
				on:dragover|preventDefault
				on:drop|preventDefault={() => drop(w.id)}
			>
				{#if editing}
					<div class="zw-tools">
						<button type="button" aria-label="Resize" on:click={() => resize(w)}>↔</button>
						<button type="button" aria-label="Remove" class="x" on:click={() => remove(w.id)}
							>×</button
						>
					</div>
				{/if}

				<h4>{CATALOG[w.kind].name}</h4>

				{#if w.kind === 'clock'}
					<div class="zw-dots-row" aria-label={clockText}>
						{#each clockText.split('') as ch}
							<div class="zw-dots" class:colon={ch === ':'}>
								{#each (GLYPHS[ch] ?? '').split('') as bit}
									<span class:on={bit === '1'}></span>
								{/each}
							</div>
						{/each}
					</div>
				{:else if w.kind === 'date'}
					<div class="zw-big">{pad(now.getDate())}</div>
					<div class="zw-dim">
						{now.toLocaleDateString(undefined, { weekday: 'long', month: 'short' }).toUpperCase()}
					</div>
				{:else if w.kind === 'battery'}
					<div class="zw-big">{battery}%</div>
					<div class="zw-bar-dots">
						{#each Array(20) as _, i}<span class:on={i < Math.round(battery / 5)}></span>{/each}
					</div>
				{:else if w.kind === 'todo'}
					<div class="zw-todo">
						{#each todos[w.id] ?? [{ t: 'Add your first task', d: false }] as item, i}
							<label>
								<input type="checkbox" checked={item.d} on:change={() => toggleTodo(w.id, i)} />
								<span class:done={item.d}>{item.t}</span>
							</label>
						{/each}
						<input
							class="zw-input"
							placeholder="+ add (enter)"
							on:keydown={(e) => addTodo(w.id, e)}
						/>
					</div>
				{:else if w.kind === 'notes'}
					<textarea
						class="zw-input grow"
						placeholder="type here…"
						value={notes[w.id] ?? ''}
						on:input={(e) => {
							notes[w.id] = e.currentTarget.value;
							write('zeaWidgetNotes', notes);
						}}
					></textarea>
				{:else if w.kind === 'ask'}
					<textarea
						class="zw-input grow"
						placeholder="ask anything… (enter)"
						bind:value={askText}
						on:keydown={ask}
					></textarea>
					<div class="zw-dim">opens in chat</div>
				{:else if w.kind === 'links'}
					<div class="zw-links">
						{#each LINKS as [label, href]}
							<button type="button" on:click={() => goto(href)}>{label}</button>
						{/each}
					</div>
				{:else if w.kind === 'glyph'}
					<div class="zw-glyph">
						{#each Array(40) as _, i}
							{@const x = i % 8}
							{@const d = Math.abs(x - 3.5) + Math.abs(((i / 8) | 0) - 2)}
							<span class:red={d >= pulse - 1 && d <= pulse + 1}></span>
						{/each}
					</div>
				{:else if w.kind === 'timer'}
					<button
						type="button"
						class="zw-count"
						on:click={() => {
							if (timerLeft === 0) timerLeft = 25 * 60;
							timerRunning = !timerRunning;
						}}>{timerText(timerLeft)}</button
					>
					<div class="zw-dim">{timerRunning ? 'tap to pause' : 'tap to start'}</div>
				{:else if w.kind === 'world'}
					<div class="zw-world">
						{#each ZONES as [label, tz]}
							<div><span class="zw-dim">{label}</span><b>{zoneTime(tz, now)}</b></div>
						{/each}
					</div>
				{:else if w.kind === 'agenda'}
					<div class="zw-todo">
						{#each agenda as item}
							<label><span class="zw-dim">{item.time}</span><span>{item.title}</span></label>
						{:else}
							<div class="zw-dim">No events today</div>
						{/each}
					</div>
				{:else if w.kind === 'counter'}
					<button
						type="button"
						class="zw-count"
						on:click={() => {
							counts[w.id] = (counts[w.id] ?? 0) + 1;
							counts = counts;
							write('zeaWidgetCounts', counts);
						}}>{counts[w.id] ?? 0}</button
					>
					<div class="zw-dim">tap to count</div>
				{/if}
			</div>
		{/each}
	</div>
</section>

<style>
	.zw {
		--zw-fg: var(--app-fg, #111);
		--zw-line: var(--zea-line, rgba(128, 128, 128, 0.3));
		--zw-panel: var(--zea-panel, rgba(128, 128, 128, 0.08));
		--zw-red: var(--zea-accent, #ff2a1f);
		margin: 0 0 16px;
		color: var(--zw-fg);
	}
	.zw-bar {
		display: flex;
		align-items: center;
		justify-content: space-between;
		margin-bottom: 8px;
	}
	.zw-title {
		font-size: 11px;
		letter-spacing: 0.18em;
		opacity: 0.65;
	}
	.zw-actions button,
	.zw-picker button,
	.zw-links button {
		border: 1px solid var(--zw-line);
		background: transparent;
		color: inherit;
		border-radius: 999px;
		padding: 4px 12px;
		font-size: 12px;
		cursor: pointer;
	}
	.zw-actions {
		display: flex;
		gap: 6px;
	}
	.zw-actions button.on,
	.zw-actions button:hover,
	.zw-picker button:hover,
	.zw-links button:hover {
		border-color: var(--zw-red);
		color: var(--zw-red);
	}
	.zw-picker {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
		margin-bottom: 10px;
	}
	.zw-grid {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		grid-auto-rows: 84px;
		gap: 10px;
	}
	@media (max-width: 720px) {
		.zw-grid {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
	}
	.zw-card {
		position: relative;
		display: flex;
		flex-direction: column;
		min-width: 0;
		padding: 12px 14px;
		overflow: hidden;
		border: 1px solid var(--zw-line);
		border-radius: 26px;
		background: var(--zw-panel);
	}
	.zw-card.s {
		grid-column: span 1;
	}
	.zw-card.m {
		grid-column: span 2;
		grid-row: span 2;
	}
	.zw-card.l {
		grid-column: span 4;
		grid-row: span 2;
	}
	.zw-card.s {
		grid-row: span 1;
	}
	.editing .zw-card {
		border: 1px dashed var(--zw-red);
		cursor: grab;
	}
	.zw-card h4 {
		margin: 0 0 6px;
		font-size: 10px;
		font-weight: 400;
		letter-spacing: 0.18em;
		text-transform: uppercase;
		opacity: 0.6;
	}
	.zw-tools {
		position: absolute;
		top: 8px;
		right: 10px;
		display: flex;
		gap: 4px;
	}
	.zw-tools button {
		width: 22px;
		height: 22px;
		padding: 0;
		border-radius: 50%;
		border: 1px solid var(--zw-fg);
		background: transparent;
		color: inherit;
		cursor: pointer;
	}
	.zw-tools .x {
		background: var(--zw-red);
		border-color: var(--zw-red);
		color: #fff;
	}
	.zw-big {
		font-size: 26px;
		line-height: 1.1;
		letter-spacing: 0.05em;
	}
	.zw-dim {
		font-size: 10px;
		opacity: 0.6;
	}
	.zw-dots-row {
		display: flex;
		flex: 1;
		align-items: center;
		justify-content: center;
		gap: 8px;
	}
	.zw-dots {
		display: grid;
		grid-template-columns: repeat(5, 4px);
		gap: 2px;
	}
	.zw-dots span,
	.zw-bar-dots span,
	.zw-glyph span {
		width: 4px;
		height: 4px;
		border-radius: 50%;
		background: var(--zw-line);
	}
	.zw-dots span.on,
	.zw-bar-dots span.on {
		background: var(--zw-fg);
	}
	.zw-dots.colon span.on {
		background: var(--zw-red);
	}
	.zw-bar-dots {
		display: flex;
		gap: 2px;
		margin-top: auto;
	}
	.zw-glyph {
		display: grid;
		grid-template-columns: repeat(8, 4px);
		gap: 3px;
		margin: auto;
	}
	.zw-glyph span.red {
		background: var(--zw-red);
	}
	.zw-todo label {
		display: flex;
		align-items: center;
		gap: 8px;
		padding: 3px 0;
		font-size: 12px;
	}
	.zw-todo input[type='checkbox'] {
		appearance: none;
		width: 12px;
		height: 12px;
		margin: 0;
		border: 1px solid var(--zw-fg);
		border-radius: 50%;
		cursor: pointer;
	}
	.zw-todo input[type='checkbox']:checked {
		background: var(--zw-red);
		border-color: var(--zw-red);
	}
	.zw-todo .done {
		text-decoration: line-through;
		opacity: 0.5;
	}
	.zw-input {
		width: 100%;
		border: 0;
		outline: 0;
		background: transparent;
		color: inherit;
		font-size: 12px;
		resize: none;
	}
	.zw-input.grow {
		flex: 1;
	}
	.zw-links {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
	}
	.zw-world {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: 8px;
	}
	.zw-world div {
		display: flex;
		flex-direction: column;
		font-size: 18px;
	}
	.zw-count {
		border: 0;
		background: transparent;
		color: var(--zw-red);
		font-size: 26px;
		text-align: left;
		cursor: pointer;
		padding: 0;
	}
</style>
