<script lang="ts">
	import Modal from '../common/Modal.svelte';
	import { zeaAssistantOpen, zeaRemindersChanged } from '$lib/stores/zeaCommand';
	import {
		createReminder,
		deleteReminder,
		getPreferences,
		listHistory,
		listReminders,
		reminderIcons,
		savePreferences,
		type Preferences,
		type Reminder,
		type ReminderEvent,
		type Repeat
	} from '$lib/apis/companion';

	export let canNotes = false;
	export let canCalendar = false;

	type Tab = 'reminders' | 'settings' | 'history';
	const tabs: [Tab, string][] = [
		['reminders', 'My reminders'],
		['settings', 'Settings'],
		['history', 'History']
	];
	const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
	const repeats: Record<Repeat, string> = {
		none: 'Once',
		daily: 'Every day',
		weekdays: 'Weekdays',
		weekly: 'Every week'
	};

	let tab: Tab = 'reminders';
	let preferences: Preferences | null = null;
	let reminders: Reminder[] = [];
	let history: ReminderEvent[] = [];
	let title = '';
	let when = '';
	let repeat: Repeat = 'none';
	let busy = false;
	let message = '';
	let error = '';
	let wasOpen = false;

	$: if ($zeaAssistantOpen !== wasOpen) {
		wasOpen = $zeaAssistantOpen;
		if (wasOpen) void load();
	}
	$: dndActive = !!preferences && preferences.dnd_until * 1000 > Date.now();

	const formatTime = (seconds: number) =>
		new Date(seconds * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });

	async function run(work: () => Promise<void>) {
		busy = true;
		error = '';
		message = '';
		try {
			await work();
		} catch (err) {
			error = err instanceof Error ? err.message : 'Something went wrong.';
		} finally {
			busy = false;
		}
	}

	const load = () =>
		run(async () => {
			[preferences, reminders, history] = await Promise.all([
				getPreferences(),
				listReminders(),
				listHistory()
			]);
		});

	const save = (changes: Partial<Preferences> = {}) =>
		run(async () => {
			if (!preferences) return;
			preferences = await savePreferences({ ...preferences, ...changes });
			message = 'Saved.';
			zeaRemindersChanged.update((n) => n + 1);
		});

	const add = () =>
		run(async () => {
			const dueAt = Math.floor(new Date(when).getTime() / 1000);
			await createReminder(title, dueAt, repeat);
			title = '';
			when = '';
			repeat = 'none';
			reminders = await listReminders();
			message = 'Reminder added.';
			zeaRemindersChanged.update((n) => n + 1);
		});

	const remove = (id: string) =>
		run(async () => {
			await deleteReminder(id);
			reminders = await listReminders();
			zeaRemindersChanged.update((n) => n + 1);
		});

	function toggleDay(day: number) {
		if (!preferences) return;
		const selected = preferences.working_days;
		preferences.working_days = selected.includes(day)
			? selected.filter((d) => d !== day)
			: [...selected, day].sort();
	}
</script>

