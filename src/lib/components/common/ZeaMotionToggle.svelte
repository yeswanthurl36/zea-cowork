<script lang="ts">
	import { onMount } from 'svelte';
	import {
		zeaCommandMode,
		zeaPaletteOpen,
		zeaTheme,
		setZeaTheme,
		zeaThemes,
		zeaThemeName,
		zeaAppearanceOpen,
		type ZeaTheme
	} from '$lib/stores/zeaCommand';
	import { graphicsPreference, type GraphicsMode } from '../home/zeaCoreState';
	let consoleCollapsed = false;
	function toggleConsole() {
		consoleCollapsed = !consoleCollapsed;
		try {
			localStorage.setItem('zeaOperatorConsoleCollapsed', String(consoleCollapsed));
		} catch {}
	}
	let paused = false;
	let intensity = 'full';
	function setIntensity() {
		document.documentElement.dataset.zeaIntensity = intensity;
		try {
			localStorage.setItem('zeaIntensity', intensity);
		} catch {}
	}
	let graphics: GraphicsMode = 'auto';
	function chooseGraphics() {
		document.documentElement.dataset.zeaGraphics = graphics;
		try {
			localStorage.setItem('zeaGraphics', graphics);
		} catch {}
	}
	onMount(() => {
		try {
			consoleCollapsed = localStorage.getItem('zeaOperatorConsoleCollapsed') === 'true';
		} catch {}
		intensity = document.documentElement.dataset.zeaIntensity === 'subtle' ? 'subtle' : 'full';
		paused = document.documentElement.dataset.zeaMotion === 'off';
		graphics = graphicsPreference(document.documentElement.dataset.zeaGraphics);
	});
	function toggle() {
		paused = !paused;
		document.documentElement.dataset.zeaMotion = paused ? 'off' : 'on';
		try {
			localStorage.setItem('zeaMotion', paused ? 'off' : 'on');
		} catch {}
	}
</script>

<button
	type="button"
	class="zea-console-header"
	aria-expanded={!consoleCollapsed}
	aria-controls="zea-console-controls"
	aria-label={consoleCollapsed ? 'Expand Operator Console' : 'Minimize Operator Console'}
	on:click={toggleConsole}
>
	<span class="zea-console-title"><span class="zea-status-dot"></span> OPERATOR CONSOLE</span><span
		class="zea-console-chevron"
		aria-hidden="true">{consoleCollapsed ? '+' : '−'}</span
	>
</button>
<div id="zea-console-controls" class="zea-console-controls" hidden={consoleCollapsed}>
	<button
		type="button"
		class="zea-motion-toggle"
		aria-label={paused ? 'Resume interface motion' : 'Pause interface motion'}
		aria-pressed={paused}
		title={paused ? 'Resume interface motion' : 'Pause interface motion'}
		on:click={toggle}
	>
		<span class="zea-motion-icon" aria-hidden="true"><span></span></span>
		<span class="zea-motion-label">{paused ? 'Motion off' : 'Motion on'}</span>
	</button>
	<button
		type="button"
		class="zea-command-mode-toggle"
		aria-pressed={$zeaCommandMode}
		on:click={() => zeaCommandMode.update((v) => !v)}
		title="Switch between immersive command mode and the standard workspace"
		>{$zeaCommandMode ? 'Command mode' : 'Standard mode'}</button
	>
	{#if $zeaCommandMode}<button
			type="button"
			class="zea-command-mode-toggle"
			on:click={() => zeaPaletteOpen.set(true)}>Commands</button
		>{/if}
	<button type="button" class="zea-command-mode-toggle" on:click={() => zeaAppearanceOpen.set(true)}
		>Appearance…</button
	>
	<label class="zea-graphics-label"
		><span>Theme</span><select
			aria-label="Cinematic theme"
			value={$zeaTheme}
			on:change={(event) => setZeaTheme(event.currentTarget.value as ZeaTheme)}
			>{#each zeaThemes as theme}<option value={theme}>{zeaThemeName(theme)}</option>{/each}</select
		></label
	>
	<label class="zea-graphics-label"
		><span>Effects</span><select
			aria-label="Animation intensity"
			bind:value={intensity}
			on:change={setIntensity}
			><option value="full">Full</option><option value="subtle">Subtle</option></select
		></label
	>
	<label class="zea-graphics-label"
		><span>Graphics</span><select
			bind:value={graphics}
			on:change={chooseGraphics}
			aria-label="AI visualization graphics mode"
			title="Graphics mode controls rendering on this browser, not model inference"
			><option value="auto">Auto</option><option value="quality">High quality</option><option
				value="cpu">CPU / low power</option
			></select
		></label
	>
</div>

<style>
	.zea-console-header {
		width: 100%;
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 6px;
		padding: 5px 2px;
		cursor: pointer;
		color: var(--zea-accent);
		text-align: left;
	}
	.zea-console-title {
		font:
			600 9px ui-monospace,
			monospace;
		letter-spacing: 0.06em;
	}
	.zea-console-chevron {
		width: 22px;
		height: 22px;
		display: grid;
		place-items: center;
		border: 1px solid var(--zea-line);
		border-radius: 4px;
		font-size: 17px;
		line-height: 1;
		flex-shrink: 0;
	}
	.zea-console-header:hover .zea-console-chevron {
		border-color: var(--zea-accent);
		background: var(--zea-glow);
	}
	.zea-console-header:focus-visible {
		outline: 2px solid var(--zea-accent);
		outline-offset: 2px;
	}
	.zea-console-controls:not([hidden]) {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: 5px;
		justify-content: space-between;
		width: 100%;
		padding-top: 4px;
		border-top: 1px solid var(--zea-line);
	}
	.zea-console-controls[hidden] {
		display: none;
	}
	.zea-command-mode-toggle {
		font-size: 10px;
		padding: 5px 7px;
		border-radius: 4px;
		border: 1px solid var(--zea-line);
		color: var(--zea-accent);
	}
	.zea-command-mode-toggle[aria-pressed='true'] {
		background: var(--zea-glow);
		border-color: var(--zea-accent);
	}
	.zea-command-mode-toggle:hover {
		background: var(--zea-glow);
	}
	.zea-graphics-label {
		display: flex;
		align-items: center;
		gap: 5px;
		font-size: 10px;
		color: var(--zea-accent);
		max-width: 100%;
	}
	.zea-graphics-label select {
		max-width: 100%;
		background: var(--zea-panel);
		border: 1px solid var(--zea-line);
		border-radius: 3px;
		padding: 4px;
		color: var(--app-fg);
		font-size: 10px;
	}
	.zea-motion-toggle {
		display: flex;
		align-items: center;
		justify-content: center;
		gap: 7px;
		min-height: 28px;
		padding: 4px 8px;
		border-radius: 8px;
		font-size: 10px;
		color: var(--color-base-500);
	}
	:global(.dark) .zea-motion-toggle {
		color: var(--color-base-400);
	}
	.zea-motion-toggle:hover {
		background: color-mix(in oklab, currentColor 10%, transparent);
	}
	.zea-motion-icon {
		width: 13px;
		height: 13px;
		border: 1px solid #bb813d;
		border-radius: 50%;
		display: grid;
		place-items: center;
	}
	.zea-motion-icon span {
		width: 5px;
		height: 5px;
		border-radius: 50%;
		background: #d69a4a;
		box-shadow: 0 0 7px #d69a4a;
	}
	[aria-pressed='true'] .zea-motion-icon span {
		background: #8b8b8b;
		box-shadow: none;
	}
	:global(#sidebar:not(:has(#sidebar-webui-name))) .zea-motion-label {
		display: none;
	}
</style>
