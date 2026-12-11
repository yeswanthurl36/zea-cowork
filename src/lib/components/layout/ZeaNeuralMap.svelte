<script lang="ts">
	import { zeaTelemetry, zeaMapEvents, zeaMapOpen } from '$lib/stores/zeaCommand';
	import { models } from '$lib/stores';
	import Modal from '../common/Modal.svelte';
	import { coreStateLabel } from '../home/zeaCoreState';
	export let openActivity: () => void;
	export let openArtifacts: () => void;
	export let openWorkspace: () => void;
	export let openFiles: () => void;
	type Node = {
		id: string;
		title: string;
		detail: string;
		state: string;
		action?: () => void;
		x: number;
		y: number;
	};
	let selected = 'core',
		zoom = 1,
		rotation = 0;
	$: events = $zeaMapEvents.filter((e) => e.kind !== 'Conversation').slice(-12);
	$: items = [
		{
			id: 'model',
			title: 'Model',
			detail: $zeaTelemetry.model || 'No model selected',
			state: 'ready',
			action: openWorkspace
		},
		{
			id: 'knowledge',
			title: 'Knowledge',
			detail: 'Open permitted knowledge and tools',
			state: 'ready',
			action: openWorkspace
		},
		{
			id: 'tasks',
			title: 'Active tasks',
			detail: String($zeaTelemetry.taskCount),
			state: $zeaTelemetry.taskCount ? 'running' : 'ready',
			action: $zeaTelemetry.hasConversation ? openActivity : undefined
		},
		{
			id: 'artifacts',
			title: 'Artifacts',
			detail: String($zeaTelemetry.artifactCount),
			state: 'ready',
			action: $zeaTelemetry.artifactCount ? openArtifacts : openFiles
		},
		...events.map((e) => ({
			id: e.id,
			title: e.title,
			detail: e.detail || e.kind,
			state: e.state,
			action: openActivity
		}))
	];
	$: nodes = items.map((n, i): Node => {
		const angle = (i / items.length) * Math.PI * 2 - Math.PI / 2 + (rotation * Math.PI) / 180;
		return { ...n, x: 50 + 36 * Math.cos(angle), y: 50 + 35 * Math.sin(angle) };
	});
	$: active = nodes.find((n) => n.id === selected);
</script>

