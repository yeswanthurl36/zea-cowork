<script lang="ts">
	import ZeaCore from '../home/ZeaCore.svelte';
	import { coreStateLabel, type CoreState, type HologramModule } from '../home/zeaCoreState';
	import { buildActivity, resultFiles, type ActivityState } from './zeaActivity';
	export let message: any = null;
	export let hasRequest = false;
	export let busy = false;
	export let state: CoreState = 'ready';
	export let taskCount = 0;
	export let contextUsage: any = null;
	export let modelName = '';
	export let artifactCount = 0;
	export let onClose: () => void = () => {};
	export let onFocus: () => void = () => {};
	export let onVoice: (() => void) | null = null;
	export let onJump: () => void = () => {};
	export let onArtifacts: (() => void) | null = null;
	export let focus = false;
	let expanded = false;
	$: events = buildActivity(message, hasRequest, busy);
	$: completed = events.filter((e) => e.state === 'done').length;
	$: activeEvents = events.filter((e) => e.state === 'running' || e.state === 'waiting');
	$: files = resultFiles(message);
	$: sources = Array.isArray(message?.sources) ? message.sources.length : 0;
	$: displayed = expanded
		? events
		: events.length > 9
			? [...events.slice(0, 1), ...events.slice(-8)]
			: events;
	$: holoModules = [
		{ label: 'Active model', value: modelName || 'Not selected', detail: coreStateLabel[state] },
		{
			label: 'Execution steps',
			value: events.length,
			detail: `${completed} completed · ${activeEvents.length} active or waiting`,
			actionLabel: 'View conversation',
			action: onJump
		},
		{ label: 'Active tasks', value: taskCount, detail: 'Running backend task IDs' },
		{
			label: 'Context estimate',
			value: contextUsage
				? Number(contextUsage.estimated_tokens ?? contextUsage.tokens ?? 0).toLocaleString()
				: 'Unavailable',
			detail: contextUsage ? 'Estimated conversation tokens' : 'No context telemetry returned'
		},
		{
			label: 'Deliverables',
			value: files.length + artifactCount,
			detail: `${files.length} generated files · ${artifactCount} artifacts`,
			actionLabel: artifactCount && onArtifacts ? 'Open workbench' : 'View response',
			action: artifactCount && onArtifacts ? onArtifacts : onJump
		},
		{
			label: 'Citations',
			value: sources,
			detail: 'Sources attached to the current response',
			actionLabel: 'View response',
			action: onJump
		}
	] satisfies HologramModule[];
	const labels: Record<ActivityState, string> = {
		done: 'Completed',
		running: 'Running',
		waiting: 'Waiting',
		failed: 'Failed',
		stopped: 'Stopped'
	};
	const icons: Record<ActivityState, string> = {
		done: '✓',
		running: '◉',
		waiting: '○',
		failed: '!',
		stopped: '–'
	};
</script>

