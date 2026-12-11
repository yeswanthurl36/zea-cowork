<script lang="ts">
	import { onMount, tick } from 'svelte';
	import ZeaCoreCPU from './ZeaCoreCPU.svelte';
	import type { CoreState, GraphicsMode, HologramModule } from './zeaCoreState';
	import { graphicsPreference, stateSpeed, coreStateLabel } from './zeaCoreState';
	import type { CoreRenderer } from './zeaCoreRenderer';

	export let state: CoreState = 'ready';
	export let active = true;
	export let paused = false;
	export let compact = false;
	export let cinematic = false;
	export let level = 0;
	export let showRenderer = false;
	export let mini = false;
	export let expandable = false;
	export let immersive = false;
	export let spread = 0;
	export let hologramModules: HologramModule[] = [];
	let splitCore = true;
	$: displayModules = hologramModules.length
		? hologramModules
		: [{ label: 'Assistant', value: coreStateLabel[state], detail: 'Current session state' }];
	$: leftModules = displayModules.slice(0, Math.ceil(displayModules.length / 2));
	$: rightModules = displayModules.slice(Math.ceil(displayModules.length / 2));
	function toggleSplit() {
		if (!closing) splitCore = !splitCore;
	}
	async function runModule(module: HologramModule) {
		if (!module.action) return;
		dialog?.close();
		finishClose();
		await tick();
		module.action();
	}
	let spreadValue = 0;
	let expanded = false,
		closing = false,
		dialog: HTMLDialogElement;
	let originX = 0,
		originY = 0,
		originScale = 0.3;
	let closeTimer: ReturnType<typeof setTimeout> | undefined;
	async function expandCore() {
		if (!expandable || expanded || !active || !stage) return;
		const r = stage.getBoundingClientRect();
		originX = r.left + r.width / 2 - innerWidth / 2;
		originY = r.top + r.height / 2 - innerHeight / 2;
		originScale = Math.max(
			0.12,
			Math.min(
				0.9,
				Math.min(r.width, r.height) / Math.max(160, Math.min(innerWidth, innerHeight - 140))
			)
		);
		closing = false;
		splitCore = true;
		expanded = true;
		await tick();
		try {
			if (expanded && !dialog.open) dialog.showModal();
		} catch {
			expanded = false;
		}
	}
	function finishClose() {
		if (closeTimer) clearTimeout(closeTimer);
		closeTimer = undefined;
		expanded = false;
		closing = false;
	}
	function collapseCore() {
		if (!expanded || closing) return;
		closing = true;
		if (globalPaused || reduced) {
			dialog?.close();
			finishClose();
			return;
		}
		closeTimer = setTimeout(() => {
			dialog?.close();
			finishClose();
		}, 270);
	}

	let stage: HTMLDivElement, gpuCanvas: HTMLCanvasElement;
	let mode: GraphicsMode = 'auto',
		renderer: CoreRenderer | null = null,
		kind: 'cpu' | 'webgl' = 'cpu';
	let visible = false,
		reduced = false,
		globalPaused = false,
		mounted = false,
		pageVisible = true,
		failed = false;
	let frame = 0,
		last = 0,
		elapsed = 0,
		angle = 0;
	let width = 1,
		height = 1,
		ratio = 1,
		pointerX = 0,
		pointerY = 0;
	let generation = 0,
		initializing = false,
		surfaceKey = 0;
	let ro: ResizeObserver;
	let fps = 40,
		slowFrames = 0;
	function stop() {
		if (frame) cancelAnimationFrame(frame);
		frame = 0;
		last = 0;
	}
	function release() {
		generation++;
		initializing = false;
		stop();
		const old = renderer;
		renderer = null;
		kind = 'cpu';
		if (old) {
			surfaceKey++;
			old.dispose();
		}
	}
	function draw() {
		try {
			renderer?.draw({ elapsed, angle, state, level, pointerX, pointerY, spread: spreadValue });
		} catch {
			failed = true;
			release();
		}
	}
	function resize() {
		if (!stage || !mounted) return;
		width = Math.max(1, stage.clientWidth);
		height = Math.max(1, stage.clientHeight);
		ratio = Math.min(devicePixelRatio || 1, mode === 'quality' ? 1.65 : 1.15);
		renderer?.resize(width, height, ratio);
		draw();
	}
	function animate(time: number) {
		frame = 0;
		if (!renderer || !active || !visible || !pageVisible || paused || globalPaused || reduced)
			return;
		const delta = last ? time - last : 1000 / fps;
		if (last && delta < 1000 / fps - 2) {
			frame = requestAnimationFrame(animate);
			return;
		}
		last = time;
		const dt = Math.min(delta, 80) / 1000;
		elapsed += dt;
		angle += dt * stateSpeed(state);
		spreadValue += (spread - spreadValue) * (1 - Math.exp(-dt * 5.6));
		const started = performance.now();
		draw();
		const took = performance.now() - started;
		// Lower the frame budget on slow office PCs; retain full visual geometry and never block chat.
		if (!renderer) return;
		if (mode === 'auto' && (took > 17 || delta > 65)) {
			slowFrames++;
			if (slowFrames > 8) {
				fps = 24;
				ratio = Math.min(ratio, 1);
				renderer.resize(width, height, ratio);
				slowFrames = 0;
			}
		} else slowFrames = Math.max(0, slowFrames - 1);
		frame = requestAnimationFrame(animate);
	}
	function sync() {
		stop();
		if (!renderer) return;
		if (paused || globalPaused || reduced) spreadValue = spread;
		draw();
		if (renderer && active && visible && pageVisible && !paused && !globalPaused && !reduced)
			frame = requestAnimationFrame(animate);
	}
	async function initialize(preference: GraphicsMode) {
		if (initializing || renderer || failed || !mounted) return;
		const token = ++generation;
		initializing = true;
		try {
			await tick();
			const { createCoreRenderer } = await import('./zeaCoreRenderer');
			if (token !== generation || !mounted || !gpuCanvas) return;
			const instance = createCoreRenderer(gpuCanvas, preference === 'quality');
			if (token !== generation || !mounted) {
				instance.dispose();
				return;
			}
			renderer = instance;
			kind = 'webgl';
			fps = preference === 'quality' ? 60 : 40;
			slowFrames = 0;
			resize();
			sync();
		} catch {
			if (token === generation) {
				failed = true;
				release();
				surfaceKey++;
			}
		} finally {
			if (token === generation) initializing = false;
		}
	}
	function reconcile(allow: boolean, preference: GraphicsMode) {
		if (!mounted) return;
		if (!allow) {
			if (renderer || initializing) release();
			return;
		}
		void initialize(preference);
	}
	function readPreferences() {
		const next = graphicsPreference(document.documentElement.dataset.zeaGraphics);
		if (next !== mode) {
			release();
			failed = false;
			mode = next;
		}
		globalPaused =
			document.documentElement.dataset.zeaMotion === 'off' ||
			document.documentElement.dataset.zeaTheme === 'minimal';
		sync();
	}
	function contextLost(event: Event) {
		event.preventDefault();
		if (event.currentTarget === gpuCanvas && renderer) {
			failed = true;
			release();
		}
	}
	function pointer(event: PointerEvent) {
		if (mode === 'cpu' || reduced || globalPaused || paused) return;
		const r = stage.getBoundingClientRect();
		pointerX = ((event.clientX - r.left) / Math.max(1, r.width)) * 2 - 1;
		pointerY = ((event.clientY - r.top) / Math.max(1, r.height)) * 2 - 1;
	}
	$: allowGPU =
		mounted &&
		active &&
		visible &&
		pageVisible &&
		!mini &&
		!$$slots.default &&
		!expanded &&
		!reduced &&
		!globalPaused &&
		mode !== 'cpu' &&
		!failed;
	$: reconcile(allowGPU, mode);
	$: if (renderer) {
		state;
		paused;
		active;
		globalPaused;
		pageVisible;
		visible;
		reduced;
		spread;
		sync();
	}
	$: if (expanded && !active) collapseCore();
	onMount(() => {
		mounted = true;
		readPreferences();
		pageVisible = !document.hidden;
		const media = matchMedia('(prefers-reduced-motion: reduce)');
		const motion = () => {
			reduced = media.matches;
			sync();
		};
		motion();
		media.addEventListener('change', motion);
		const preferences = new MutationObserver(readPreferences);
		preferences.observe(document.documentElement, {
			attributes: true,
			attributeFilter: ['data-zea-motion', 'data-zea-graphics', 'data-zea-theme']
		});
		ro = new ResizeObserver(resize);
		ro.observe(stage);
		resize();
		const io = new IntersectionObserver(([entry]) => {
			visible = entry.isIntersecting;
			sync();
		});
		io.observe(stage);
		const visibility = () => {
			pageVisible = !document.hidden;
			sync();
		};
		document.addEventListener('visibilitychange', visibility);
		return () => {
			if (closeTimer) clearTimeout(closeTimer);
			if (dialog?.open) dialog.close();
			mounted = false;
			release();
			ro.disconnect();
			io.disconnect();
			preferences.disconnect();
			media.removeEventListener('change', motion);
			document.removeEventListener('visibilitychange', visibility);
		};
	});
