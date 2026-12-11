<script lang="ts">
	import { onDestroy } from 'svelte';
	import { models, settings } from '$lib/stores';
	import { generateOpenAIChatCompletion } from '$lib/apis/openai';
	import {
		available,
		helpPrompt,
		restriction,
		type HelpContext,
		type HelpTarget,
		type HelpTopic
	} from './zeaHelp';

	/** A guide topic to show, or null to ask the AI the typed question. */
	export let topic: HelpTopic | null;
	export let question = '';
	export let context: HelpContext;
	export let onBack: () => void;
	export let onGo: (target: HelpTarget) => void;

	let model = '';
	let answer = '';
	let error = '';
	let busy = false;
	let alive = true;
	onDestroy(() => (alive = false));

	$: choices = ($models ?? []).filter((item: any) => item.owned_by !== 'arena');
	$: if (!choices.some((item) => item.id === model)) {
		const preferred = $settings?.models?.[0];
		model = choices.find((item) => item.id === preferred)?.id ?? choices[0]?.id ?? '';
	}
	$: blocked = topic ? restriction(topic, context) : null;
	// Administrators may read a topic about a feature that is currently switched off.
	$: switchedOff = !!topic?.feature && context.isAdmin && !context.features[topic.feature];

	async function ask() {
		if (busy || !model || !question.trim()) return;
		busy = true;
		answer = '';
		error = '';
		try {
			const response = await generateOpenAIChatCompletion(localStorage.token, {
				model,
				stream: false,
				messages: [
					{ role: 'system', content: helpPrompt(context) },
					{ role: 'user', content: question.trim().slice(0, 2000) }
				]
			});
			const text = String(response?.choices?.[0]?.message?.content ?? '')
				.replace(/<think>[\s\S]*?<\/think>/g, '')
				.trim();
			if (!alive) return;
			if (text) answer = text;
			else error = 'The model returned no answer. Try another model.';
		} catch (failure) {
			if (alive) error = `Could not get an answer: ${failure}`;
		} finally {
			busy = false;
		}
	}
</script>

<div class="help">
	<button type="button" class="back" on:click={onBack}>← Back</button>
	{#if topic}
		<h3>{topic.question}</h3>
		{#if blocked}
			<p class="warning">{blocked}</p>
		{:else}
			<ol>
				{#each topic.steps as step}<li>{step}</li>{/each}
			</ol>
			{#if topic.note}<p class="note">{topic.note}</p>{/if}
			{#if switchedOff}
				<p class="warning">
					This feature is currently switched off or not set up. Check Settings → Admin → General.
				</p>
			{/if}
			{#if topic.target && available(topic, context) && !switchedOff}
				<button type="button" class="primary" on:click={() => topic?.target && onGo(topic.target)}>
					{'label' in topic.target ? topic.target.label : 'Take me there'} ↗
				</button>
			{/if}
		{/if}
	{:else}
		<h3>Ask AI about the platform</h3>
	{/if}

	<div class="ask">
		<input
			aria-label="Your question about the platform"
			placeholder="Ask a follow-up question…"
			bind:value={question}
			on:keydown={(event) => {
				if (event.key === 'Enter' && !event.isComposing) {
					event.preventDefault();
					void ask();
				}
			}}
		/>
		<select aria-label="Model that answers" bind:value={model} disabled={busy || !choices.length}>
			{#each choices as item (item.id)}<option value={item.id}>{item.name ?? item.id}</option
				>{/each}
		</select>
		<button
			type="button"
			class="primary"
			disabled={busy || !model || !question.trim()}
			on:click={ask}
		>
			{busy ? 'Thinking…' : 'Ask AI'}
		</button>
	</div>
	{#if !choices.length}
		<p class="warning">
			No AI model is available yet. {context.isAdmin
				? 'Add one under Settings → Admin → Connections.'
				: 'Please ask your administrator to add one.'}
		</p>
	{/if}
	<div role="status" aria-live="polite">
		{#if error}<p class="warning">{error}</p>{/if}
		{#if answer}
			<p class="answer">{answer}</p>
			<p class="note">AI answers can be wrong. Check before changing important settings.</p>
		{:else if !busy}
			<p class="note">
				Your question is sent to the selected model. Do not include passwords or API keys.
			</p>
		{/if}
	</div>
</div>

<style>
	.help {
		min-height: 0;
		flex: 1;
		overflow: auto;
		padding: 12px 20px 18px;
		font-size: 13px;
		line-height: 1.55;
	}
	h3 {
		font-size: 16px;
		font-weight: 600;
		margin: 10px 0;
	}
	ol {
		list-style: decimal;
		padding-left: 20px;
		margin: 8px 0;
	}
	li {
		margin: 5px 0;
	}
	.note {
		font-size: 11px;
		opacity: 0.75;
		margin: 8px 0;
	}
	.warning {
		border: 1px solid var(--zea-amber);
		border-radius: 7px;
		padding: 8px 10px;
		margin: 9px 0;
	}
	.answer {
		white-space: pre-wrap;
		overflow-wrap: anywhere;
		border-left: 2px solid var(--zea-accent);
		padding-left: 11px;
		margin: 12px 0;
	}
	.back,
	.primary,
	input,
	select {
		border: 1px solid var(--zea-line);
		border-radius: 7px;
		padding: 6px 11px;
		font-size: 12px;
		background: var(--zea-chrome);
		color: var(--app-fg);
	}
	.back,
	.primary {
		color: var(--zea-accent);
		font-weight: 600;
	}
	.primary:disabled {
		opacity: 0.5;
	}
	.ask {
		display: flex;
		flex-wrap: wrap;
		gap: 7px;
		margin-top: 16px;
		padding-top: 13px;
		border-top: 1px solid var(--zea-line);
	}
	input {
		flex: 1;
		min-width: 180px;
	}
	select {
		max-width: 180px;
	}
	:is(button, input, select):focus-visible {
		outline: 2px solid var(--zea-accent);
		outline-offset: 2px;
	}
</style>
