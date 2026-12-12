<script lang="ts">
	import Modal from '../common/Modal.svelte';
	import { theme as appTheme } from '$lib/stores';
	import { setTheme } from '$lib/utils/theme';
	import {
		zeaAccent,
		zeaAccents,
		zeaAppearanceOpen,
		zeaGlass,
		zeaGlassLevels,
		zeaPerformance,
		zeaPerformanceModes,
		zeaTheme,
		zeaThemeName,
		zeaThemes,
		resetZeaAppearance,
		setZeaAccent,
		setZeaGlass,
		setZeaPerformance,
		setZeaTheme,
		type ZeaAccent,
		type ZeaGlass,
		type ZeaPerformance,
		type ZeaTheme
	} from '$lib/stores/zeaCommand';

	// A tiny preview of each theme: [window, sidebar, accent].
	const PREVIEW: Record<ZeaTheme, [string, string, string]> = {
		macos: ['#f5f5f7', '#e4e4ea', '#007aff'],
		kali: ['#1d1f26', '#14161b', '#367bf0'],
		nothing: ['#000000', '#0d0d0d', '#ff2a1f']
	};
	const ACCENT_COLOUR: Record<ZeaAccent, string> = {
		blue: '#007aff',
		purple: '#a550a7',
		pink: '#f74f9e',
		red: '#ff5257',
		orange: '#f7821b',
		yellow: '#ffc600',
		green: '#62ba46',
		graphite: '#8c8c8c'
	};
	const GLASS_LABEL: Record<ZeaGlass, string> = {
		solid: 'Solid',
		subtle: 'Subtle',
		standard: 'Standard',
		vivid: 'Vivid'
	};
	const PERFORMANCE_LABEL: Record<ZeaPerformance, string> = { off: 'Off', auto: 'Auto', on: 'On' };
	const MODES = [
		['system', 'System'],
		['light', 'Light'],
		['dark', 'Dark']
	] as const;

	$: isMac = $zeaTheme === 'macos';
	let motionOn = true;
	$: if ($zeaAppearanceOpen)
		motionOn = document.documentElement.dataset.zeaMotion !== 'off' || $zeaPerformance === 'on';
	function toggleMotion(on: boolean) {
		motionOn = on;
		document.documentElement.dataset.zeaMotion = on ? 'on' : 'off';
		try {
			localStorage.setItem('zeaMotion', on ? 'on' : 'off');
		} catch {}
	}
</script>

