<script lang="ts">
	import { onMount } from 'svelte';
	import { coreTint, stateSpeed, type CoreState } from './zeaCoreState';

	export let state: CoreState = 'ready';
	export let active = true;
	export let paused = false;
	export let compact = false;
	export let cinematic = false;
	export let level = 0;
	export let mini = false;
	export let spread = 0;
	let spreadProgress = 0;
	let globalPaused = false;

	let canvas: HTMLCanvasElement;
	let visible = true;
	let reduced = false;
	let frame = 0;
	let width = 1,
		height = 1,
		pixelRatio = 1;
	let angle = 0,
		last = 0;
	const count = mini ? 65 : 220;
	const golden = Math.PI * (3 - Math.sqrt(5));
	const points = Array.from({ length: count }, (_, i) => {
		const y = 1 - (2 * (i + 0.5)) / count;
		const radius = Math.sqrt(1 - y * y);
		const theta = i * golden;
		return { x: Math.cos(theta) * radius, y, z: Math.sin(theta) * radius, phase: i * 1.73 };
	});
	// Fixed nearest-neighbour edges keep the animation lightweight.
	const edges: [number, number][] = [];
	for (let i = 0; i < count; i++) {
		for (let j = i + 1; j < count; j++) {
			const a = points[i],
				b = points[j];
			if ((a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2 < (mini ? 0.16 : 0.075))
				edges.push([i, j]);
		}
	}
	const draw = (time = 0) => {
		const ctx = canvas?.getContext('2d');
		if (!ctx) return;
		ctx.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
		ctx.clearRect(0, 0, width, height);
		const cx = width / 2,
			cy = height / 2;
		const split = Math.max(0, Math.min(1, spreadProgress - 1)),
			openSpread = Math.min(1, spreadProgress);
		const scale =
			(Math.min(width, height) * (0.4 + Math.min(0.055, Math.max(0, level) * 0.35))) /
			(1 + 0.18 * openSpread + 0.33 * split);
		const busy = state !== 'ready' && state !== 'completed' && state !== 'error';
		const tint = coreTint(state)
			.map((v) => Math.round(v * 255))
			.join(',');
		const halo = ctx.createRadialGradient(cx, cy, 0, cx, cy, scale * 1.5);
		halo.addColorStop(0, `rgba(${tint},.25)`);
		halo.addColorStop(0.36, 'rgba(142,83,21,.17)');
		halo.addColorStop(0.68, 'rgba(30,120,155,.065)');
		halo.addColorStop(1, 'rgba(0,0,0,0)');
		ctx.fillStyle = halo;
		ctx.fillRect(0, 0, width, height);
		const sin = Math.sin(angle),
			cos = Math.cos(angle);
		const tilt = 0.38;
		const projected = points.map((p) => {
			const band = Math.floor(Math.max(0, Math.min(3.999, (p.y + 1) * 2))) - 1.5;
			const px = p.x + Math.sin(band * 1.5) * 0.13 * split,
				py = p.y + band * 0.36 * split;
			const z1 = p.z * cos - px * sin,
				x1 = px * cos + p.z * sin;
			const y1 = py * Math.cos(tilt) - z1 * Math.sin(tilt),
				z = py * Math.sin(tilt) + z1 * Math.cos(tilt);
			const pulse =
				(0.73 + 0.27 * Math.abs(Math.sin(p.phase * 2.31))) *
				(1 + (busy ? 0.045 : 0.012) * Math.sin(time / 950 + p.phase));
			const depth = (z + 1) / 2,
				perspective = 1 / (1.24 - z * 0.16);
			return {
				x: cx + x1 * scale * perspective * pulse * (1 + 0.19 * openSpread),
				y: cy + y1 * scale * perspective * pulse * (1 + 0.19 * openSpread),
				depth,
				band
			};
		});
		// Tilted segmented orbits provide depth behind the particle shell.
		ctx.save();
		ctx.translate(cx, cy);
		for (let ring = 0; ring < (mini ? 2 : 4); ring++) {
			ctx.save();
			ctx.translate(
				Math.sin(ring * 1.8) * scale * 0.12 * split,
				(ring - 1.5) * scale * 0.2 * split
			);
			ctx.rotate(angle * (ring % 2 ? -0.6 : 0.55) + (ring * Math.PI) / 5);
			const r = scale * (0.58 + ring * 0.15) * (1 + openSpread * (0.18 + ring * 0.075)),
				ry = r * (0.28 + ring * 0.09 + openSpread * 0.08);
			ctx.strokeStyle = `rgba(${tint},${0.13 + ring * 0.025})`;
			ctx.lineWidth = ring === 2 ? 1.6 : 0.7;
			for (let segment = 0; segment < 12; segment++) {
				const start = (segment * Math.PI) / 6;
				ctx.beginPath();
				ctx.ellipse(0, 0, r, ry, 0, start, start + Math.PI / 7);
				ctx.stroke();
			}
			const travel = angle * 2.8 + ring * 2.1;
			ctx.fillStyle = `rgba(${tint},.95)`;
			ctx.beginPath();
			ctx.arc(Math.cos(travel) * r, Math.sin(travel) * ry, 2.2, 0, Math.PI * 2);
			ctx.fill();
			ctx.restore();
		}
		ctx.restore();
		// Layered rotating 3D circuit arcs, ticks and cyan locator rings.
		ctx.save();
		ctx.translate(cx, cy);
		for (let ring = 0; ring < (mini ? 2 : 4); ring++) {
			const r = scale * (0.8 + ring * 0.11) * (1 + openSpread * (0.13 + ring * 0.044));
			ctx.save();
			ctx.translate(
				Math.sin(ring * 1.3) * scale * 0.14 * split,
				(ring - 1.5) * scale * 0.24 * split
			);
			ctx.rotate(angle * 0.55 + ring * 0.73);
			ctx.strokeStyle = ring % 2 ? 'rgba(108,203,238,.32)' : `rgba(${tint},.40)`;
			ctx.lineWidth = ring === 3 ? 0.7 : 1.2;
			for (let s = 0; s < 16; s++) {
				const start = (s * Math.PI) / 8;
				ctx.beginPath();
				ctx.arc(0, 0, r, start, start + 0.2 + (s % 3) * 0.035);
				ctx.stroke();
				const tick = start + 0.235;
				ctx.beginPath();
				ctx.moveTo(Math.cos(tick) * r, Math.sin(tick) * r);
				ctx.lineTo(
					Math.cos(tick) * (r + 3 + (s % 4 === 0 ? 3 : 0)),
					Math.sin(tick) * (r + 3 + (s % 4 === 0 ? 3 : 0))
				);
				ctx.stroke();
			}
			ctx.restore();
		}
		for (let axis = 0; axis < (mini ? 2 : 4); axis++) {
			ctx.save();
			ctx.translate(
				Math.sin(axis * 1.6) * scale * 0.15 * split,
				(axis - 1.5) * scale * 0.19 * split
			);
			ctx.rotate((axis * Math.PI) / 5 + angle * 0.42);
			const r = scale * (0.56 + axis * 0.09) * (1 + openSpread * (0.19 + axis * 0.1)),
				ry = r * (0.26 + axis * 0.09 + openSpread * 0.09);
			ctx.strokeStyle = `rgba(${tint},.34)`;
			ctx.lineWidth = 0.8;
			ctx.beginPath();
			ctx.ellipse(0, 0, r, ry, 0, 0, Math.PI * 2);
			ctx.stroke();
			// Traveling light traces along each orbit.
			const head = angle * (2 + axis * 0.2) + axis;
			for (let k = 0; k < (mini ? 3 : 7); k++) {
				const a = head - k * 0.045;
				ctx.strokeStyle = `rgba(${tint},${0.9 * (1 - k / 12)})`;
				ctx.lineWidth = 2.1 * (1 - k / 16);
				ctx.beginPath();
				ctx.ellipse(0, 0, r, ry, 0, a - 0.055, a);
				ctx.stroke();
			}
			ctx.restore();
		}
		ctx.restore();
		if (split > 0.01) {
			ctx.save();
			ctx.translate(cx, cy);
			ctx.strokeStyle = `rgba(${tint},${split * 0.58})`;
			ctx.lineWidth = 1.1;
			for (let k = 0; k < 4; k++) {
				const y = -0.75 + k * 0.5,
					r = Math.sqrt(1 - y * y) * scale * 0.93;
				ctx.save();
				ctx.translate(
					Math.sin((k - 1.5) * 1.5) * scale * 0.13 * split,
					(y + (k - 1.5) * 0.36 * split) * scale * 0.78
				);
				ctx.rotate(0.08 * Math.sin(angle * 0.7 + k));
				for (let seg = 0; seg < 16; seg++) {
					const a = (seg * Math.PI) / 8 + angle * 0.35;
					ctx.beginPath();
					ctx.ellipse(0, 0, r, r * 0.3, 0, a, a + 0.26);
					ctx.stroke();
				}
				ctx.restore();
			}
			ctx.restore();
		}
		if (spreadProgress > 0.04) {
			ctx.lineWidth = 0.7;
			ctx.strokeStyle = `rgba(${tint},${openSpread * 0.2})`;
			for (let i = 0; i < 18; i++) {
				const p = projected[(i * 11) % projected.length];
				ctx.beginPath();
				ctx.moveTo(cx + (p.x - cx) * 0.16, cy + (p.y - cy) * 0.16);
				ctx.lineTo(cx + (p.x - cx) * 1.2, cy + (p.y - cy) * 1.2);
				ctx.stroke();
			}
		}
		ctx.lineWidth = 0.65;
		for (const [a, b] of edges) {
			const p = projected[a],
				q = projected[b],
				alpha =
					(0.045 + Math.min(p.depth, q.depth) * 0.2) * (p.band === q.band ? 1 : 1 - 0.82 * split);
			ctx.strokeStyle = `rgba(${tint},${alpha})`;
			ctx.beginPath();
			ctx.moveTo(p.x, p.y);
			ctx.lineTo(q.x, q.y);
			ctx.stroke();
		}
		for (const p of projected.sort((a, b) => a.depth - b.depth)) {
			ctx.fillStyle = `rgba(${tint},${0.2 + p.depth * 0.75})`;
			ctx.beginPath();
			ctx.arc(p.x, p.y, (0.35 + p.depth * 1.12) * (1 + 0.7 * openSpread), 0, Math.PI * 2);
			ctx.fill();
		}
		// Sparse luminous foreground nodes create depth without per-point blur.
		for (let i = 0; i < projected.length; i += 21) {
			const p = projected[i];
			if (p.depth < 0.56) continue;
			const glow = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, 6 + p.depth * 7);
			glow.addColorStop(0, `rgba(${tint},.65)`);
			glow.addColorStop(1, `rgba(${tint},0)`);
			ctx.fillStyle = glow;
			ctx.fillRect(p.x - 14, p.y - 14, 28, 28);
		}
		ctx.strokeStyle = `rgba(${tint},.18)`;
		ctx.lineWidth = 1;
		ctx.beginPath();
		ctx.arc(cx, cy, scale * 1.16, 0, Math.PI * 2);
		ctx.stroke();
		if (cinematic) {
			// Bright aperture in the centre; no oversized logo obscuring the visualization.
			const inner = scale * 0.21;
			const hot = ctx.createRadialGradient(cx, cy, 0, cx, cy, inner * 2);
			hot.addColorStop(0, 'rgba(255,240,195,.68)');
			hot.addColorStop(0.22, `rgba(${tint},.32)`);
			hot.addColorStop(1, 'rgba(0,0,0,0)');
			ctx.fillStyle = hot;
			ctx.fillRect(cx - inner * 2, cy - inner * 2, inner * 4, inner * 4);
			ctx.lineWidth = 1.8;
			ctx.strokeStyle = `rgba(${tint},.88)`;
			ctx.beginPath();
			ctx.arc(cx, cy, inner, angle, angle + Math.PI * 1.72);
			ctx.stroke();
			ctx.lineWidth = 0.8;
			ctx.strokeStyle = 'rgba(174,225,242,.8)';
			ctx.beginPath();
			ctx.arc(cx, cy, inner * 0.67, -angle, -angle + Math.PI * 1.6);
			ctx.stroke();
		}
	};
	const animate = (time: number) => {
		frame = 0;
		if (!active || paused || globalPaused || reduced || !visible || document.hidden) return;
		if (last && time - last < (mini ? 72 : 48)) {
			frame = requestAnimationFrame(animate);
			return;
		}
		const delta = last ? Math.min(60, time - last) : 16;
		last = time;
		angle += (delta * stateSpeed(state)) / 1000;
		spreadProgress += (spread - spreadProgress) * (1 - Math.exp(-delta / 180));
		draw(time);
		frame = requestAnimationFrame(animate);
	};
	function syncMotion() {
		if (!canvas || typeof document === 'undefined') return;
		if (frame) cancelAnimationFrame(frame);
		frame = 0;
		last = 0;
		if (!active || paused || globalPaused || reduced || !visible || document.hidden)
			spreadProgress = spread;
		draw();
		if (active && !paused && !globalPaused && !reduced && visible && !document.hidden)
			frame = requestAnimationFrame(animate);
	}
	$: if (canvas) {
		active;
		paused;
		state;
		visible;
		reduced;
		spread;
		syncMotion();
	}
	onMount(() => {
		const syncGlobal = () => {
			globalPaused =
				document.documentElement.dataset.zeaMotion === 'off' ||
				document.documentElement.dataset.zeaTheme === 'minimal';
			syncMotion();
		};
		const preferenceObserver = new MutationObserver(syncGlobal);
		preferenceObserver.observe(document.documentElement, {
			attributes: true,
			attributeFilter: ['data-zea-motion', 'data-zea-theme']
		});
		syncGlobal();
		const media = window.matchMedia('(prefers-reduced-motion: reduce)');
		const motion = () => {
			reduced = media.matches;
			syncMotion();
		};
		motion();
		media.addEventListener('change', motion);
		const resize = new ResizeObserver(() => {
			width = Math.max(1, canvas.clientWidth);
			height = Math.max(1, canvas.clientHeight);
			pixelRatio = Math.min(window.devicePixelRatio || 1, 1);
			canvas.width = Math.round(width * pixelRatio);
			canvas.height = Math.round(height * pixelRatio);
			syncMotion();
		});
		resize.observe(canvas);
		const observer = new IntersectionObserver(([entry]) => {
			visible = entry.isIntersecting;
			syncMotion();
		});
		observer.observe(canvas);
		document.addEventListener('visibilitychange', syncMotion);
		return () => {
			cancelAnimationFrame(frame);
			resize.disconnect();
			observer.disconnect();
			preferenceObserver.disconnect();
			media.removeEventListener('change', motion);
			document.removeEventListener('visibilitychange', syncMotion);
		};
	});
