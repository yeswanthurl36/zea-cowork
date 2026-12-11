<script lang="ts">
	import { onMount } from 'svelte';
	import { get } from 'svelte/store';
	import { voiceCall } from '$lib/stores';
	import { zeaRemindersChanged } from '$lib/stores/zeaCommand';
	import {
		actOnEvent,
		getPreferences,
		listDue,
		reminderIcons,
		type ReminderAction,
		type ReminderEvent
	} from '$lib/apis/companion';

	export let alignRight = true;
	export let alignBottom = true;
	export let openPage: (href: string, label: string) => void;

	let events: ReminderEvent[] = [];
	let busy = false;
	let error = '';
	let voice = false;
	let snoozeMinutes = 10;
	let generation = 0;
	const spoken = new Set<string>();

	$: current = events[0];
	$: destination = current ? linkFor(current) : null;

	function linkFor(event: ReminderEvent): [string, string] | null {
		if (event.kind === 'task') return ['/home?section=tasks', 'Tasks'];
		if (event.kind === 'eod') return ['/home?section=eod', 'Reports'];
		if (event.kind === 'note' && event.source_id) return [`/notes/${event.source_id}`, 'Notes'];
		if (event.kind === 'meeting') return ['/calendar', 'Calendar'];
		if (event.kind === 'briefing' || event.kind === 'summary') return ['/home', 'Cowork Home'];
		return null;
	}

	function announce(event: ReminderEvent) {
		if (!voice || spoken.has(event.id) || document.hidden || get(voiceCall)) return;
		if (!('speechSynthesis' in window)) return;
		spoken.add(event.id);
		window.speechSynthesis.speak(new SpeechSynthesisUtterance(event.title));
	}

	async function refresh() {
		if (!localStorage.token) return;
		const request = ++generation;
		try {
			const [preferences, due] = await Promise.all([getPreferences(), listDue()]);
			if (request !== generation) return;
			voice = preferences.voice_enabled;
			snoozeMinutes = preferences.snooze_minutes;
			events = due;
			if (due[0]) announce(due[0]);
		} catch (err) {
			// The next poll retries; a brief outage should not interrupt the workspace.
			console.debug('Companion reminders unavailable', err);
		}
	}

	async function act(action: ReminderAction) {
		if (!current || busy) return;
		busy = true;
		error = '';
		generation++;
		try {
			const id = current.id;
			await actOnEvent(id, action);
			events = events.filter((event) => event.id !== id);
			await refresh();
		} catch (err) {
			error = err instanceof Error ? err.message : 'Could not update this reminder.';
		} finally {
			busy = false;
		}
	}

	onMount(() => {
		const timer = setInterval(refresh, 60_000);
		const onVisible = () => !document.hidden && refresh();
		document.addEventListener('visibilitychange', onVisible);
		// Runs immediately on subscribe, which also performs the first load.
		const unsubscribe = zeaRemindersChanged.subscribe(() => void refresh());
		return () => {
			clearInterval(timer);
			document.removeEventListener('visibilitychange', onVisible);
			unsubscribe();
			window.speechSynthesis?.cancel();
		};
	});
</script>

{#if current}
	<div class="bubble" class:alignRight class:alignBottom role="status" aria-live="polite">
		<p class="title">
			<span aria-hidden="true">{reminderIcons[current.kind] ?? '🔔'}</span>
			{current.title}
		</p>
		{#if current.detail}<p class="detail">{current.detail}</p>{/if}
		{#if error}<p class="error" role="alert">{error}</p>{/if}
		<div class="actions">
			<button type="button" class="primary" disabled={busy} on:click={() => act('done')}>
				{current.kind === 'task' ? 'Complete task' : 'Done'}
			</button>
			<button
				type="button"
				disabled={busy}
				title={`Remind me again in ${snoozeMinutes} minutes`}
				on:click={() => act('snooze')}>Snooze</button
			>
			<button type="button" disabled={busy} on:click={() => act('dismiss')}>Dismiss</button>
		</div>
		{#if destination || events.length > 1}
			<div class="footer">
				{#if destination}
					<button type="button" on:click={() => destination && openPage(...destination)}>
						Open {destination[1]} ↗
					</button>
				{/if}
				{#if events.length > 1}<span>+{events.length - 1} more</span>{/if}
			</div>
		{/if}
	</div>
{/if}

<style>
	.bubble {
		position: absolute;
		left: calc(100% + 8px);
		top: 0;
		width: 232px;
		padding: 10px 11px;
		text-align: left;
		background: var(--zea-panel);
		color: var(--app-fg);
		border: 1px solid var(--zea-line);
		border-radius: 12px;
		box-shadow: 0 6px 22px #0003;
		cursor: default;
		touch-action: auto;
		z-index: 3;
		animation: pop 0.2s ease-out;
	}
	.alignRight {
		left: auto;
		right: calc(100% + 8px);
	}
	.alignBottom {
		top: auto;
		bottom: 0;
	}
	p {
		margin: 0;
		overflow-wrap: anywhere;
	}
	.title {
		font-size: 12px;
		font-weight: 600;
		line-height: 1.4;
	}
	.detail {
		margin-top: 4px;
		font-size: 11px;
		line-height: 1.45;
		white-space: pre-line;
		opacity: 0.75;
		max-height: 96px;
		overflow: auto;
	}
	.error {
		margin-top: 4px;
		font-size: 11px;
		color: #dc514f;
	}
	.actions {
		display: flex;
		gap: 5px;
		margin-top: 9px;
	}
	.actions button {
		flex: 1;
		padding: 4px 6px;
		font-size: 11px;
		border: 1px solid var(--zea-line);
		border-radius: 6px;
		color: var(--zea-accent);
		white-space: nowrap;
	}
	.actions .primary {
		border-color: var(--zea-accent);
		font-weight: 600;
	}
	button:disabled {
		opacity: 0.5;
	}
	button:focus-visible {
		outline: 2px solid var(--zea-accent);
		outline-offset: 2px;
	}
	.footer {
		display: flex;
		justify-content: space-between;
		gap: 8px;
		margin-top: 7px;
		font-size: 10px;
		color: var(--zea-accent);
	}
	.footer span {
		margin-left: auto;
	}
	@keyframes pop {
		from {
			opacity: 0;
			transform: scale(0.94);
		}
	}
	:global(html[data-zea-motion='off']) .bubble {
		animation: none;
	}
	@media (prefers-reduced-motion: reduce) {
		.bubble {
			animation: none;
		}
	}
	@media (max-width: 600px) {
		.bubble {
			position: fixed;
			inset: auto 12px 12px 12px;
			width: auto;
		}
	}
</style>
