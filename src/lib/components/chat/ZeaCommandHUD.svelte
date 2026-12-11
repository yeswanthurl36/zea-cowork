<script lang="ts">
	import ZeaCore from '../home/ZeaCore.svelte';
	import type { HologramModule } from '../home/zeaCoreState';
	export let modelName = '';
	export let modelCount = 0;
	export let fileCount = 0;
	export let voice = false;
	export let temporary = false;
	export let onSelect: (value: { type: string; data: string }) => void = () => {};
	const workflows = [
		{
			icon: '01',
			title: 'Plan my day',
			detail: 'Priorities and next steps',
			prompt: 'Help me plan my workday, prioritize my tasks, and identify the next steps.'
		},
		{
			icon: '02',
			title: 'Draft a message',
			detail: 'Email and communication',
			prompt:
				'Help me draft a professional email. Ask me for the recipient, purpose, and key details.'
		},
		{
			icon: '03',
			title: 'Analyze a document',
			detail: 'Research and summaries',
			prompt: 'Help me analyze a document. Ask me to attach it and describe the outcome I need.'
		},
		{
			icon: '04',
			title: 'Build something',
			detail: 'Code, spreadsheets, artifacts',
			prompt: 'Help me build a useful work artifact. Ask what I need and which format I prefer.'
		}
	];
	$: holoModules = [
		{
			label: 'Model routing',
			value: modelName || 'Not selected',
			detail: `${modelCount} available models`
		},
		{
			label: 'Session',
			value: temporary ? 'Temporary' : 'Workspace',
			detail: temporary ? 'Chat history disabled' : 'Conversation history enabled'
		},
		{
			label: 'Input channel',
			value: voice ? 'Voice' : 'Text',
			detail: `${fileCount} attached file${fileCount === 1 ? '' : 's'}`
		},
		...workflows
			.slice(0, 3)
			.map((workflow) => ({
				label: 'Workflow',
				value: workflow.title,
				detail: workflow.detail,
				actionLabel: 'Start workflow',
				action: () => onSelect({ type: 'prompt', data: workflow.prompt })
			}))
	] satisfies HologramModule[];
</script>

