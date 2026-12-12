<script lang="ts">
	import { onMount } from 'svelte';
	import {
		LAYERS,
		coreStrokes,
		openStrokes,
		seeded,
		silentVoice,
		stepVoice
	} from './zeaCoreSphere';
	import { createView, openness, type View } from './zeaGestures';
	import { currentTheme, themed } from './zeaHologramTheme';
	import { paintBackdrop } from './zeaHologramBackdrop';

	/** True only while speech audio is actually playing. */
	export let speaking = false;
	/** Volume (RMS) of the assistant's speech. */
	export let level = 0;
	/** Volume (RMS) of the microphone, for a gentler response while listening. */
	export let inputLevel = 0;
	export let thinking = false;
	/** Rotation and size set by hand gestures. */
	export let view: View = createView();

	const ASSEMBLY_SECONDS = 3.4;
	let canvas: HTMLCanvasElement;

	type Context = CanvasRenderingContext2D;

	// Colour and width for each depth (back, middle, front) and stroke weight.
	const STYLES = [
		[
			['rgba(180, 80, 8, 0.18)', 0.7],
			['rgba(196, 90, 10, 0.24)', 1.1],
			['rgba(208, 100, 12, 0.28)', 2],
			['rgba(210, 105, 12, 0.3)', 4],
			['rgba(190, 85, 8, 0.09)', 9]
		],
		[
			['rgba(236, 118, 10, 0.3)', 0.8],
			['rgba(248, 132, 14, 0.44)', 1.3],
			['rgba(255, 142, 20, 0.5)', 2.4],
			['rgba(255, 158, 28, 0.55)', 5],
			['rgba(245, 125, 8, 0.2)', 11]
		],
		[
			['rgba(255, 150, 24, 0.52)', 0.9],
			['rgba(255, 170, 42, 0.68)', 1.6],
			['rgba(255, 200, 92, 0.82)', 2.8],
			['rgba(255, 212, 110, 0.85)', 6],
			['rgba(255, 158, 20, 0.3)', 13]
		]
	] as const;

	/**
	 * A dim interior composed around the sphere: pillar on the left, a lit stair soffit above,
	 * steps to the right and a polished floor. Units are sphere radii from its centre.
	 */
	function paintRoom(ctx: Context, w: number, h: number, cx: number, cy: number, r: number) {
		if (paintBackdrop(ctx, currentTheme(), w, h, cx, cy, r)) return;
		const wall = ctx.createLinearGradient(0, 0, 0, h);
		wall.addColorStop(0, '#0a0c17');
		wall.addColorStop(0.7, '#0d1120');
		wall.addColorStop(1, '#07080f');
		ctx.fillStyle = wall;
		ctx.fillRect(0, 0, w, h);

		const X = (value: number) => cx + value * r;
		const Y = (value: number) => cy + value * r;
		const shape = (points: number[][], fill: string | CanvasGradient) => {
			ctx.beginPath();
			points.forEach(([x, y], i) => (i ? ctx.lineTo(X(x), Y(y)) : ctx.moveTo(X(x), Y(y))));
			ctx.closePath();
			ctx.fillStyle = fill;
			ctx.fill();
		};
		const across = (from: number, to: number, stops: string[]) => {
			const gradient = ctx.createLinearGradient(X(from), 0, X(to), 0);
			stops.forEach((color, i) => gradient.addColorStop(i / (stops.length - 1), color));
			return gradient;
		};
		const box = (x: number, y: number, bw: number, bh: number, fill: string | CanvasGradient) =>
			shape(
				[
					[x, y],
					[x + bw, y],
					[x + bw, y + bh],
					[x, y + bh]
				],
				fill
			);
		const floor = 0.98;

		// Pillar, its face catching blue light.
		box(-1.38, -3, 0.4, 3 + floor, across(-1.38, -0.98, ['#1b2949', '#33466f', '#1a2645']));
		box(-1.02, -3, 0.012, 3 + floor, 'rgba(150, 180, 240, 0.35)');
		box(-2.4, -0.95, 0.9, 1.5, 'rgba(40, 62, 105, 0.35)');
		box(-1.92, 0.55, 0.52, 0.55, 'rgba(6, 8, 16, 0.9)');
		// Tall dark glazing to the right.
		for (const x of [1.34, 1.72, 2.1]) box(x, -0.2, 0.03, floor + 0.2, 'rgba(70, 105, 180, 0.22)');

		// Stair soffit crossing the top right, with a bright metal edge.
		shape(
			[
				[-0.42, -1.75],
				[0.32, -1.75],
				[2.6, -0.62],
				[2.6, -0.2],
				[1.18, -0.2]
			],
			across(-0.4, 2.2, ['#2c3a5e', '#4b5a80', '#27355a'])
		);
		shape(
			[
				[-0.02, -1.75],
				[0.12, -1.75],
				[2.6, -0.5],
				[2.6, -0.43]
			],
			'rgba(150, 170, 215, 0.4)'
		);
		shape(
			[
				[-0.42, -1.75],
				[-0.3, -1.75],
				[1.26, -0.2],
				[1.14, -0.2]
			],
			'rgba(70, 130, 255, 0.45)'
		);
		// Framed panels hanging beneath it.
		ctx.strokeStyle = 'rgba(165, 190, 240, 0.35)';
		ctx.lineWidth = Math.max(1, r * 0.008);
		for (let i = 0; i < 5; i++) ctx.strokeRect(X(0.12), Y(-0.92 + i * 0.12), r * 0.34, r * 0.09);
		for (let i = 0; i < 3; i++) {
			ctx.beginPath();
			ctx.moveTo(X(1.0 - i * 0.07), Y(-0.34 + i * 0.11));
			ctx.lineTo(X(1.42 - i * 0.07), Y(-0.34 + i * 0.11));
			ctx.stroke();
		}

		// Steps.
		for (let i = 0; i < 4; i++) {
			box(0.92 - i * 0.08, 0.42 + i * 0.16, 1.7, 0.055, `rgba(98, 118, 165, ${0.42 - i * 0.05})`);
			box(0.92 - i * 0.08, 0.475 + i * 0.16, 1.7, 0.1, 'rgba(10, 14, 28, 0.85)');
		}

		// Polished floor in perspective, with the kerb line across it.
		const horizon = Y(floor);
		ctx.fillStyle = 'rgba(32, 38, 58, 0.5)';
		ctx.fillRect(0, horizon, w, h - horizon);
		box(-0.62, floor, 3.3, 0.055, 'rgba(150, 165, 195, 0.35)');
		ctx.strokeStyle = 'rgba(120, 145, 205, 0.16)';
		ctx.lineWidth = 1;
		for (let i = -10; i <= 10; i++) {
			ctx.beginPath();
			ctx.moveTo(cx + i * r * 0.2, horizon);
			ctx.lineTo(cx + i * r * 0.5, h);
			ctx.stroke();
		}
		for (let i = 1; i < 6; i++) {
			const y = horizon + (h - horizon) * (i / 5) ** 1.6;
			ctx.beginPath();
			ctx.moveTo(0, y);
			ctx.lineTo(w, y);
			ctx.stroke();
		}
		// Thin supports seen through the hologram.
		for (const x of [-0.42, -0.14, 0.2, 0.5])
			box(x, 0.45, 0.012, floor - 0.45, 'rgba(160, 180, 225, 0.28)');
	}

	function sprite() {
		const dot = document.createElement('canvas');
		dot.width = dot.height = 32;
		const ctx = themed(dot.getContext('2d')!);
		const gradient = ctx.createRadialGradient(16, 16, 0, 16, 16, 16);
		gradient.addColorStop(0, '#fff0c4');
		gradient.addColorStop(0.22, '#ff9a14');
		gradient.addColorStop(1, 'transparent');
		ctx.fillStyle = gradient;
		ctx.fillRect(0, 0, 32, 32);
		return dot;
	}

	onMount(() => {
		const base = canvas.getContext('2d');
		if (!base) return;
		const ctx = themed(base);

		const strokes = coreStrokes();
		const inside = openStrokes();
		// Eased towards what the hands ask for, so the sphere opens fluidly.
		let open = 0;
		const random = seeded(41);
		const total = strokes.reduce((sum, stroke) => sum + stroke.points.length / 3, 0);
		// For every vertex: where it starts in the particle cloud and when it sets off.
		const cloud = new Float32Array(total * 3);
		const delay = new Float32Array(total);
		for (let i = 0; i < total; i++) {
			const angle = random() * Math.PI * 2;
			const lift = Math.acos(random() * 2 - 1);
			const radius = 1.1 + random() * 1.5;
			cloud[i * 3] = Math.sin(lift) * Math.cos(angle) * radius;
			cloud[i * 3 + 1] = Math.cos(lift) * radius;
			cloud[i * 3 + 2] = Math.sin(lift) * Math.sin(angle) * radius;
			delay[i] = random() * 0.24;
		}
		const screen = new Float32Array(total * 3);
		const sparks = Array.from({ length: 150 }, () => ({
			angle: random() * Math.PI * 2,
			radius: 0.2 + random() * 1.15,
			height: (random() - 0.5) * 1.8,
			speed: 0.08 + random() * 0.3,
			size: 1 + random() ** 3 * 5
		}));
		let dot = sprite();
		const layer = () => document.createElement('canvas');
		const room = layer();
		const light = layer();
		const soft = layer();
		const wide = layer();
		const reduced = matchMedia('(prefers-reduced-motion: reduce)');
		const still = () => reduced.matches || document.documentElement.dataset.zeaMotion === 'off';

		let ratio = 1;
		let size = 1;
		let centreX = 0;
		let centreY = 0;
		let elapsed = 0;
		let spin = 0;
		let last = 0;
		let frame = 0;
		let voice = silentVoice();

		const resize = () => {
			const width = Math.max(1, canvas.clientWidth);
			const height = Math.max(1, canvas.clientHeight);
			ratio = Math.min(devicePixelRatio || 1, 1.25);
			canvas.width = room.width = light.width = Math.round(width * ratio);
			canvas.height = room.height = light.height = Math.round(height * ratio);
			soft.width = Math.max(1, Math.round(canvas.width / 4));
			soft.height = Math.max(1, Math.round(canvas.height / 4));
			wide.width = Math.max(1, Math.round(canvas.width / 14));
			wide.height = Math.max(1, Math.round(canvas.height / 14));
			// Leave room underneath for the call controls.
			size = Math.min(canvas.width * 0.4, canvas.height * 0.31);
			centreX = canvas.width / 2;
			centreY = canvas.height * 0.42;
			paintRoom(
				themed(room.getContext('2d')!),
				canvas.width,
				canvas.height,
				centreX,
				centreY,
				size
			);
		};

		const draw = (time: number) => {
			frame = requestAnimationFrame(draw);
			const dt = last ? Math.min(0.05, (time - last) / 1000) : 0.016;
			last = time;
			const motionless = still();
			elapsed = motionless ? Math.max(elapsed + dt, ASSEMBLY_SECONDS) : elapsed + dt;
			voice = stepVoice(voice, speaking, level, dt);
			const listening = speaking ? 0 : Math.min(1, inputLevel * 5);
			const energy = Math.max(voice.strength, listening * 0.55);
			if (!motionless) spin += dt * (thinking ? 2.6 : 1 + energy * 1.8);

			const progress = Math.min(1, elapsed / ASSEMBLY_SECONDS);
			const solid = Math.max(0, Math.min(1, (progress - 0.7) / 0.3));

			// Rotation of each layer as [yaw, roll], then a shared slight tilt.
			const turns = [
				[spin * 0.17, 0],
				[-spin * 0.26, 0.12],
				[spin * 0.44, -0.2],
				[Math.sin(spin * 0.2) * 0.45, -spin * 0.5],
				[Math.sin(spin * 0.13) * 0.7, spin * 0.09],
				[Math.sin(spin * 0.11) * 0.16, -spin * 0.05]
			];
			// Speech pushes the layers apart in turn, like a wave leaving the centre.
			const swell = [0.07, 0.11, 0.16, 0.2, 0.05, 0.08].map(
				(amount, i) => 1 + energy * amount + Math.sin(elapsed * 1.4 + i) * 0.006
			);
			const tiltCos = Math.cos(0.18 + view.pitch);
			const tiltSin = Math.sin(0.18 + view.pitch);
			// Hand gestures turn the sphere. Pushing together shrinks it; pulling apart opens it up.
			open += (openness(view) - open) * (1 - Math.exp(-9 * dt));
			if (open < 0.002) open = 0;
			const reach = size * Math.min(view.zoom, 1) * (1 + open * 0.25);
			// How far each layer travels outwards when opened.
			const spread = [1.2, 0.75, 0.2, -0.3, 0.6, 0.95];

			let vertex = 0;
			for (const stroke of strokes) {
				const [turn, roll] = turns[stroke.layer];
				const yaw = turn + view.yaw;
				const cy = Math.cos(yaw);
				const sy = Math.sin(yaw);
				const cr = Math.cos(roll);
				const sr = Math.sin(roll);
				const grow = swell[stroke.layer] * (1 + open * spread[stroke.layer]);
				const { points } = stroke;
				for (let i = 0; i < points.length; i += 3, vertex++) {
					let x = (points[i] * cr - points[i + 1] * sr) * grow;
					let y = (points[i] * sr + points[i + 1] * cr) * grow;
					let z = points[i + 2] * grow;
					const turned = x * cy + z * sy;
					z = z * cy - x * sy;
					x = turned;
					const tipped = y * tiltCos - z * tiltSin;
					z = y * tiltSin + z * tiltCos;
					y = tipped;
					if (progress < 1) {
						const t = Math.max(0, Math.min(1, (progress - delay[vertex]) / 0.46));
						const ease = t * t * (3 - 2 * t);
						const o = vertex * 3;
						const whirl = (1 - ease) * 2.4;
						const wx = cloud[o] * Math.cos(whirl) + cloud[o + 2] * Math.sin(whirl);
						const wz = cloud[o + 2] * Math.cos(whirl) - cloud[o] * Math.sin(whirl);
						x = wx + (x - wx) * ease;
						y = cloud[o + 1] + (y - cloud[o + 1]) * ease;
						z = wz + (z - wz) * ease;
					}
					const perspective = 3.6 / (3.6 - Math.max(-3, Math.min(2.4, z)));
					screen[vertex * 3] = centreX + x * reach * perspective;
					screen[vertex * 3 + 1] = centreY - y * reach * perspective;
					screen[vertex * 3 + 2] = z;
				}
			}

			const paint = themed(light.getContext('2d')!);
			// Fade rather than clear, which leaves short streaks behind moving light.
			paint.globalCompositeOperation = 'destination-out';
			paint.fillStyle = `rgba(0, 0, 0, ${motionless ? 1 : 0.8})`;
			paint.fillRect(0, 0, light.width, light.height);
			paint.globalCompositeOperation = 'lighter';
			paint.lineCap = 'butt';

			if (solid) {
				// Batch strokes by depth and weight so thousands of lines cost nine draw calls.
				const paths = STYLES.map((row) => row.map(() => new Path2D()));
				const panels = new Path2D();
				let first = 0;
				let hairline = 0;
				for (const stroke of strokes) {
					const count = stroke.points.length / 3;
					// Opened up, much of the fine detail is off screen; draw less of it to stay smooth.
					if (open > 0.4 && stroke.weight === 0 && hairline++ % 2) {
						first += count;
						continue;
					}
					const z = screen[(first + (count >> 1)) * 3 + 2];
					const depth = z > 0.28 ? 2 : z > -0.3 ? 1 : 0;
					const path = paths[depth][stroke.weight];
					path.moveTo(screen[first * 3], screen[first * 3 + 1]);
					for (let i = 1; i < count; i++) {
						path.lineTo(screen[(first + i) * 3], screen[(first + i) * 3 + 1]);
					}
					if (stroke.panel) {
						panels.moveTo(screen[first * 3], screen[first * 3 + 1]);
						for (let i = 1; i < count; i++) {
							panels.lineTo(screen[(first + i) * 3], screen[(first + i) * 3 + 1]);
						}
					}
					first += count;
				}
				// The outer shells thin out a little so the inside can be seen.
				paint.globalAlpha = solid * (1 - open * 0.3);
				paint.fillStyle = 'rgba(255, 140, 20, 0.07)';
				paint.fill(panels);
				STYLES.forEach((row, depth) =>
					row.forEach(([color, width], weight) => {
						paint.strokeStyle = color;
						paint.lineWidth = width * ratio * Math.max(0.6, size / 330);
						paint.stroke(paths[depth][weight]);
					})
				);
			}

			if (open && solid) {
				const yaw = Math.sin(spin * 0.15) * 0.18 + view.yaw;
				const cy = Math.cos(yaw);
				const sy = Math.sin(yaw);
				// Warmer than the closed sphere's front strokes: amber rather than white-gold.
				const paths = STYLES[1].map(() => new Path2D());
				for (const stroke of inside) {
					const grow =
						(stroke.strand ? 0.25 + open * 0.75 : 0.55 + open * 0.45) * (1 + energy * 0.1);
					const { points } = stroke;
					for (let i = 0; i < points.length; i += 3) {
						const x = points[i] * cy + points[i + 2] * sy;
						const turned = points[i + 2] * cy - points[i] * sy;
						const y = points[i + 1] * tiltCos - turned * tiltSin;
						const z = points[i + 1] * tiltSin + turned * tiltCos;
						const scale = (reach * grow * 3.6) / (3.6 - Math.max(-3, Math.min(2.4, z)));
						const sx = centreX + x * scale;
						const py = centreY - y * scale;
						if (i) paths[stroke.weight].lineTo(sx, py);
						else paths[stroke.weight].moveTo(sx, py);
					}
				}
				paint.globalAlpha = solid * open;
				STYLES[1].forEach(([color, width], weight) => {
					paint.strokeStyle = color;
					paint.lineWidth = width * 1.25 * ratio * Math.max(0.6, size / 330);
					paint.stroke(paths[weight]);
				});
				// Out-of-focus lights drifting in front.
				for (let i = 0; i < 50; i++) {
					const spark = sparks[i * 3];
					const angle = spark.angle + spin * spark.speed * 0.5;
					const r = (6 + spark.size * 4) * ratio;
					const x = centreX + Math.cos(angle) * spark.radius * reach * 1.4;
					const y = centreY + Math.sin(angle * 1.3) * spark.radius * reach * 0.8;
					paint.globalAlpha = open * 0.45;
					paint.drawImage(dot, x - r, y - r, r * 2, r * 2);
				}
			}

			// The particles themselves: all of them while gathering, a sprinkle afterwards.
			const step = solid === 1 ? 29 : 3;
			paint.globalAlpha = (1 - solid * 0.55) * Math.min(1, elapsed * 2);
			for (let i = 0; i < total; i += step) {
				const twinkle = 2.2 + ((i * 7) % 11) * 0.34;
				const r = twinkle * ratio * (1 + energy * 0.6);
				paint.drawImage(dot, screen[i * 3] - r, screen[i * 3 + 1] - r, r * 2, r * 2);
			}
			paint.globalAlpha = Math.min(1, elapsed);
			for (const spark of sparks) {
				const angle = spark.angle + spin * spark.speed;
				const x = centreX + Math.cos(angle) * spark.radius * reach * (1 + open);
				const y = centreY + (spark.height + Math.sin(angle) * 0.18) * reach * 0.72 * (1 + open);
				const r = spark.size * ratio * (1 + energy);
				paint.drawImage(dot, x - r, y - r, r * 2, r * 2);
			}

			// Heart of the core.
			const beat = 1 + energy * 0.75 + (thinking ? Math.sin(elapsed * 6) * 0.14 : 0);
			const heart = paint.createRadialGradient(
				centreX,
				centreY,
				0,
				centreX,
				centreY,
				reach * 0.5 * beat
			);
			heart.addColorStop(0, 'rgba(255, 238, 185, 0.95)');
			heart.addColorStop(0.1, 'rgba(255, 168, 40, 0.5)');
			heart.addColorStop(0.4, 'rgba(255, 112, 5, 0.11)');
			heart.addColorStop(1, 'rgba(255, 120, 0, 0)');
			// Opened, the glow gives way to the dark centre of the iris.
			paint.globalAlpha = solid * 0.85 * (1 - open * 0.85);
			paint.fillStyle = heart;
			paint.fillRect(centreX - reach, centreY - reach, reach * 2, reach * 2);
			paint.globalAlpha = 1;

			const near = themed(soft.getContext('2d')!);
			near.clearRect(0, 0, soft.width, soft.height);
			near.drawImage(light, 0, 0, soft.width, soft.height);
			const far = themed(wide.getContext('2d')!);
			far.clearRect(0, 0, wide.width, wide.height);
			far.drawImage(soft, 0, 0, wide.width, wide.height);

			ctx.globalCompositeOperation = 'source-over';
			ctx.globalAlpha = 1;
			ctx.drawImage(room, 0, 0);
			if (open) {
				// The room falls away into darkness.
				ctx.fillStyle = `rgba(20, 9, 2, ${open * 0.88})`;
				ctx.fillRect(0, 0, canvas.width, canvas.height);
			}
			ctx.globalCompositeOperation = 'lighter';
			// Warm light spilling onto the floor.
			ctx.save();
			ctx.translate(centreX, canvas.height * 0.86);
			ctx.scale(1, 0.18);
			const spill = ctx.createRadialGradient(0, 0, 0, 0, 0, size * 1.2);
			spill.addColorStop(0, `rgba(255, 150, 35, ${solid * (0.3 + energy * 0.25)})`);
			spill.addColorStop(1, 'rgba(255, 130, 20, 0)');
			ctx.fillStyle = spill;
			ctx.fillRect(-size * 1.2, -size * 1.2, size * 2.4, size * 2.4);
			ctx.restore();
			ctx.drawImage(light, 0, 0);
			ctx.globalAlpha = 0.28 + energy * 0.25;
			ctx.drawImage(soft, 0, 0, canvas.width, canvas.height);
			ctx.globalAlpha = 0.22 + energy * 0.25;
			ctx.drawImage(wide, 0, 0, canvas.width, canvas.height);
		};

		// Repaint the cached sprite and room when the theme changes.
		const themeWatch = new MutationObserver(() => {
			dot = sprite();
			resize();
		});
		themeWatch.observe(document.documentElement, {
			attributes: true,
			attributeFilter: ['data-zea-theme']
		});
		const observer = new ResizeObserver(resize);
		observer.observe(canvas);
		resize();
		frame = requestAnimationFrame(draw);
		return () => {
			cancelAnimationFrame(frame);
			observer.disconnect();
			themeWatch.disconnect();
		};
	});
</script>

<div class="zea-hologram-avatar" data-speaking={speaking}>
	<canvas bind:this={canvas} aria-hidden="true"></canvas>
</div>

<style>
	.zea-hologram-avatar {
		position: absolute;
		inset: 0;
		overflow: hidden;
		background: #080b16;
	}
	canvas {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
	}
</style>