</script>

<div class="core-stage" class:mini class:compact class:cinematic aria-hidden="true">
	<canvas bind:this={canvas}></canvas>
	<div class="orbit-label">ZEA <span>✳</span> CORE</div>
	{#if !cinematic}<div class="center-mark">Z</div>{/if}
</div>

<style>
	.core-stage {
		position: relative;
		width: 100%;
		height: 100%;
		min-height: 0;
		isolation: isolate;
	}
	canvas {
		display: block;
		width: 100%;
		height: 100%;
	}
	.cinematic {
		height: 100%;
		min-height: 0;
	}
	.mini {
		height: 100%;
		min-height: 0;
	}
	.mini .orbit-label,
	.mini .center-mark {
		display: none;
	}
	.cinematic .orbit-label {
		display: none;
	}
	.compact {
		height: 100%;
		min-height: 0;
	}
	.compact .orbit-label {
		top: 2%;
	}
	.compact .center-mark {
		width: 32px;
		height: 32px;
		font-size: 19px;
		border-radius: 50%;
	}
	.orbit-label {
		position: absolute;
		top: 8%;
		left: 50%;
		transform: translateX(-50%);
		white-space: nowrap;
		letter-spacing: 0.22em;
		color: #b28f62;
		font:
			600 10px ui-monospace,
			monospace;
	}
	.orbit-label span {
		color: #b4ed89;
	}
	.center-mark {
		position: absolute;
		top: 50%;
		left: 50%;
		transform: translate(-50%, -50%);
		height: 52px;
		width: 52px;
		display: grid;
		place-items: center;
		border-radius: 15px;
		background: #302315;
		color: #ffe0a3;
		font-size: 31px;
		font-weight: 750;
		box-shadow:
			0 0 30px #ffb35a66,
			inset 0 0 14px #ffb35a33;
		border: 1px solid #ffca7966;
	}
</style>
