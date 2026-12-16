<script lang="ts">
	import { getContext, onDestroy } from 'svelte';
	import { goto } from '$app/navigation';
	import { fly } from 'svelte/transition';
	import { models } from '$lib/stores';
	import { pulseCard, pulseStats } from '$lib/stores/zeaPulse';
	import {
		getDailyModelUsage,
		getUserUsage,
		type DailyModelUsage,
		type UserUsageHeatmapEntry
	} from '$lib/apis/users';

	const i18n: any = getContext('i18n');

	let usage: DailyModelUsage | null = null;
	let week: UserUsageHeatmapEntry[] = [];
	let failed = false;
	let loadedFor: object | null = null;

	const load = async () => {
		failed = false;
		usage = null;
		week = [];
		try {
			const token = localStorage.token;
			const [daily, history] = await Promise.all([
				getDailyModelUsage(token),
				getUserUsage(token, { days: 7 }).catch(() => null)
			]);
			usage = daily;
			week = (history?.heatmap ?? []).slice(-7);
		} catch (error) {
			failed = true;
		}
	};

	// Reload each time the card is opened from a new message.
	$: if ($pulseCard && $pulseCard !== loadedFor) {
		loadedFor = $pulseCard;
		void load();
	}
	$: if (!$pulseCard) loadedFor = null;

	const close = () => pulseCard.set(null);
	const openChannel = async () => {
		const path = $pulseCard?.path;
		close();
		if (path) await goto(path);
	};

	$: peak = Math.max(1, ...week.map((day) => day.tokens));
	$: percent =
		usage && usage.token_budget > 0
			? Math.min(100, Math.round((usage.tokens_used / usage.token_budget) * 100))
			: null;
	$: low = usage?.tokens_remaining != null && usage.tokens_remaining * 10 <= usage.token_budget;
	$: top = (usage?.models ?? []).slice(0, 3);
	$: topMax = Math.max(1, ...top.map((model) => model.total_tokens));
	$: sessionChannels = Object.keys($pulseStats.channels).length;
	const name = (id: string) => ($models ?? []).find((model) => model.id === id)?.name ?? id;
	const fmt = (n: number) => n.toLocaleString($i18n.language);
	const weekday = (date: string) =>
		new Date(date).toLocaleDateString($i18n.language, { weekday: 'narrow' });

	const onKey = (event: KeyboardEvent) => {
		if ($pulseCard && event.key === 'Escape') close();
	};
	onDestroy(close);
</script>

<svelte:window on:keydown={onKey} />