<section class="zea-activity-panel" class:focus aria-label="AI activity">
	<header>
		<div>
			<span class="eyebrow"><i></i> LIVE WORKSPACE</span>
			<h2>Activity</h2>
		</div>
		<div class="panel-actions">
			{#if !focus}<button
					type="button"
					title="Open intelligence focus mode"
					aria-label="Open intelligence focus mode"
					on:click={onFocus}>⤢</button
				>{/if}<button
				type="button"
				title="Close activity"
				aria-label="Close activity"
				on:click={onClose}>×</button
			>
		</div>
	</header>
	<div class="activity-content">
		<div class="activity-visual" data-state={state}>
			<ZeaCore
				cinematic
				compact={!focus}
				showRenderer={focus}
				{state}
				paused={!busy && !focus}
				expandable={!focus}
				hologramModules={holoModules}
			/>
			<div class="activity-visual-label"><span></span>{coreStateLabel[state]}</div>
		</div>
		{#if focus && onVoice}<button class="focus-voice" type="button" on:click={onVoice}
				>◉ Open voice conversation <span>↗</span></button
			>{/if}
		<div class="activity-metrics">
			<div><small>STEPS RECORDED</small><strong>{events.length}</strong></div>
			<div><small>COMPLETED</small><strong>{completed}</strong></div>
			<div><small>ACTIVE</small><strong>{taskCount}</strong></div>
		</div>
		<div class="activity-context">
			<div><span>MODEL</span><strong title={modelName}>{modelName || 'Not selected'}</strong></div>
			{#if contextUsage}<div>
					<span>CONTEXT ESTIMATE</span><strong
						>{Number(contextUsage.estimated_tokens ?? contextUsage.tokens ?? 0).toLocaleString()} tokens</strong
					>
				</div>{/if}
			{#if Number(contextUsage?.threshold) > 0}<div
					class="context-track"
					aria-label="Context window usage"
				>
					<div
						style:width={`${Math.max(0, Math.min(100, Number(contextUsage?.percent ?? 0)))}%`}
					></div>
				</div>{/if}
		</div>
		<div class="activity-section-heading">
			<span>EXECUTION TIMELINE</span><span
				>{activeEvents.length ? activeEvents.length + ' in progress' : 'Recent activity'}</span
			>
		</div>
		{#if events.length}
			<ol class="activity-timeline">
				{#each displayed as item (item.id)}
					<li data-state={item.state}>
						<span class="timeline-node" aria-hidden="true">{icons[item.state]}</span>
						<details>
							<summary
								><span class="timeline-label">{item.title}</span><span class="timeline-status"
									>{labels[item.state]}</span
								></summary
							>
							<div class="timeline-detail">
								<span>{item.kind}</span>{#if item.detail}<p>{item.detail}</p>{/if}<button
									type="button"
									on:click={onJump}>View in conversation ↗</button
								>
							</div>
						</details>
					</li>
				{/each}
			</ol>
			{#if events.length > 9}<button
					type="button"
					class="expand-timeline"
					on:click={() => (expanded = !expanded)}
					>{expanded ? 'Show recent activity' : `Show all ${events.length} steps`}</button
				>{/if}
		{:else}<p class="activity-empty">
				Tool calls and response events will appear here as they happen.
			</p>{/if}
		<div class="activity-section-heading">
			<span>RESULTS & DELIVERABLES</span><span>{files.length + artifactCount}</span>
		</div>
		<div class="activity-results">
			{#each files as file}<button type="button" on:click={onJump}
					><span class="result-icon"
						>{file.type === 'image' ? 'IMG' : file.type === 'video' ? 'VID' : 'FILE'}</span
					><span><strong>{file.name}</strong><small>View in response</small></span><span>↗</span
					></button
				>{/each}
			{#if artifactCount && onArtifacts}<button type="button" on:click={onArtifacts}
					><span class="result-icon">CODE</span><span
						><strong>{artifactCount} artifact{artifactCount === 1 ? '' : 's'}</strong><small
							>Open workbench</small
						></span
					><span>↗</span></button
				>{/if}
			{#if sources}<button type="button" on:click={onJump}
					><span class="result-icon">REF</span><span
						><strong>{sources} source{sources === 1 ? '' : 's'}</strong><small>View citations</small
						></span
					><span>↗</span></button
				>{/if}
			{#if !files.length && !artifactCount && !sources}<p class="activity-empty">
					Generated files, code and citations appear here when available.
				</p>{/if}
		</div>
	</div>
	<footer>Recorded events · No simulated progress</footer>
</section>

<style>
	.zea-activity-panel {
		display: flex;
		flex-direction: column;
		height: 100%;
		min-height: 0;
		width: 100%;
		background: var(--zea-chrome);
		color: var(--app-fg);
		border-inline-start: 1px solid var(--zea-line);
		text-align: left;
	}
	header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 16px 15px 12px;
		border-bottom: 1px solid var(--zea-line);
	}
	.eyebrow {
		font:
			600 9px ui-monospace,
			monospace;
		letter-spacing: 0.1em;
		color: var(--zea-accent);
	}
	.eyebrow i {
		display: inline-block;
		width: 6px;
		height: 6px;
		background: var(--zea-accent);
		border-radius: 50%;
		box-shadow: 0 0 8px var(--zea-accent);
		margin-right: 4px;
	}
	h2 {
		font-size: 19px;
		font-weight: 650;
		letter-spacing: -0.035em;
		margin: 3px 0 0;
	}
	.panel-actions {
		display: flex;
		gap: 5px;
	}
	.panel-actions button {
		width: 28px;
		height: 28px;
		border: 1px solid var(--zea-line);
		border-radius: 7px;
		color: var(--zea-accent);
		font-size: 17px;
	}
	.panel-actions button:hover {
		background: var(--zea-glow);
	}
	.activity-content {
		flex: 1;
		min-height: 0;
		overflow: auto;
		padding: 11px 13px;
		scrollbar-width: thin;
	}
	.activity-visual {
		position: relative;
		overflow: hidden;
		background: radial-gradient(ellipse at center, #17334355, transparent 75%);
		border: 1px solid var(--zea-line);
		border-radius: 10px;
		min-height: 150px;
	}
	.activity-visual-label {
		position: absolute;
		bottom: 9px;
		left: 0;
		right: 0;
		text-align: center;
		font:
			600 10px ui-monospace,
			monospace;
		color: var(--zea-amber);
		pointer-events: none;
	}
	.activity-visual-label span {
		display: inline-block;
		width: 5px;
		height: 5px;
		border-radius: 50%;
		background: currentColor;
		margin-right: 5px;
		box-shadow: 0 0 7px currentColor;
	}
	.activity-metrics {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 5px;
		margin: 10px 0;
	}
	.activity-metrics div {
		min-width: 0;
		background: var(--zea-panel);
		border: 1px solid var(--zea-line);
		border-radius: 7px;
		padding: 8px 6px;
	}
	.activity-metrics small {
		display: block;
		font:
			8px ui-monospace,
			monospace;
		color: var(--zea-accent);
		line-height: 1.2;
	}
	.activity-metrics strong {
		font:
			600 20px ui-monospace,
			monospace;
		display: block;
		margin-top: 5px;
		color: var(--app-fg);
	}
	.activity-context {
		background: var(--zea-panel);
		border: 1px solid var(--zea-line);
		border-radius: 8px;
		padding: 8px;
		margin-bottom: 17px;
	}
	.activity-context > div:not(.context-track) {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 9px;
		margin: 4px 0;
		font-size: 10px;
	}
	.activity-context span {
		font:
			9px ui-monospace,
			monospace;
		color: var(--zea-accent);
		flex-shrink: 0;
	}
	.activity-context strong {
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		font-size: 10px;
		font-weight: 500;
	}
	.context-track {
		height: 4px;
		border-radius: 10px;
		background: var(--zea-line);
		overflow: hidden;
		margin-top: 9px;
	}
	.context-track div {
		height: 100%;
		background: linear-gradient(90deg, var(--zea-accent), var(--zea-amber));
		transition: width 0.25s;
	}
	.activity-section-heading {
		display: flex;
		justify-content: space-between;
		gap: 5px;
		align-items: center;
		margin: 14px 0 9px;
		color: var(--zea-accent);
		font:
			600 9px ui-monospace,
			monospace;
		letter-spacing: 0.055em;
	}
	.activity-section-heading span:last-child {
		font-weight: 400;
		letter-spacing: 0;
		opacity: 0.8;
	}
	.activity-timeline {
		margin: 0;
		padding: 0;
		list-style: none;
	}
	.activity-timeline li {
		position: relative;
		display: flex;
		gap: 9px;
		padding: 0 0 12px;
		align-items: flex-start;
	}
	.activity-timeline li:not(:last-child)::after {
		content: '';
		position: absolute;
		left: 9px;
		top: 19px;
		bottom: -1px;
		width: 1px;
		background: var(--zea-line);
	}
	.timeline-node {
		z-index: 1;
		width: 19px;
		height: 19px;
		border-radius: 50%;
		display: grid;
		place-items: center;
		background: var(--zea-chrome);
		border: 1px solid var(--zea-line);
		color: var(--zea-accent);
		font-size: 11px;
		flex-shrink: 0;
	}
	.activity-timeline li[data-state='done'] .timeline-node {
		color: #4ee0b1;
		border-color: #4ee0b14d;
	}
	.activity-timeline li[data-state='running'] .timeline-node {
		color: var(--zea-amber);
		border-color: var(--zea-amber);
		animation: activity-pulse 2s ease-in-out infinite;
	}
	.activity-timeline li[data-state='failed'] .timeline-node,
	.activity-timeline li[data-state='stopped'] .timeline-node {
		color: #ff8f80;
		border-color: #ff8f8055;
	}
	details {
		flex: 1;
		min-width: 0;
	}
	summary {
		display: flex;
		gap: 3px;
		flex-direction: column;
		cursor: pointer;
		list-style: none;
		min-width: 0;
	}
	summary::-webkit-details-marker {
		display: none;
	}
	.timeline-label {
		font-size: 12px;
		font-weight: 550;
		overflow-wrap: anywhere;
	}
	.timeline-status {
		font:
			9px ui-monospace,
			monospace;
		color: var(--zea-accent);
		opacity: 0.8;
	}
	.timeline-label::after {
		content: ' ›';
		color: var(--zea-accent);
	}
	.timeline-detail {
		padding: 6px 0;
		color: var(--app-fg);
		font-size: 11px;
		opacity: 0.84;
	}
	.timeline-detail span {
		font:
			9px ui-monospace,
			monospace;
		color: var(--zea-accent);
	}
	.timeline-detail p {
		margin: 4px 0;
	}
	.timeline-detail button,
	.expand-timeline {
		font-size: 10px;
		color: var(--zea-accent);
		text-decoration: underline;
		text-underline-offset: 2px;
	}
	.activity-results {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.activity-results button {
		display: flex;
		gap: 8px;
		align-items: center;
		padding: 8px;
		background: var(--zea-panel);
		border: 1px solid var(--zea-line);
		border-radius: 8px;
		text-align: left;
		min-width: 0;
	}
	.activity-results button:hover {
		border-color: var(--zea-accent);
	}
	.activity-results button > span:nth-child(2) {
		flex: 1;
		min-width: 0;
	}
	.activity-results strong,
	.activity-results small {
		display: block;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		font-size: 11px;
	}
	.activity-results small {
		font-size: 9px;
		opacity: 0.65;
		margin-top: 4px;
	}
	.result-icon {
		display: grid;
		place-items: center;
		width: 32px;
		height: 30px;
		background: var(--zea-glow);
		border-radius: 5px;
		font:
			8px ui-monospace,
			monospace;
		color: var(--zea-amber);
		flex-shrink: 0;
	}
	.activity-results button > span:last-child {
		color: var(--zea-accent);
	}
	.activity-empty {
		font-size: 11px;
		opacity: 0.65;
		line-height: 1.5;
		margin: 6px 0 12px;
	}
	footer {
		border-top: 1px solid var(--zea-line);
		padding: 8px 12px;
		font:
			9px ui-monospace,
			monospace;
		color: var(--zea-accent);
		opacity: 0.8;
	}
	.focus-voice {
		display: flex;
		justify-content: space-between;
		align-items: center;
		width: 100%;
		padding: 10px 13px;
		border: 1px solid var(--zea-line);
		border-radius: 8px;
		background: var(--zea-panel);
		color: var(--zea-accent);
		margin-top: 10px;
		font-size: 12px;
	}
	.focus-voice:hover {
		border-color: var(--zea-accent);
	}
	.focus {
		height: 100%;
		border: 0;
	}
	.focus .activity-content {
		max-width: 840px;
		width: 100%;
		margin: auto;
	}
	.focus .activity-visual {
		min-height: 240px;
	}
	@keyframes activity-pulse {
		50% {
			box-shadow: 0 0 8px var(--zea-amber);
		}
	}
	:global(html[data-zea-motion='off']) .timeline-node {
		animation: none !important;
	}
	@media (prefers-reduced-motion: reduce) {
		.timeline-node {
			animation: none !important;
		}
		.context-track div {
			transition: none;
		}
	}
</style>