{#if $zeaMapOpen}
	<Modal
		bind:show={$zeaMapOpen}
		size="full"
		ariaLabel="Neural intelligence map"
		className="h-[calc(100dvh-2rem)] overflow-hidden"
	>
		<section class="neural-map">
			<header>
				<div>
					<small>ZEA / INTELLIGENCE NETWORK</small>
					<h2>Neural intelligence map</h2>
					<p>Live conversation activity · {$models?.length ?? 0} available models</p>
				</div>
				<button on:click={() => zeaMapOpen.set(false)}>Close ×</button>
			</header>
			<div class="map-controls">
				<label>Zoom <input type="range" min=".75" max="1.5" step=".05" bind:value={zoom} /></label
				><label>Rotation <input type="range" min="-180" max="180" bind:value={rotation} /></label
				><button
					on:click={() => {
						zoom = 1;
						rotation = 0;
						selected = 'core';
					}}>Reset view</button
				>
			</div>
			<div class="map-body">
				<div class="map-viewport">
					<div class="map-field" style:transform={'scale(' + zoom + ')'}>
						<svg class="links" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"
							>{#each nodes as node (node.id)}<line
									x1="50"
									y1="50"
									x2={node.x}
									y2={node.y}
									class:flowing={node.state === 'running'}
									class:failed={node.state === 'failed'}
								/>{/each}</svg
						>
						<button
							class="core-node"
							class:chosen={selected === 'core'}
							on:click={() => (selected = 'core')}>Z<span>CORE</span></button
						>
						{#each nodes as node (node.id)}<button
								class="map-node"
								class:chosen={selected === node.id}
								data-state={node.state}
								style:left={node.x + '%'}
								style:top={node.y + '%'}
								title={node.title}
								on:click={() => (selected = node.id)}><i></i><span>{node.title}</span></button
							>{/each}
					</div>
				</div>
				<aside>
					<small>NODE INSPECTOR</small>
					<h3>{active?.title ?? 'Zea core'}</h3>
					<p>{active?.detail ?? coreStateLabel[$zeaTelemetry.state]}</p>
					<span class="node-status">{active?.state ?? $zeaTelemetry.state}</span>
					{#if active?.action}<button
							on:click={() => {
								zeaMapOpen.set(false);
								active?.action?.();
							}}>Open related workspace ↗</button
						>{/if}
					<hr />
					<small>RECENT EXECUTION</small>
					{#each events as event (event.id)}<button
							class="event-row"
							on:click={() => (selected = event.id)}
							><span>{event.title}</span><small>{event.state}</small></button
						>{:else}<p>No tool activity recorded in this conversation.</p>{/each}
				</aside>
			</div>
			<footer>
				Map shows recorded activity and navigation nodes, not internal model reasoning. Up to 12
				recent tool events.
			</footer>
		</section>
	</Modal>
{/if}

<style>
	.neural-map {
		display: flex;
		flex-direction: column;
		height: 100%;
		min-height: 0;
		color: var(--app-fg);
		background: var(--app-bg);
		border: 1px solid var(--zea-line);
		border-radius: 12px;
		overflow: hidden;
	}
	header,
	.map-controls,
	footer {
		display: flex;
		justify-content: space-between;
		align-items: center;
		gap: 12px;
		padding: 16px 22px;
		border-bottom: 1px solid var(--zea-line);
		background: var(--zea-chrome);
	}
	h2 {
		font-size: 24px;
		font-weight: 650;
	}
	small,
	footer {
		font:
			10px ui-monospace,
			monospace;
		color: var(--zea-accent);
		letter-spacing: 0.05em;
	}
	p {
		font-size: 12px;
		margin: 8px 0;
		overflow-wrap: anywhere;
	}
	button {
		border: 1px solid var(--zea-line);
		border-radius: 7px;
		padding: 7px 10px;
		color: var(--zea-accent);
		background: var(--zea-panel);
	}
	button:hover,
	.chosen {
		border-color: var(--zea-accent);
		box-shadow: 0 0 14px var(--zea-glow);
	}
	.map-controls {
		justify-content: flex-start;
		padding: 8px 22px;
		flex-wrap: wrap;
	}
	.map-controls label {
		display: flex;
		align-items: center;
		gap: 8px;
		font-size: 12px;
	}
	.map-body {
		display: flex;
		flex: 1;
		min-height: 0;
		overflow: hidden;
	}
	.map-viewport {
		flex: 1;
		min-width: 0;
		display: grid;
		place-items: center;
		overflow: auto;
		background:
			radial-gradient(ellipse, var(--zea-glow), transparent 70%),
			repeating-linear-gradient(0deg, transparent 0 47px, var(--zea-line) 48px 49px),
			repeating-linear-gradient(90deg, transparent 0 47px, var(--zea-line) 48px 49px);
	}
	.map-field {
		position: relative;
		width: min(100%, 820px);
		height: 100%;
		min-height: 340px;
		max-height: 720px;
	}
	.links {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
		pointer-events: none;
	}
	.links line {
		stroke: var(--zea-accent);
		stroke-width: 0.3;
		opacity: 0.4;
		vector-effect: non-scaling-stroke;
		stroke-width: 1.4px;
	}
	.links .flowing {
		stroke: var(--zea-amber);
		stroke-dasharray: 5 9;
		opacity: 1;
		animation: flow 1.4s linear infinite;
	}
	.links .failed {
		stroke: #ef7777;
	}
	.core-node,
	.map-node {
		position: absolute;
		transform: translate(-50%, -50%);
	}
	.core-node {
		left: 50%;
		top: 50%;
		width: 86px;
		height: 86px;
		border-radius: 50%;
		font-size: 34px;
		color: var(--zea-amber);
		border-color: var(--zea-amber);
		display: grid;
		place-content: center;
		text-align: center;
		box-shadow: 0 0 30px var(--zea-glow);
	}
	.core-node span {
		font: 10px monospace;
	}
	.map-node {
		width: clamp(68px, 10vw, 132px);
		display: flex;
		gap: 5px;
		align-items: center;
		font-size: 11px;
		text-align: left;
	}
	.map-node span {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.map-node i {
		width: 6px;
		height: 6px;
		background: var(--zea-accent);
		border-radius: 50%;
		flex-shrink: 0;
	}
	.map-node[data-state='running'] i {
		background: var(--zea-amber);
	}
	.map-node[data-state='failed'] i {
		background: #ef7777;
	}
	aside {
		width: min(300px, 32%);
		padding: 16px;
		overflow: auto;
		border-left: 1px solid var(--zea-line);
		background: var(--zea-panel);
	}
	h3 {
		font-size: 18px;
		margin-top: 10px;
	}
	.node-status {
		display: block;
		color: var(--zea-amber);
		font: 12px monospace;
		margin-bottom: 14px;
	}
	hr {
		border-color: var(--zea-line);
		margin: 18px 0;
	}
	.event-row {
		width: 100%;
		display: flex;
		gap: 8px;
		justify-content: space-between;
		text-align: left;
		margin: 5px 0;
		font-size: 11px;
	}
	footer {
		border-top: 1px solid var(--zea-line);
		border-bottom: 0;
		padding: 10px 20px;
		line-height: 1.4;
	}
	@keyframes flow {
		to {
			stroke-dashoffset: -28;
		}
	}
	:global(html[data-zea-motion='off']) .flowing,
	:global(html[data-zea-theme='minimal']) .flowing {
		animation: none;
	}
	@media (prefers-reduced-motion: reduce) {
		.flowing {
			animation: none;
		}
	}
	@media (max-width: 650px) {
		.map-body {
			flex-direction: column;
		}
		.map-viewport {
			min-height: 230px;
		}
		.map-field {
			min-width: 430px;
			min-height: 330px;
		}
		aside {
			width: 100%;
			max-height: 33%;
			border-left: 0;
			border-top: 1px solid var(--zea-line);
		}
		header {
			padding: 12px;
		}
		h2 {
			font-size: 18px;
		}
	}
</style>