{#if $pulseCard}
	<div
		class="zc-card"
		role="dialog"
		aria-label={$i18n.t('Usage analytics')}
		transition:fly={{ y: -10, duration: 180 }}
	>
		<div class="zc-top">
			<span class="zc-title">{$i18n.t('Usage today')}</span>
			<button type="button" class="zc-x" aria-label={$i18n.t('Close')} on:click={close}>×</button>
		</div>

		{#if failed}
			<p class="zc-dim">{$i18n.t('Could not load usage.')}</p>
		{:else if !usage}
			<p class="zc-dim">{$i18n.t('Loading...')}</p>
		{:else}
			<div class="zc-big">
				<span class="zc-num">{fmt(usage.tokens_used)}</span>
				<span class="zc-dim">{$i18n.t('tokens used')}</span>
				{#if usage.tokens_remaining !== null}
					<span class="zc-left" class:low
						>{$i18n.t('{{tokens}} left', { tokens: fmt(usage.tokens_remaining) })}</span
					>
				{/if}
			</div>
			{#if percent !== null}
				<div
					class="zc-bar"
					role="progressbar"
					aria-valuenow={percent}
					aria-valuemin="0"
					aria-valuemax="100"
				>
					<i class:low style={`width:${percent}%`}></i>
				</div>
			{/if}

			{#if top.length}
				<div class="zc-sec">{$i18n.t('Top models')}</div>
				{#each top as model (model.model_id)}
					<div class="zc-row">
						<span class="zc-model" title={name(model.model_id)}>{name(model.model_id)}</span>
						<span class="zc-track"
							><i style={`width:${(model.total_tokens / topMax) * 100}%`}></i></span
						>
						<span class="zc-val">{fmt(model.total_tokens)}</span>
					</div>
				{/each}
			{/if}

			{#if week.length}
				<div class="zc-sec">{$i18n.t('Last 7 days')}</div>
				<div class="zc-week">
					{#each week as day (day.date)}
						<span class="zc-day" title={`${day.date}: ${fmt(day.tokens)}`}>
							<i style={`height:${Math.max(6, (day.tokens / peak) * 100)}%`}></i>
							<b>{weekday(day.date)}</b>
						</span>
					{/each}
				</div>
			{/if}
		{/if}

		<div class="zc-foot">
			<span class="zc-dim"
				>{$i18n.t('{{count}} messages from {{channels}} channels this session', {
					count: $pulseStats.total,
					channels: sessionChannels
				})}</span
			>
		</div>
		<button type="button" class="zc-open" on:click={openChannel}>
			{$i18n.t('Open')} #{$pulseCard.channel}
		</button>
	</div>
{/if}

<style>
	.zc-card {
		--zc-fg: #1d1d1f;
		--zc-dim: #6e6e73;
		--zc-line: rgba(0, 0, 0, 0.08);
		--zc-accent: #0a84ff;
		--zc-warn: #ff9f0a;
		position: fixed;
		top: 4.5rem;
		right: 1rem;
		z-index: 9999;
		width: min(20rem, calc(100vw - 2rem));
		padding: 0.85rem 0.9rem 0.8rem;
		border-radius: 1.1rem;
		color: var(--zc-fg);
		background: rgba(255, 255, 255, 0.86);
		-webkit-backdrop-filter: saturate(180%) blur(26px);
		backdrop-filter: saturate(180%) blur(26px);
		box-shadow:
			0 18px 48px rgba(0, 0, 0, 0.2),
			0 0 0 0.5px rgba(0, 0, 0, 0.1);
		font-family: -apple-system, BlinkMacSystemFont, 'SF Pro Text', 'Segoe UI', sans-serif;
		font-size: 0.78rem;
	}
	:global(.dark) .zc-card {
		--zc-fg: #f5f5f7;
		--zc-dim: #a1a1a6;
		--zc-line: rgba(255, 255, 255, 0.1);
		background: rgba(38, 38, 42, 0.86);
		box-shadow:
			0 22px 56px rgba(0, 0, 0, 0.6),
			0 0 0 0.5px rgba(255, 255, 255, 0.14);
	}
	.zc-top {
		display: flex;
		justify-content: space-between;
		align-items: center;
		margin-bottom: 0.4rem;
	}
	.zc-title {
		font-weight: 600;
		font-size: 0.85rem;
	}
	.zc-x {
		border: 0;
		background: transparent;
		color: var(--zc-dim);
		font-size: 1.1rem;
		line-height: 1;
		cursor: pointer;
		border-radius: 50%;
		width: 1.4rem;
		height: 1.4rem;
	}
	.zc-x:hover {
		background: var(--zc-line);
	}
	.zc-dim {
		color: var(--zc-dim);
	}
	.zc-big {
		display: flex;
		flex-wrap: wrap;
		align-items: baseline;
		gap: 0.1rem 0.4rem;
	}
	.zc-num {
		font-size: 1.55rem;
		font-weight: 700;
		letter-spacing: -0.02em;
		font-variant-numeric: tabular-nums;
	}
	.zc-left {
		margin-left: auto;
		color: var(--zc-dim);
	}
	.zc-left.low {
		color: var(--zc-warn);
	}
	.zc-bar {
		height: 6px;
		margin: 0.45rem 0 0.2rem;
		border-radius: 3px;
		background: var(--zc-line);
		overflow: hidden;
	}
	.zc-bar i {
		display: block;
		height: 100%;
		border-radius: 3px;
		background: var(--zc-accent);
		transition: width 0.4s ease;
	}
	.zc-bar i.low {
		background: var(--zc-warn);
	}
	.zc-sec {
		margin: 0.7rem 0 0.3rem;
		font-size: 0.68rem;
		font-weight: 600;
		text-transform: uppercase;
		letter-spacing: 0.05em;
		color: var(--zc-dim);
	}
	.zc-row {
		display: grid;
		grid-template-columns: minmax(0, 1fr) 3.2rem auto;
		align-items: center;
		gap: 0.5rem;
		padding: 0.12rem 0;
	}
	.zc-model {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.zc-track {
		height: 4px;
		border-radius: 2px;
		background: var(--zc-line);
		overflow: hidden;
	}
	.zc-track i {
		display: block;
		height: 100%;
		background: var(--zc-accent);
	}
	.zc-val {
		min-width: 3.4rem;
		text-align: right;
		color: var(--zc-dim);
		font-variant-numeric: tabular-nums;
	}
	.zc-week {
		display: flex;
		gap: 0.35rem;
		height: 3.2rem;
		align-items: flex-end;
	}
	.zc-day {
		flex: 1;
		height: 100%;
		display: flex;
		flex-direction: column;
		justify-content: flex-end;
		align-items: center;
		gap: 0.2rem;
	}
	.zc-day i {
		display: block;
		width: 100%;
		border-radius: 3px;
		background: var(--zc-accent);
		opacity: 0.85;
	}
	.zc-day b {
		font-weight: 500;
		font-size: 0.6rem;
		color: var(--zc-dim);
	}
	.zc-foot {
		margin-top: 0.7rem;
		padding-top: 0.5rem;
		border-top: 1px solid var(--zc-line);
		font-size: 0.72rem;
	}
	.zc-open {
		margin-top: 0.55rem;
		width: 100%;
		border: 0;
		cursor: pointer;
		padding: 0.45rem;
		border-radius: 0.6rem;
		background: var(--zc-accent);
		color: #fff;
		font-weight: 600;
		font-size: 0.78rem;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.zc-open:hover {
		filter: brightness(1.08);
	}

	/* Kali: terminal window */
	:global([data-zea-theme='kali']) .zc-card {
		--zc-fg: #d7e3f4;
		--zc-dim: #8fa6c4;
		--zc-line: rgba(47, 140, 255, 0.22);
		--zc-accent: #2f8cff;
		border-radius: 0.45rem;
		background: rgba(10, 19, 34, 0.96);
		-webkit-backdrop-filter: none;
		backdrop-filter: none;
		box-shadow:
			0 0 0 1px #2f8cff,
			0 14px 40px rgba(0, 0, 0, 0.65);
		font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, Consolas, monospace;
	}
	:global([data-zea-theme='kali']) .zc-title {
		color: #7fd4ff;
	}
	:global([data-zea-theme='kali']) .zc-title::before {
		content: '┌──(kali㉿zea)-[~/usage]\A└─$ ';
		white-space: pre;
		color: #2f8cff;
		font-weight: 400;
	}
	:global([data-zea-theme='kali']) .zc-top {
		align-items: flex-start;
	}
	:global([data-zea-theme='kali']) .zc-bar,
	:global([data-zea-theme='kali']) .zc-bar i,
	:global([data-zea-theme='kali']) .zc-track,
	:global([data-zea-theme='kali']) .zc-track i,
	:global([data-zea-theme='kali']) .zc-day i {
		border-radius: 0;
	}
	:global([data-zea-theme='kali']) .zc-open {
		border-radius: 0.25rem;
		background: transparent;
		color: #7fd4ff;
		box-shadow: inset 0 0 0 1px #2f8cff;
	}
	:global([data-zea-theme='kali']) .zc-open::before {
		content: '$ ';
		color: #2f8cff;
	}
</style>