<Modal bind:show={$zeaAppearanceOpen} size="md" ariaLabel="Appearance">
	<div class="appearance">
		<header>
			<div>
				<h2>Appearance</h2>
				<p>Changes apply at once and stay on this device.</p>
			</div>
			<button
				type="button"
				class="close"
				aria-label="Close appearance"
				on:click={() => zeaAppearanceOpen.set(false)}>×</button
			>
		</header>

		<section aria-labelledby="ap-theme">
			<h3 id="ap-theme">Theme</h3>
			<div class="themes" role="radiogroup" aria-labelledby="ap-theme">
				{#each zeaThemes as item}
					<button
						type="button"
						role="radio"
						aria-checked={$zeaTheme === item}
						class="theme"
						class:on={$zeaTheme === item}
						on:click={() => {
							setZeaTheme(item);
							if (item === 'kali' && $appTheme !== 'dark') setTheme('dark');
						}}
					>
						<span class="swatch" style:background={PREVIEW[item][0]}>
							<i style:background={PREVIEW[item][1]}></i>
							<b style:background={PREVIEW[item][2]}></b>
						</span>
						<span>{zeaThemeName(item)}</span>
					</button>
				{/each}
			</div>
		</section>

		<section aria-labelledby="ap-mode">
			<h3 id="ap-mode">Mode</h3>
			<div class="segmented" role="radiogroup" aria-labelledby="ap-mode">
				{#each MODES.filter(([value]) => isMac || value === 'dark') as [value, label]}
					<button
						type="button"
						role="radio"
						aria-checked={$appTheme === value}
						class:on={$appTheme === value}
						on:click={() => setTheme(value)}>{label}</button
					>
				{/each}
			</div>
		</section>

		<section aria-labelledby="ap-accent" class:disabled={!isMac}>
			<h3 id="ap-accent">
				Accent colour {#if !isMac}<small>macOS theme only</small>{/if}
			</h3>
			<div class="accents" role="radiogroup" aria-labelledby="ap-accent">
				{#each zeaAccents as item}
					<button
						type="button"
						role="radio"
						aria-checked={$zeaAccent === item}
						aria-label={item}
						title={item[0].toUpperCase() + item.slice(1)}
						disabled={!isMac}
						class="dot"
						class:on={$zeaAccent === item}
						style:background={ACCENT_COLOUR[item]}
						on:click={() => setZeaAccent(item)}
					></button>
				{/each}
			</div>
		</section>

		<section aria-labelledby="ap-glass" class:disabled={!isMac}>
			<h3 id="ap-glass">
				Glass {#if !isMac}<small>macOS theme only</small>{/if}
			</h3>
			<div class="segmented" role="radiogroup" aria-labelledby="ap-glass">
				{#each zeaGlassLevels as level}
					<button
						type="button"
						role="radio"
						aria-checked={$zeaGlass === level}
						class:on={$zeaGlass === level}
						disabled={!isMac}
						on:click={() => setZeaGlass(level)}>{GLASS_LABEL[level]}</button
					>
				{/each}
			</div>
		</section>

		<section aria-labelledby="ap-motion">
			<h3 id="ap-motion">Motion</h3>
			<div class="segmented" role="radiogroup" aria-labelledby="ap-motion">
				<button
					type="button"
					role="radio"
					aria-checked={motionOn}
					class:on={motionOn}
					on:click={() => toggleMotion(true)}>On</button
				>
				<button
					type="button"
					role="radio"
					aria-checked={!motionOn}
					class:on={!motionOn}
					on:click={() => toggleMotion(false)}>Off</button
				>
			</div>
		</section>

		<section aria-labelledby="ap-perf">
			<h3 id="ap-perf">Performance mode</h3>
			<div class="segmented" role="radiogroup" aria-labelledby="ap-perf">
				{#each zeaPerformanceModes as mode}
					<button
						type="button"
						role="radio"
						aria-checked={$zeaPerformance === mode}
						class:on={$zeaPerformance === mode}
						on:click={() => setZeaPerformance(mode)}>{PERFORMANCE_LABEL[mode]}</button
					>
				{/each}
			</div>
			<p class="note">
				Turns off blur and animation for a faster interface. Auto does this on devices with 4 or
				fewer processor cores or 4 GB of memory or less.
			</p>
		</section>

		<footer>
			<button type="button" class="reset" on:click={resetZeaAppearance}>Reset to defaults</button>
			<button type="button" class="done" on:click={() => zeaAppearanceOpen.set(false)}>Done</button>
		</footer>
	</div>
</Modal>

<style>
	.appearance {
		padding: 20px 22px 18px;
		color: var(--app-fg, inherit);
		max-height: 85dvh;
		overflow: auto;
	}
	header {
		display: flex;
		justify-content: space-between;
		gap: 12px;
		margin-bottom: 6px;
	}
	h2 {
		font-size: 19px;
		font-weight: 650;
		letter-spacing: -0.02em;
	}
	header p,
	.note,
	small {
		font-size: 12px;
		color: var(--mac-secondary, color-mix(in srgb, currentColor 62%, transparent));
	}
	h3 {
		margin: 18px 0 8px;
		font-size: 12.5px;
		font-weight: 600;
	}
	h3 small {
		margin-left: 6px;
		font-weight: 400;
	}
	.close {
		width: 28px;
		height: 28px;
		border-radius: 50%;
		font-size: 18px;
		line-height: 1;
		background: var(--mac-fill, rgba(120, 120, 128, 0.14));
	}
	.themes {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(104px, 1fr));
		gap: 10px;
	}
	.theme {
		display: flex;
		flex-direction: column;
		gap: 7px;
		padding: 8px;
		border-radius: 12px;
		font-size: 12px;
		text-align: center;
		background: var(--mac-fill, rgba(120, 120, 128, 0.12));
		box-shadow: 0 0 0 1px transparent;
		transition: box-shadow 0.15s;
	}
	.theme.on {
		box-shadow: 0 0 0 2px var(--zea-accent, #007aff);
	}
	.swatch {
		position: relative;
		display: block;
		height: 54px;
		border-radius: 8px;
		overflow: hidden;
		box-shadow: 0 0 0 0.5px rgba(0, 0, 0, 0.25);
	}
	.swatch i {
		position: absolute;
		inset: 0 auto 0 0;
		width: 30%;
	}
	.swatch b {
		position: absolute;
		right: 10px;
		bottom: 10px;
		width: 34%;
		height: 9px;
		border-radius: 5px;
	}
	.segmented {
		display: inline-flex;
		padding: 2px;
		gap: 2px;
		border-radius: 9px;
		background: var(--mac-fill, rgba(120, 120, 128, 0.14));
	}
	.segmented button {
		min-width: 64px;
		padding: 5px 13px;
		border-radius: 7px;
		font-size: 12.5px;
	}
	.segmented button.on {
		background: var(--zea-panel, #fff);
		box-shadow:
			0 0 0 0.5px var(--zea-line, rgba(0, 0, 0, 0.12)),
			0 1px 3px rgba(0, 0, 0, 0.14);
		font-weight: 600;
	}
	.accents {
		display: flex;
		gap: 10px;
		flex-wrap: wrap;
	}
	.dot {
		width: 24px;
		height: 24px;
		border-radius: 50%;
		box-shadow: inset 0 0 0 0.5px rgba(0, 0, 0, 0.3);
		transition: transform 0.15s;
	}
	.dot:hover:not(:disabled) {
		transform: scale(1.12);
	}
	.dot.on {
		box-shadow:
			0 0 0 2px var(--zea-panel, #fff),
			0 0 0 4px var(--zea-accent, #007aff);
	}
	section.disabled {
		opacity: 0.5;
	}
	.note {
		margin-top: 8px;
		max-width: 52ch;
		line-height: 1.45;
	}
	footer {
		display: flex;
		justify-content: space-between;
		margin-top: 22px;
		padding-top: 14px;
		border-top: 1px solid var(--zea-line, rgba(0, 0, 0, 0.1));
	}
	.reset {
		font-size: 12.5px;
		color: var(--zea-accent, #007aff);
	}
	.done {
		padding: 6px 18px;
		border-radius: 8px;
		font-size: 13px;
		font-weight: 600;
		color: var(--mac-on-accent, #fff);
		background: var(--zea-accent, #007aff);
	}
	:is(button):focus-visible {
		outline: 2px solid var(--zea-accent, #007aff);
		outline-offset: 2px;
	}
</style>