<div class="zea-hud">
	<div class="hud-top">
		<span><i></i> ZEA INTELLIGENCE / COMMAND CONSOLE</span><span class="hud-mode"
			>{temporary ? 'TEMPORARY SESSION' : 'WORKSPACE SESSION'}</span
		>
	</div>
	<div class="hud-main">
		<aside class="hud-panel system-panel">
			<h3><span>01</span> SESSION TELEMETRY</h3>
			<div class="hud-reading">
				<small>MODEL ROUTING</small><strong class="model-name" title={modelName}
					>{modelName || 'Not selected'}</strong
				><span>{modelCount} available model{modelCount === 1 ? '' : 's'}</span>
			</div>
			<div class="hud-reading">
				<small>ACTIVE INPUT</small><strong>{voice ? 'Voice' : 'Text'}</strong><span
					>{fileCount} attached file{fileCount === 1 ? '' : 's'}</span
				>
			</div>
			<div class="hud-reading">
				<small>SESSION STATE</small><strong class="state-text"
					>{voice ? 'Voice active' : modelName ? 'Ready' : 'Select model'}</strong
				><span>{temporary ? 'Temporary chat' : 'Conversation history enabled'}</span>
			</div>
		</aside>
		<div class="hud-visual">
			<div class="hud-bracket top-left"></div>
			<div class="hud-bracket top-right"></div>
			<div class="hud-bracket bottom-left"></div>
			<div class="hud-bracket bottom-right"></div>
			<span class="hud-coord">INTELLIGENCE FIELD</span>
			<ZeaCore
				state={voice ? 'listening' : 'ready'}
				cinematic
				showRenderer
				expandable
				hologramModules={holoModules}
			/>
			<div class="hud-field-caption">
				<span class="status-light"></span>
				{voice ? 'VOICE CHANNEL' : modelName ? 'AWAITING INSTRUCTION' : 'MODEL SELECTION REQUIRED'}
			</div>
		</div>
		<aside class="hud-panel workflow-panel">
			<h3><span>02</span> WORKFLOW ACCESS</h3>
			{#each workflows as workflow}
				<button
					type="button"
					class="workflow"
					on:click={() => onSelect({ type: 'prompt', data: workflow.prompt })}
				>
					<span class="workflow-index">{workflow.icon}</span><span class="workflow-text"
						><strong>{workflow.title}</strong><small>{workflow.detail}</small></span
					><span class="workflow-arrow">↗</span>
				</button>
			{/each}
		</aside>
	</div>
	<div class="hud-footer">
		<span>OPERATOR INTERFACE</span><span>01 / INTELLIGENCE CORE</span><span>INPUT AWAITING</span>
	</div>
</div>

<style>
	.zea-hud {
		--hud-line: #4b8ba73b;
		--hud-bg: #09141e;
		--hud-cyan: #8cddef;
		--hud-amber: #ffbc6e;
		color: #d3e7ef;
		border: 1px solid var(--hud-line);
		background: linear-gradient(120deg, #10233070, #071019 40%, #10233048);
		position: relative;
		overflow: hidden;
		isolation: isolate;
		text-align: left;
		container-type: inline-size;
	}
	.zea-hud::before {
		content: '';
		position: absolute;
		inset: 0;
		pointer-events: none;
		z-index: -1;
		background-image:
			linear-gradient(#639bbc0b 1px, transparent 1px),
			linear-gradient(90deg, #639bbc0b 1px, transparent 1px);
		background-size: 28px 28px;
		mask-image: radial-gradient(ellipse at center, black 25%, transparent 85%);
	}
	.hud-top,
	.hud-footer {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 10px;
		padding: 9px 13px;
		border-bottom: 1px solid var(--hud-line);
		font:
			600 9px ui-monospace,
			monospace;
		letter-spacing: 0.13em;
		color: #8bb7c9;
	}
	.hud-top i,
	.status-light {
		display: inline-block;
		width: 6px;
		height: 6px;
		border-radius: 50%;
		background: #75dbec;
		box-shadow: 0 0 10px #75dbec;
		margin-right: 6px;
		vertical-align: middle;
	}
	.hud-mode {
		color: #e1ab6a;
		font-size: 9px;
		text-align: right;
	}
	.hud-main {
		display: grid;
		grid-template-columns: minmax(135px, 0.8fr) minmax(0, 1.8fr) minmax(170px, 1fr);
		align-items: stretch;
		gap: 12px;
		padding: 12px;
	}
	.hud-panel {
		display: flex;
		flex-direction: column;
		justify-content: center;
		min-width: 0;
		gap: 8px;
		padding: 8px;
	}
	h3 {
		font:
			600 10px ui-monospace,
			monospace;
		letter-spacing: 0.07em;
		color: #9bd6e8;
		margin: 0 0 4px;
	}
	h3 span {
		color: #e1ab6a;
		margin-right: 4px;
	}
	.hud-reading {
		padding: 8px 10px;
		border-left: 2px solid #72b6cd75;
		background: #10283555;
		min-width: 0;
	}
	.hud-reading small {
		display: block;
		font:
			600 9px ui-monospace,
			monospace;
		letter-spacing: 0.09em;
		color: #79a5b7;
	}
	.hud-reading strong {
		display: block;
		font:
			500 15px ui-monospace,
			monospace;
		line-height: 1.35;
		color: #e2eef2;
		margin: 5px 0;
		overflow-wrap: anywhere;
	}
	.hud-reading .model-name {
		font-size: 12px;
		display: -webkit-box;
		-webkit-line-clamp: 2;
		-webkit-box-orient: vertical;
		overflow: hidden;
	}
	.hud-reading span {
		font-size: 10px;
		color: #9ab4c0;
	}
	.hud-reading .state-text {
		color: #ffca8a;
	}
	.hud-visual {
		position: relative;
		overflow: hidden;
		min-width: 0;
		display: flex;
		align-items: center;
		justify-content: center;
		flex-direction: column;
		background: radial-gradient(ellipse, #0c30434d, transparent 72%);
	}
	.hud-coord,
	.hud-field-caption {
		font:
			600 9px ui-monospace,
			monospace;
		letter-spacing: 0.13em;
		color: #81b3c8;
		position: absolute;
		z-index: 2;
		text-align: center;
		pointer-events: none;
	}
	.hud-coord {
		top: 8px;
	}
	.hud-field-caption {
		bottom: 7px;
		color: #f3c48b;
	}
	.hud-bracket {
		position: absolute;
		width: 16px;
		height: 16px;
		border-color: #77bdd0a0;
		z-index: 3;
		pointer-events: none;
	}
	.top-left {
		top: 0;
		left: 0;
		border-top: 1px solid;
		border-left: 1px solid;
	}
	.top-right {
		top: 0;
		right: 0;
		border-top: 1px solid;
		border-right: 1px solid;
	}
	.bottom-left {
		bottom: 0;
		left: 0;
		border-bottom: 1px solid;
		border-left: 1px solid;
	}
	.bottom-right {
		bottom: 0;
		right: 0;
		border-bottom: 1px solid;
		border-right: 1px solid;
	}
	.workflow {
		display: flex;
		align-items: center;
		gap: 8px;
		text-align: left;
		min-width: 0;
		border: 1px solid #5289a33a;
		background: #1123309c;
		padding: 10px 8px;
		color: #dceef5;
		transition:
			background 0.2s,
			border-color 0.2s,
			box-shadow 0.2s;
	}
	.workflow:hover,
	.workflow:focus-visible {
		background: #173749;
		border-color: #75c4db;
		box-shadow: 0 0 14px #63bdd01a;
	}
	.workflow-index {
		font:
			600 10px ui-monospace,
			monospace;
		color: #e2aa70;
		align-self: flex-start;
		margin-top: 2px;
	}
	.workflow-text {
		display: flex;
		flex: 1;
		min-width: 0;
		flex-direction: column;
		gap: 3px;
	}
	.workflow-text strong {
		font-size: 12px;
		font-weight: 600;
	}
	.workflow-text small {
		font-size: 10px;
		color: #8baebf;
		line-height: 1.2;
	}
	.workflow-arrow {
		color: #79cbe0;
		font-size: 12px;
	}
	.hud-footer {
		border-bottom: 0;
		border-top: 1px solid var(--hud-line);
		font-size: 8px;
	}
	@container (max-width:780px) {
		.hud-main {
			grid-template-columns: 1fr 1fr;
			gap: 6px;
		}
		.hud-visual {
			grid-row: 1;
			grid-column: 1/-1;
		}
		.hud-panel {
			padding: 4px;
		}
		.hud-reading {
			padding: 6px 8px;
		}
		.hud-footer span:last-child {
			display: none;
		}
	}
	@container (max-width:460px) {
		.hud-main {
			grid-template-columns: 1fr;
		}
		.hud-visual {
			grid-column: 1;
		}
		.system-panel {
			display: grid;
			grid-template-columns: 1fr 1fr;
		}
		.system-panel h3 {
			grid-column: 1/-1;
		}
		.system-panel .hud-reading:first-of-type {
			grid-column: 1/-1;
		}
		.workflow-panel {
			display: grid;
			grid-template-columns: 1fr 1fr;
		}
		.workflow-panel h3 {
			grid-column: 1/-1;
		}
		.hud-top {
			font-size: 8px;
		}
		.hud-mode {
			display: none;
		}
		.hud-footer {
			letter-spacing: 0;
		}
	}
	@media (prefers-reduced-motion: reduce) {
		.workflow {
			transition: none;
		}
	}
</style>