</script>

<div
	class="zea-core-stage"
	class:compact
	class:cinematic
	class:mini
	class:immersive
	bind:this={stage}
	data-renderer={kind}
	data-core-state={state}
>
	{#if !$$slots.default}{#key surfaceKey}<canvas
				class="gpu-surface"
				class:gpu-visible={kind === 'webgl'}
				bind:this={gpuCanvas}
				on:webglcontextlost={contextLost}
				aria-hidden="true"
			></canvas>{/key}
		{#if kind === 'cpu'}<div class="cpu-surface">
				<ZeaCoreCPU
					{state}
					active={active && !expanded}
					{paused}
					{compact}
					{cinematic}
					{level}
					{mini}
					{spread}
				/>
			</div>{/if}
	{/if}{#if expandable}<button
			class="core-interaction core-expand"
			class:avatar-trigger={!!$$slots.default}
			type="button"
			aria-label="Expand holographic display"
			title="Tap to unfold intelligence console"
			on:click={expandCore}
			on:pointermove={pointer}
			on:pointerleave={() => {
				pointerX = 0;
				pointerY = 0;
			}}
			>{#if $$slots.default}<slot />{:else}<span>TAP TO UNFOLD</span>{/if}</button
		>
	{:else if !mini}<div
			class="core-interaction"
			on:pointermove={pointer}
			on:pointerleave={() => {
				pointerX = 0;
				pointerY = 0;
			}}
			aria-hidden="true"
		></div>{/if}
	{#if showRenderer}<span class="renderer-badge"
			>{kind === 'webgl'
				? 'WEBGL 3D'
				: mode === 'cpu'
					? 'CPU · LOW POWER'
					: 'CANVAS · COMPATIBLE'}</span
		>{/if}
</div>
{#if expanded}
	<dialog
		class="zea-hologram"
		class:closing
		bind:this={dialog}
		aria-label="Expanded Zea intelligence hologram"
		style:--origin-x={`${originX}px`}
		style:--origin-y={`${originY}px`}
		style:--origin-scale={originScale}
		on:cancel={(e) => {
			e.preventDefault();
			collapseCore();
		}}
		on:close={finishClose}
	>
		<div class="hologram-frame">
			<header>
				<div class="holo-title">
					<span class="holo-signal"></span>
					<div><small>ZEA COWORK / INTELLIGENCE</small><strong>Intelligence layers</strong></div>
				</div>
				<div class="holo-controls">
					<button type="button" class="holo-close" aria-pressed={splitCore} on:click={toggleSplit}
						>{splitCore ? 'Assemble' : 'Split core'}
						<span aria-hidden="true">{splitCore ? '◉' : '◇'}</span></button
					><button
						type="button"
						class="holo-close"
						on:click={collapseCore}
						aria-label="Collapse holographic display"
						>Collapse <span aria-hidden="true">×</span></button
					>
				</div>
			</header>
			<div class="hologram-stage" class:split-core={splitCore}>
				<div class="holo-corner tl"></div>
				<div class="holo-corner tr"></div>
				<div class="holo-corner bl"></div>
				<div class="holo-corner br"></div>
				<div class="holo-module-stack holo-left" aria-hidden={!splitCore} inert={!splitCore}>
					<span class="module-section-label">01 / SESSION SYSTEMS</span>
					{#each leftModules as module, index}
						<div class="holo-module" style:--module-delay={`${index * 70}ms`}>
							<span>{module.label}</span><strong title={String(module.value)}>{module.value}</strong
							>{#if module.detail}<small>{module.detail}</small>{/if}{#if module.action}<button
									type="button"
									on:click={() => runModule(module)}
									>{module.actionLabel || 'Open'} <span aria-hidden="true">↗</span></button
								>{/if}
						</div>
					{/each}
				</div>
				<div
					class="hologram-scene"
					role="button"
					tabindex="0"
					aria-label={splitCore ? 'Assemble intelligence core' : 'Split intelligence core'}
					aria-pressed={splitCore}
					on:click={toggleSplit}
					on:keydown={(event) => {
						if (event.key === 'Enter' || event.key === ' ') {
							event.preventDefault();
							toggleSplit();
						}
					}}
				>
					<div class="holo-aura"></div>
					<svelte:self
						{state}
						{level}
						cinematic
						immersive
						spread={closing ? 0 : splitCore ? 2 : 1}
						showRenderer
					/>
					<div class="holo-core-caption">
						<i></i>{splitCore
							? 'LAYERS SEPARATED · TAP TO ASSEMBLE'
							: 'CORE ASSEMBLED · TAP TO SPLIT'}
					</div>
				</div>
				<div class="holo-module-stack holo-right" aria-hidden={!splitCore} inert={!splitCore}>
					<span class="module-section-label">02 / WORKSPACE ACCESS</span>
					{#each rightModules as module, index}
						<div class="holo-module" style:--module-delay={`${index * 70 + 100}ms`}>
							<span>{module.label}</span><strong title={String(module.value)}>{module.value}</strong
							>{#if module.detail}<small>{module.detail}</small>{/if}{#if module.action}<button
									type="button"
									on:click={() => runModule(module)}
									>{module.actionLabel || 'Open'} <span aria-hidden="true">↗</span></button
								>{/if}
						</div>
					{/each}
				</div>
			</div>
			<footer>
				<span>REAL WORKSPACE DATA</span><span>Tap core to split or assemble · Esc to exit</span
				><span>{coreStateLabel[state]}</span>
			</footer>
		</div>
	</dialog>
{/if}

<style>
	.core-expand.avatar-trigger {
		padding: 0;
		align-items: center;
		justify-content: center;
		cursor: pointer;
		outline-offset: 2px;
		overflow: visible;
	}
	.zea-core-stage {
		width: 100%;
		height: clamp(250px, 30vw, 360px);
		min-height: 240px;
		position: relative;
		isolation: isolate;
		overflow: hidden;
	}
	.zea-core-stage.cinematic {
		height: clamp(240px, 38vh, 420px);
		min-height: 240px;
	}
	.zea-core-stage.compact {
		height: clamp(150px, 23vh, 235px);
		min-height: 150px;
	}
	.zea-core-stage.mini {
		width: 44px;
		height: 44px;
		min-height: 0;
	}
	.zea-core-stage.immersive {
		height: 100%;
		min-height: 0;
	}
	.gpu-surface,
	.cpu-surface,
	.core-interaction {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
	}
	.gpu-surface {
		opacity: 0;
		pointer-events: none;
		display: block;
	}
	.gpu-surface.gpu-visible {
		opacity: 1;
	}
	.core-interaction {
		pointer-events: auto;
	}
	.core-expand {
		border: 0;
		background: transparent;
		cursor: zoom-in;
		display: flex;
		align-items: flex-end;
		justify-content: center;
		padding-bottom: 31px;
		color: #8cbacb;
	}
	.core-expand span {
		opacity: 0.7;
		font:
			9px ui-monospace,
			monospace;
		letter-spacing: 0.12em;
		transition: opacity 0.2s;
		background: #071019c9;
		padding: 4px 7px;
		border: 1px solid #609bb43b;
	}
	.core-expand:hover span,
	.core-expand:focus-visible span {
		opacity: 1;
	}
	.mini .core-expand {
		padding: 0;
	}
	.mini .core-expand span {
		display: none;
	}
	.core-expand:focus-visible {
		outline: 2px solid #8cddef;
		outline-offset: -3px;
	}
	.zea-hologram {
		position: fixed;
		inset: 0;
		width: 100%;
		height: 100%;
		max-width: none;
		max-height: none;
		margin: 0;
		padding: clamp(8px, 2vw, 26px);
		border: 0;
		background: radial-gradient(ellipse at 50% 51%, #132b36 0%, #07111a 48%, #03070c 100%);
		color: #dcebf2;
		overflow: hidden;
	}
	.zea-hologram::backdrop {
		background: #03070ded;
	}
	.hologram-frame {
		height: 100%;
		display: flex;
		flex-direction: column;
		border: 1px solid #538aa656;
		position: relative;
		overflow: hidden;
		background: linear-gradient(135deg, #17334520, transparent 40%);
	}
	.hologram-frame header,
	.hologram-frame footer {
		z-index: 2;
		display: flex;
		justify-content: space-between;
		align-items: center;
		gap: 12px;
		padding: 14px 20px;
		background: #07131c9c;
		border-bottom: 1px solid #538aa64d;
		flex-shrink: 0;
	}
	.hologram-frame footer {
		border-bottom: 0;
		border-top: 1px solid #538aa64d;
		color: #87afbe;
		font:
			10px ui-monospace,
			monospace;
		letter-spacing: 0.05em;
	}
	.holo-title {
		display: flex;
		align-items: center;
		gap: 12px;
	}
	.holo-title div {
		display: flex;
		flex-direction: column;
		gap: 4px;
	}
	.holo-title small {
		font:
			600 10px ui-monospace,
			monospace;
		letter-spacing: 0.12em;
		color: #91c9dc;
	}
	.holo-title strong {
		font-size: 21px;
		font-weight: 600;
		letter-spacing: -0.025em;
	}
	.holo-signal {
		width: 10px;
		height: 10px;
		flex-shrink: 0;
		background: #ffbc6e;
		border-radius: 50%;
		box-shadow: 0 0 18px #ffbc6ea0;
	}
	.holo-close {
		border: 1px solid #5c9aaf77;
		border-radius: 5px;
		padding: 8px 13px;
		background: #102330;
		color: #b6dce8;
		font-size: 12px;
		cursor: pointer;
		display: flex;
		align-items: center;
		gap: 10px;
	}
	.holo-close:hover {
		border-color: #ffbd78;
		color: #ffbd78;
	}
	.holo-close span {
		font-size: 18px;
		line-height: 1;
	}
	.hologram-stage {
		flex: 1;
		min-height: 0;
		position: relative;
		display: grid;
		grid-template-columns: minmax(160px, 19%) minmax(0, 1fr) minmax(160px, 19%);
		align-items: center;
		overflow: hidden;
		background-image:
			linear-gradient(#6ca3c00b 1px, transparent 1px),
			linear-gradient(90deg, #6ca3c00b 1px, transparent 1px);
		background-size: 56px 56px;
	}
	.hologram-scene {
		position: relative;
		grid-column: 2;
		grid-row: 1;
		align-self: stretch;
		min-height: 0;
		width: 100%;
		display: grid;
		place-items: center;
		cursor: pointer;
		transform-origin: center;
		animation: holo-expand 0.65s cubic-bezier(0.16, 0.85, 0.2, 1) both;
	}
	.holo-aura {
		position: absolute;
		inset: 10% 12%;
		background: radial-gradient(ellipse at center, #dc8c2a12, transparent 65%);
		pointer-events: none;
	}
	.hologram-scene :global(.zea-core-stage) {
		width: 100%;
		height: 100%;
	}
	.closing .hologram-scene {
		animation: holo-collapse 0.26s ease-in both;
	}
	.holo-corner {
		position: absolute;
		z-index: 3;
		height: 26px;
		width: 26px;
		border-color: #8cbfd755;
		pointer-events: none;
	}
	.holo-corner.tl {
		top: 15px;
		left: 15px;
		border-top: 1px solid;
		border-left: 1px solid;
	}
	.holo-corner.tr {
		top: 15px;
		right: 15px;
		border-top: 1px solid;
		border-right: 1px solid;
	}
	.holo-corner.bl {
		bottom: 15px;
		left: 15px;
		border-bottom: 1px solid;
		border-left: 1px solid;
	}
	.holo-corner.br {
		bottom: 15px;
		right: 15px;
		border-bottom: 1px solid;
		border-right: 1px solid;
	}
	.holo-controls {
		display: flex;
		gap: 8px;
		flex-shrink: 0;
	}
	.holo-controls [aria-pressed='true'] {
		border-color: #e2a85d;
		color: #ffd18e;
	}
	.holo-module-stack {
		z-index: 4;
		grid-row: 1;
		display: flex;
		flex-direction: column;
		gap: 10px;
		padding: 14px 14px;
		min-width: 0;
		max-height: 100%;
		overflow-y: auto;
		visibility: hidden;
		opacity: 0;
		transform: translateX(-16px);
		transition:
			opacity 0.35s,
			transform 0.4s,
			visibility 0.35s;
	}
	.holo-left {
		grid-column: 1;
	}
	.holo-right {
		grid-column: 3;
		transform: translateX(16px);
	}
	.split-core .holo-module-stack {
		visibility: visible;
		opacity: 1;
		transform: none;
	}
	.module-section-label {
		font:
			600 10px ui-monospace,
			monospace;
		letter-spacing: 0.09em;
		color: #92c8db;
	}
	.holo-module {
		position: relative;
		background: linear-gradient(130deg, #142c3ba6, #09151e);
		border: 1px solid #699bb450;
		border-left: 2px solid #e5ac6b;
		border-radius: 4px;
		padding: 12px;
		display: flex;
		flex-direction: column;
		gap: 5px;
		min-width: 0;
	}
	.holo-module::after {
		content: '';
		position: absolute;
		width: 12px;
		height: 12px;
		border-top: 1px solid #9bc8db;
		border-right: 1px solid #9bc8db;
		right: -1px;
		top: -1px;
	}
	.split-core .holo-module {
		animation: module-reveal 0.5s ease-out both;
		animation-delay: var(--module-delay, 0ms);
	}
	.holo-module > span {
		font:
			600 9px ui-monospace,
			monospace;
		letter-spacing: 0.08em;
		color: #8bbdcf;
	}
	.holo-module strong {
		color: #ffca85;
		font-size: clamp(17px, 1.65vw, 25px);
		font-weight: 550;
		overflow-wrap: anywhere;
		line-height: 1.15;
	}
	.holo-module small {
		font-size: 11px;
		color: #aac0ca;
		line-height: 1.4;
		overflow-wrap: anywhere;
	}
	.holo-module button {
		margin-top: 5px;
		display: flex;
		justify-content: space-between;
		gap: 8px;
		align-items: center;
		font-size: 11px;
		color: #a9ddeb;
		border: 1px solid #538da251;
		padding: 7px 8px;
		background: #102632;
		border-radius: 4px;
		cursor: pointer;
	}
	.holo-module button:hover,
	.holo-module button:focus-visible {
		border-color: #ffbd78;
		color: #ffbd78;
	}
	.holo-core-caption {
		position: absolute;
		bottom: 17px;
		left: 0;
		right: 0;
		text-align: center;
		color: #ffca85;
		font:
			600 10px ui-monospace,
			monospace;
		letter-spacing: 0.11em;
		pointer-events: none;
	}
	.holo-core-caption i {
		display: inline-block;
		width: 6px;
		height: 6px;
		border-radius: 50%;
		background: #ffbd78;
		box-shadow: 0 0 10px #ffbd78;
		margin-right: 6px;
	}
	@keyframes module-reveal {
		from {
			opacity: 0;
			transform: translateY(9px) scale(0.97);
		}
		to {
			opacity: 1;
			transform: none;
		}
	}
	.hologram-scene:focus-visible {
		outline: 1px solid #86cfe4;
		outline-offset: -3px;
	}
	@keyframes holo-expand {
		from {
			transform: translate(var(--origin-x), var(--origin-y)) scale(var(--origin-scale));
			opacity: 0.55;
		}
		to {
			transform: none;
			opacity: 1;
		}
	}
	@keyframes holo-collapse {
		to {
			transform: translate(var(--origin-x), var(--origin-y)) scale(var(--origin-scale));
			opacity: 0;
		}
	}
	@media (max-width: 800px) {
		.hologram-stage {
			grid-template-columns: 1fr 1fr;
			grid-template-rows: minmax(260px, 55vh) auto;
			align-items: start;
			overflow-y: auto;
		}
		.hologram-scene {
			grid-row: 1;
			grid-column: 1/-1;
			height: 100%;
		}
		.holo-module-stack {
			grid-row: 2;
			max-height: none;
			padding: 10px;
		}
		.holo-left {
			grid-column: 1;
		}
		.holo-right {
			grid-column: 2;
		}
		.holo-module strong {
			font-size: 17px;
		}
		.holo-module small {
			font-size: 10px;
		}
		.holo-core-caption {
			font-size: 8px;
		}
		.holo-controls {
			gap: 4px;
		}
		.holo-close {
			padding: 7px 8px;
			font-size: 10px;
		}
		.hologram-frame header,
		.hologram-frame footer {
			padding: 11px 12px;
		}
		.holo-title strong {
			font-size: 16px;
		}
		.holo-title small {
			font-size: 8px;
		}
		.hologram-frame footer span:first-child,
		.hologram-frame footer span:last-child {
			display: none;
		}
		.hologram-frame footer {
			justify-content: center;
		}
	}
	@media (max-width: 420px) {
		.holo-title small {
			display: none;
		}
		.holo-title strong {
			font-size: 14px;
		}
		.holo-title {
			gap: 5px;
		}
		.holo-signal {
			width: 6px;
			height: 6px;
		}
		.holo-module-stack {
			padding: 6px;
			gap: 7px;
		}
	}
	:global(html[data-zea-motion='off']) .hologram-scene {
		animation: none;
	}
	:global(html[data-zea-motion='off']) .holo-module,
	:global(html[data-zea-motion='off']) .holo-module-stack {
		animation: none;
		transition: none;
	}
	@media (prefers-reduced-motion: reduce) {
		.hologram-scene,
		.holo-module {
			animation: none;
		}
		.holo-module-stack {
			transition: none;
		}
	}
	.renderer-badge {
		position: absolute;
		bottom: 20px;
		right: 8px;
		z-index: 2;
		color: #82b6c6;
		font:
			9px ui-monospace,
			monospace;
		letter-spacing: 0.07em;
		background: #08151caa;
		border: 1px solid #639bab35;
		padding: 3px 5px;
		pointer-events: none;
	}
	@media (max-width: 600px) {
		.zea-core-stage.cinematic:not(.compact):not(.mini):not(.immersive) {
			height: 245px;
			min-height: 245px;
		}
		.zea-core-stage.compact:not(.mini) {
			height: 155px;
			min-height: 155px;
		}
		.renderer-badge {
			font-size: 8px;
			bottom: 18px;
		}
	}
</style>
