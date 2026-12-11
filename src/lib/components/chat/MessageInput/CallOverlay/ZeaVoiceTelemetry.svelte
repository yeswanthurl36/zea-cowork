<script lang="ts">
	export let input = 0;
	export let output = 0;
	export let userCaption = '';
	export let assistantCaption = '';
	export let speaking = false;
	export let muted = false;
	const bars = Array.from({ length: 25 }, (_, i) => i);
	$: level = Math.min(1, Math.max(0, speaking ? output : muted ? 0 : input) * 12);
</script>

<div class="zea-voice-telemetry">
	<div
		class="voice-meter"
		aria-label={speaking ? 'Assistant output level' : 'Microphone input level'}
	>
		<span>{speaking ? 'OUTPUT' : 'INPUT'}</span>
		<div class="voice-bars" aria-hidden="true">
			{#each bars as n}<i
					style:height={`${3 + Math.min(1, level * (0.4 + 0.6 * Math.sin((n + 1) * 0.61) ** 2)) * 24}px`}
				></i>{/each}
		</div>
		<span>{muted && !speaking ? 'MUTED' : `${Math.round(level * 100)}%`}</span>
	</div>
	{#if userCaption || assistantCaption}
		<div class="voice-captions" aria-label="Voice conversation captions">
			{#if userCaption}<div>
					<span>YOU</span>
					<p>{userCaption}</p>
				</div>{/if}
			{#if assistantCaption}<div>
					<span>ZEA</span>
					<p>{assistantCaption}</p>
				</div>{/if}
		</div>
	{/if}
</div>

<style>
	.zea-voice-telemetry {
		width: min(100%, 460px);
		padding: 0 10px;
		margin: auto;
		color: var(--app-fg);
	}
	.voice-meter {
		display: flex;
		gap: 10px;
		align-items: center;
		justify-content: space-between;
		padding: 7px 10px;
		border: 1px solid var(--zea-line);
		background: var(--zea-panel);
		font:
			10px ui-monospace,
			monospace;
		color: var(--zea-accent);
	}
	.voice-bars {
		height: 28px;
		display: flex;
		align-items: center;
		justify-content: center;
		gap: 3px;
		flex: 1;
		overflow: hidden;
	}
	.voice-bars i {
		width: 3px;
		background: var(--zea-accent);
		border-radius: 2px;
		box-shadow: 0 0 6px var(--zea-glow);
		transition: height 0.09s;
	}
	.voice-captions {
		margin-top: 6px;
		max-height: 105px;
		overflow: auto;
		text-align: left;
		font-size: 12px;
		border: 1px solid var(--zea-line);
		background: var(--zea-panel);
		padding: 7px 10px;
	}
	.voice-captions div {
		display: flex;
		gap: 8px;
		align-items: baseline;
		margin-bottom: 5px;
	}
	.voice-captions span {
		font:
			600 9px ui-monospace,
			monospace;
		color: var(--zea-amber);
		flex-shrink: 0;
	}
	.voice-captions p {
		margin: 0;
		overflow-wrap: anywhere;
		line-height: 1.35;
	}
	:global(html[data-zea-motion='off']) .voice-bars i {
		transition: none;
	}
	@media (prefers-reduced-motion: reduce) {
		.voice-bars i {
			transition: none;
		}
	}
</style>
