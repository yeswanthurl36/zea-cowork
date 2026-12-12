<script lang="ts">
	import { themed } from './zeaHologramTheme';
	import { onMount } from 'svelte';
	import { WEBUI_BASE_URL } from '$lib/constants';
	import {
		coast,
		createGestureState,
		readHand,
		stepGestures,
		type Command,
		type Gesture,
		type Point,
		type View
	} from './zeaGestures';

	/** Shared with the hologram, which reads it every frame. */
	export let view: View;
	/** The commands that apply right now, each with the label to show for it. */
	export let actions: Partial<Record<Command, string>> = {};
	export let onCommand: (command: Command) => void = () => {};

	const ICONS: Record<Command, string> = { stop: '✋', mute: '✌️', send: '👍', cancel: '👎' };
	let holding: Command | null = null;
	let progress = 0;
	let confirmation = '';
	let confirmationUntil = 0;

	const PREFERENCE = 'zeaHandControl';
	const BONES = [
		[0, 1, 2, 3, 4],
		[0, 5, 6, 7, 8],
		[5, 9, 10, 11, 12],
		[9, 13, 14, 15, 16],
		[13, 17, 18, 19, 20],
		[0, 17]
	];
	const HINTS: Record<Gesture, string> = {
		none: 'Show your hand to the camera',
		point: 'Pinch to grab · swipe to spin · fist to reset',
		grab: 'Rotating',
		zoom: 'Expanding',
		swipe: 'Spinning',
		reset: 'Resetting view',
		hold: 'Keep holding…'
	};

	// Nothing about hand control is shown unless a camera can actually be used.
	let available = false;
	let status: 'off' | 'starting' | 'on' = 'off';
	let gesture: Gesture = 'none';
	let message = '';
	let video: HTMLVideoElement;
	let canvas: HTMLCanvasElement;
	let stream: MediaStream | null = null;
	let tracker: any = null;
	let frame = 0;
	let session = 0;

	function stop() {
		session++;
		cancelAnimationFrame(frame);
		frame = 0;
		stream?.getTracks().forEach((track) => track.stop());
		stream = null;
		tracker?.close();
		tracker = null;
		if (video) video.srcObject = null;
		canvas?.getContext('2d')?.clearRect(0, 0, canvas.width, canvas.height);
		status = 'off';
		gesture = 'none';
		holding = null;
		confirmation = '';
	}

	async function createTracker() {
		const { HandLandmarker } = await import('@mediapipe/tasks-vision');
		const base = `${WEBUI_BASE_URL}/mediapipe`;
		const simd = WebAssembly.validate(
			new Uint8Array([
				0, 97, 115, 109, 1, 0, 0, 0, 1, 5, 1, 96, 0, 1, 123, 3, 2, 1, 0, 10, 10, 1, 8, 0, 65, 0,
				253, 15, 253, 98, 11
			])
		);
		const name = simd ? 'vision_wasm_internal' : 'vision_wasm_nosimd_internal';
		const files = {
			wasmLoaderPath: `${base}/wasm/${name}.js`,
			wasmBinaryPath: `${base}/wasm/${name}.wasm`
		};
		const create = (delegate: 'GPU' | 'CPU') =>
			HandLandmarker.createFromOptions(files, {
				baseOptions: { modelAssetPath: `${base}/hand_landmarker.task`, delegate },
				runningMode: 'VIDEO',
				numHands: 2
			});
		return create('GPU').catch(() => create('CPU'));
	}

	function drawHands(hands: Point[][]) {
		const ctx = themed(canvas.getContext('2d')!);
		if (canvas.width !== canvas.clientWidth || canvas.height !== canvas.clientHeight) {
			canvas.width = canvas.clientWidth;
			canvas.height = canvas.clientHeight;
		}
		ctx.clearRect(0, 0, canvas.width, canvas.height);
		ctx.globalCompositeOperation = 'lighter';
		ctx.lineCap = 'round';
		ctx.lineJoin = 'round';
		const x = (point: Point) => point.x * canvas.width;
		const y = (point: Point) => point.y * canvas.height;
		for (const hand of hands) {
			for (const [width, color] of [
				[9, 'rgba(255, 140, 20, 0.16)'],
				[1.8, 'rgba(255, 205, 110, 0.9)']
			] as const) {
				ctx.lineWidth = width;
				ctx.strokeStyle = color;
				ctx.beginPath();
				for (const bone of BONES) {
					bone.forEach((joint, i) =>
						i
							? ctx.lineTo(x(hand[joint]), y(hand[joint]))
							: ctx.moveTo(x(hand[joint]), y(hand[joint]))
					);
				}
				ctx.stroke();
			}
			ctx.fillStyle = 'rgba(255, 236, 190, 0.95)';
			for (const joint of hand) {
				ctx.beginPath();
				ctx.arc(x(joint), y(joint), 3, 0, Math.PI * 2);
				ctx.fill();
			}
			// Targeting rings where thumb and finger meet.
			const { pinch, pinchPoint } = readHand(hand);
			const closed = pinch < 0.45;
			ctx.strokeStyle = closed ? 'rgba(255, 245, 210, 1)' : 'rgba(255, 180, 60, 0.6)';
			ctx.lineWidth = closed ? 3 : 1.4;
			for (const radius of closed ? [12, 20] : [22]) {
				ctx.beginPath();
				ctx.arc(x(pinchPoint), y(pinchPoint), radius, 0, Math.PI * 2);
				ctx.stroke();
			}
		}
	}

	/** A ring that fills around the palm while a command shape is held. */
	function drawProgress(palm: Point, amount: number) {
		const ctx = themed(canvas.getContext('2d')!);
		const x = palm.x * canvas.width;
		const y = palm.y * canvas.height;
		for (const [color, share] of [
			['rgba(255, 180, 60, 0.25)', 1],
			['rgba(255, 240, 200, 1)', amount]
		] as const) {
			ctx.strokeStyle = color;
			ctx.lineWidth = 6;
			ctx.beginPath();
			ctx.arc(x, y, 46, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * share);
			ctx.stroke();
		}
	}

	async function start() {
		if (status !== 'off') return;
		const current = ++session;
		status = 'starting';
		message = '';
		try {
			const media = await navigator.mediaDevices.getUserMedia({
				video: { width: 640, height: 480, facingMode: 'user' },
				audio: false
			});
			if (current !== session) {
				media.getTracks().forEach((track) => track.stop());
				return;
			}
			stream = media;
		} catch (error) {
			// Permission refused or no camera: hide hand control altogether.
			console.debug('Hand control camera unavailable', error);
			if (current === session) {
				available = false;
				status = 'off';
			}
			return;
		}

		try {
			const created = await createTracker();
			if (current !== session) {
				created.close();
				return;
			}
			tracker = created;
			video.srcObject = stream;
			await video.play();
			stream.getVideoTracks()[0].onended = stop;
		} catch (error) {
			console.error('Hand tracking could not start', error);
			if (current === session) {
				stop();
				message = 'Hand tracking could not start in this browser.';
			}
			return;
		}

		status = 'on';
		localStorage.setItem(PREFERENCE, 'on');
		const state = createGestureState();
		let last = performance.now();
		let seen = -1;
		const loop = () => {
			if (current !== session) return;
			frame = requestAnimationFrame(loop);
			const now = performance.now();
			// About 20 checks a second leaves the rest of the frame budget for drawing.
			if (now - last < 48 || video.readyState < 2 || video.currentTime === seen) return;
			seen = video.currentTime;
			const dt = Math.min(0.1, (now - last) / 1000);
			last = now;
			try {
				const result = tracker.detectForVideo(video, now);
				// Mirror horizontally so moving your hand right moves it right on screen.
				const hands: Point[][] = (result.landmarks ?? []).map((hand: Point[]) =>
					hand.map((point) => ({ x: 1 - point.x, y: point.y }))
				);
				gesture = stepGestures(state, view, hands, dt, Object.keys(actions) as Command[]);
				coast(view, dt, gesture === 'grab' || gesture === 'zoom');
				drawHands(hands);
				holding = gesture === 'hold' && !state.done ? state.pose : null;
				progress = state.progress;
				if (holding) drawProgress(hands[0][9], progress);
				if (state.command) {
					confirmation = `${ICONS[state.command]} ${actions[state.command]} ✓`;
					confirmationUntil = now + 1500;
					onCommand(state.command);
				} else if (confirmation && now > confirmationUntil) {
					confirmation = '';
				}
			} catch (error) {
				console.error('Hand tracking stopped', error);
				stop();
			}
		};
		loop();
	}

	function toggle() {
		if (status === 'off') {
			void start();
		} else {
			localStorage.removeItem(PREFERENCE);
			stop();
			Object.assign(view, { yaw: 0, pitch: 0, zoom: 1, spin: 0 });
		}
	}

	onMount(() => {
		let permission: PermissionStatus | null = null;
		let mounted = true;
		void (async () => {
			if (!navigator.mediaDevices?.getUserMedia) return;
			const devices = await navigator.mediaDevices.enumerateDevices().catch(() => []);
			if (!devices.some((device) => device.kind === 'videoinput')) return;
			permission = await navigator.permissions
				?.query({ name: 'camera' as PermissionName })
				.catch(() => null);
			if (!mounted) return;
			available = permission?.state !== 'denied';
			if (permission) {
				permission.onchange = () => {
					available = permission!.state !== 'denied';
					if (!available) stop();
				};
			}
			// Resume only when the employee switched it on before and access is still granted.
			if (permission?.state === 'granted' && localStorage.getItem(PREFERENCE) === 'on') {
				void start();
			}
		})();
		return () => {
			mounted = false;
			if (permission) permission.onchange = null;
			stop();
		};
	});