{#if $zeaAssistantOpen}
	<Modal bind:show={$zeaAssistantOpen} size="md" ariaLabel="Zea personal assistant">
		<div class="assistant">
			<header>
				<h2>Personal assistant</h2>
				<button type="button" aria-label="Close" on:click={() => zeaAssistantOpen.set(false)}
					>×</button
				>
			</header>
			<nav aria-label="Assistant sections">
				{#each tabs as [id, label]}
					<button
						type="button"
						aria-current={tab === id}
						on:click={() => {
							tab = id;
							message = error = '';
						}}>{label}</button
					>
				{/each}
			</nav>

			<div class="body">
				{#if !preferences}
					<p class="hint">{busy ? 'Loading…' : 'Your settings could not be loaded.'}</p>
					{#if !busy}<button type="button" class="button" on:click={load}>Try again</button>{/if}
				{:else if tab === 'reminders'}
					<form on:submit|preventDefault={add}>
						<label class="stack">
							Remind me to
							<input bind:value={title} required maxlength="200" placeholder="Call the vendor" />
						</label>
						<div class="row">
							<label class="stack">
								When
								<input type="datetime-local" bind:value={when} required />
							</label>
							<label class="stack">
								Repeat
								<select bind:value={repeat}>
									{#each Object.entries(repeats) as [value, label]}
										<option {value}>{label}</option>
									{/each}
								</select>
							</label>
							<button type="submit" class="button" disabled={busy}>Add</button>
						</div>
					</form>
					<ul>
						{#each reminders as reminder (reminder.id)}
							<li>
								<span>
									<strong>{reminder.title}</strong>
									<small>{formatTime(reminder.next_at)} · {repeats[reminder.repeat]}</small>
								</span>
								<button
									type="button"
									class="button"
									disabled={busy}
									aria-label={`Delete reminder ${reminder.title}`}
									on:click={() => remove(reminder.id)}>Delete</button
								>
							</li>
						{:else}
							<li class="hint">No custom reminders yet.</li>
						{/each}
					</ul>
				{:else if tab === 'settings'}
					<form on:submit|preventDefault={() => save()}>
						<fieldset>
							<legend>Workspace access</legend>
							<p class="hint">The companion reads only what you allow here.</p>
							<label
								><input type="checkbox" bind:checked={preferences.access_tasks} /> My assigned tasks</label
							>
							{#if canNotes}
								<label
									><input type="checkbox" bind:checked={preferences.access_notes} /> Checklists in my
									notes</label
								>
							{/if}
							{#if canCalendar}
								<label
									><input type="checkbox" bind:checked={preferences.access_calendar} /> My calendar</label
								>
							{/if}
						</fieldset>

						<fieldset>
							<legend>Reminders</legend>
							<div class="line">
								<label
									><input type="checkbox" bind:checked={preferences.hydration_enabled} /> Drink water</label
								>
								<label
									>every <input
										type="number"
										min="15"
										max="480"
										required
										bind:value={preferences.hydration_minutes}
									/> min</label
								>
							</div>
							<div class="line">
								<label
									><input type="checkbox" bind:checked={preferences.break_enabled} /> Rest and stretch</label
								>
								<label
									>every <input
										type="number"
										min="15"
										max="480"
										required
										bind:value={preferences.break_minutes}
									/> min</label
								>
							</div>
							<label
								><input
									type="checkbox"
									bind:checked={preferences.tasks_enabled}
									disabled={!preferences.access_tasks}
								/> Overdue tasks and tasks due by tomorrow</label
							>
							{#if canNotes}
								<label
									><input
										type="checkbox"
										bind:checked={preferences.notes_enabled}
										disabled={!preferences.access_notes}
									/> Unchecked action items in notes</label
								>
							{/if}
							{#if canCalendar}
								<div class="line">
									<label
										><input
											type="checkbox"
											bind:checked={preferences.meetings_enabled}
											disabled={!preferences.access_calendar}
										/> Upcoming meetings</label
									>
									<label
										><input
											type="number"
											min="1"
											max="60"
											required
											bind:value={preferences.meeting_lead_minutes}
										/> min before</label
									>
								</div>
							{/if}
							<div class="line">
								<label
									><input type="checkbox" bind:checked={preferences.eod_enabled} /> End-of-day report</label
								>
								<input
									type="time"
									required
									aria-label="End-of-day report time"
									bind:value={preferences.eod_time}
								/>
							</div>
							<div class="line">
								<label
									><input type="checkbox" bind:checked={preferences.briefing_enabled} /> Morning briefing</label
								>
								<input
									type="time"
									required
									aria-label="Morning briefing time"
									bind:value={preferences.briefing_time}
								/>
							</div>
							<div class="line">
								<label
									><input type="checkbox" bind:checked={preferences.summary_enabled} /> End-of-day summary</label
								>
								<input
									type="time"
									required
									aria-label="End-of-day summary time"
									bind:value={preferences.summary_time}
								/>
							</div>
						</fieldset>

						<fieldset>
							<legend>Working hours</legend>
							<div class="row">
								<label class="stack"
									>Start <input type="time" required bind:value={preferences.work_start} /></label
								>
								<label class="stack"
									>End <input type="time" required bind:value={preferences.work_end} /></label
								>
							</div>
							<div class="days">
								{#each days as day, index}
									<button
										type="button"
										class="button"
										aria-pressed={preferences.working_days.includes(index)}
										on:click={() => toggleDay(index)}>{day}</button
									>
								{/each}
							</div>
						</fieldset>

						<fieldset>
							<legend>Quiet time</legend>
							<div class="line">
								<label
									><input type="checkbox" bind:checked={preferences.quiet_enabled} /> Quiet hours</label
								>
								<span>
									<input
										type="time"
										required
										aria-label="Quiet hours start"
										bind:value={preferences.quiet_start}
									/>
									to
									<input
										type="time"
										required
										aria-label="Quiet hours end"
										bind:value={preferences.quiet_end}
									/>
								</span>
							</div>
							<div class="line">
								<span
									>{dndActive
										? `Do Not Disturb until ${formatTime(preferences.dnd_until)}`
										: 'Do Not Disturb is off'}</span
								>
								<button
									type="button"
									class="button"
									disabled={busy}
									on:click={() =>
										save({ dnd_until: dndActive ? 0 : Math.floor(Date.now() / 1000) + 3600 })}
									>{dndActive ? 'Turn off' : 'Pause for 1 hour'}</button
								>
							</div>
						</fieldset>

						<fieldset>
							<legend>Delivery</legend>
							<label
								><input type="checkbox" bind:checked={preferences.voice_enabled} /> Read reminder titles
								aloud</label
							>
							<label
								>Snooze for <input
									type="number"
									min="5"
									max="120"
									required
									bind:value={preferences.snooze_minutes}
								/> minutes</label
							>
							<p class="hint">Reminders appear while Zea Cowork is open in your browser.</p>
						</fieldset>

						<button type="submit" class="button primary" disabled={busy}>Save settings</button>
					</form>
				{:else}
					<ul>
						{#each history as event (event.id)}
							<li>
								<span>
									<strong>{reminderIcons[event.kind] ?? '🔔'} {event.title}</strong>
									<small>{formatTime(event.updated_at)}</small>
								</span>
								<small>{event.status === 'expired' ? 'passed' : event.status}</small>
							</li>
						{:else}
							<li class="hint">No reminders yet. History is kept for 30 days.</li>
						{/each}
					</ul>
				{/if}
			</div>
			<footer>
				{#if error}<span class="error" role="alert">{error}</span>
				{:else}<span role="status">{message}</span>{/if}
			</footer>
		</div>
	</Modal>
{/if}

<style>
	.assistant {
		display: flex;
		flex-direction: column;
		max-height: 80dvh;
		color: var(--app-fg);
		font-size: 13px;
	}
	header {
		display: flex;
		justify-content: space-between;
		align-items: center;
		padding: 16px 18px 8px;
	}
	h2 {
		font-size: 17px;
		font-weight: 600;
		margin: 0;
	}
	header button {
		font-size: 21px;
		width: 28px;
	}
	nav {
		display: flex;
		gap: 4px;
		padding: 0 18px;
		border-bottom: 1px solid var(--zea-line);
	}
	nav button {
		padding: 7px 10px;
		border-bottom: 2px solid transparent;
	}
	nav button[aria-current='true'] {
		border-color: var(--zea-accent);
		color: var(--zea-accent);
		font-weight: 600;
	}
	.body {
		flex: 1;
		min-height: 0;
		overflow: auto;
		padding: 14px 18px;
	}
	form,
	fieldset,
	.stack {
		display: flex;
		flex-direction: column;
		gap: 8px;
	}
	form {
		gap: 14px;
	}
	.stack {
		gap: 4px;
		flex: 1;
		min-width: 0;
	}
	fieldset {
		border: 1px solid var(--zea-line);
		border-radius: 8px;
		padding: 10px 12px;
	}
	legend {
		font-weight: 600;
		padding: 0 4px;
	}
	.row {
		display: flex;
		flex-wrap: wrap;
		align-items: flex-end;
		gap: 8px;
	}
	.line {
		display: flex;
		flex-wrap: wrap;
		justify-content: space-between;
		align-items: center;
		gap: 8px;
	}
	input:not([type='checkbox']),
	select {
		background: transparent;
		color: inherit;
		border: 1px solid var(--zea-line);
		border-radius: 6px;
		padding: 5px 7px;
		min-width: 0;
	}
	input[type='number'] {
		width: 70px;
	}
	input:disabled {
		opacity: 0.45;
	}
	option {
		background: var(--zea-panel);
	}
	.button {
		border: 1px solid var(--zea-line);
		border-radius: 6px;
		padding: 5px 10px;
		color: var(--zea-accent);
	}
	.primary {
		border-color: var(--zea-accent);
		font-weight: 600;
		align-self: flex-start;
	}
	.days {
		display: flex;
		flex-wrap: wrap;
		gap: 5px;
	}
	.days button[aria-pressed='true'] {
		background: var(--zea-glow);
		border-color: var(--zea-accent);
		font-weight: 600;
	}
	button:disabled {
		opacity: 0.5;
	}
	ul {
		list-style: none;
		margin: 12px 0 0;
		padding: 0;
	}
	li {
		display: flex;
		justify-content: space-between;
		align-items: center;
		gap: 10px;
		padding: 8px 0;
		border-bottom: 1px solid var(--zea-line);
	}
	li > span {
		display: flex;
		flex-direction: column;
		min-width: 0;
		overflow-wrap: anywhere;
	}
	small,
	.hint {
		font-size: 11px;
		opacity: 0.7;
		margin: 0;
	}
	footer {
		min-height: 34px;
		padding: 8px 18px;
		font-size: 12px;
		color: var(--zea-accent);
	}
	.error {
		color: #dc514f;
	}
</style>