</script>

<div class="hand-control">
	<!-- svelte-ignore a11y-media-has-caption -->
	<video bind:this={video} muted playsinline class:visible={status === 'on'}></video>
	<canvas bind:this={canvas} aria-hidden="true"></canvas>
	{#if available}
		<div class="panel">
			<button type="button" aria-pressed={status !== 'off'} on:click={toggle}>
				<span aria-hidden="true">✋</span>
				{status === 'off' ? 'Hand control' : status === 'starting' ? 'Starting…' : 'Hands on'}
			</button>
			{#if status === 'on'}
				<p role="status">
					{#if confirmation}
						{confirmation}
					{:else if holding}
						{ICONS[holding]} Hold to {actions[holding]?.toLowerCase()}… {Math.round(
							progress * 100
						)}%
					{:else}
						{HINTS[gesture === 'hold' ? 'point' : gesture]}
					{/if}
				</p>
				<ul aria-label="Hold a hand shape">
					{#each Object.entries(actions) as [command, label] (command)}
						<li><span aria-hidden="true">{ICONS[command as Command]}</span> {label}</li>
					{/each}
				</ul>
			{/if}
			{#if message}<p role="alert">{message}</p>{/if}
		</div>
	{/if}
</div>

<style>
	.hand-control {
		position: absolute;
		inset: 0;
		z-index: 1;
		pointer-events: none;
		overflow: hidden;
	}
	canvas {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
	}
	video {
		position: absolute;
		top: 54px;
		left: 12px;
		width: 128px;
		border-radius: 10px;
		border: 1px solid color-mix(in srgb, var(--holo-edge, #ffb23e) 40%, transparent);
		transform: scaleX(-1);
		visibility: hidden;
		opacity: 0.8;
	}
	video.visible {
		visibility: visible;
	}
	.panel {
		position: absolute;
		top: 12px;
		left: 12px;
		display: flex;
		align-items: center;
		gap: 10px;
		flex-wrap: wrap;
		max-width: calc(100% - 24px);
	}
	button {
		pointer-events: auto;
		display: flex;
		gap: 6px;
		align-items: center;
		padding: 6px 12px;
		border-radius: 999px;
		border: 1px solid color-mix(in srgb, var(--holo-edge, #ffb23e) 40%, transparent);
		background: color-mix(in srgb, var(--holo-panel, #0b0e1a) 70%, transparent);
		color: var(--holo-text, #fff3dd);
		font-size: 12px;
		backdrop-filter: blur(6px);
	}
	button[aria-pressed='true'] {
		border-color: var(--holo-bright, #ffc968);
		box-shadow: 0 0 12px color-mix(in srgb, var(--holo-glow, #ff9a14) 40%, transparent);
	}
	button:focus-visible {
		outline: 2px solid var(--holo-bright, #ffc968);
		outline-offset: 2px;
	}
	ul {
		position: absolute;
		top: 148px;
		left: 0;
		width: 128px;
		margin: 0;
		padding: 0;
		list-style: none;
		font-size: 11px;
		line-height: 1.7;
		color: var(--holo-soft, #ffdca0);
		text-shadow: 0 1px 4px #000;
	}
	p {
		margin: 0;
		font-size: 11px;
		color: var(--holo-soft, #ffdca0);
		text-shadow: 0 1px 4px #000;
	}
</style>
