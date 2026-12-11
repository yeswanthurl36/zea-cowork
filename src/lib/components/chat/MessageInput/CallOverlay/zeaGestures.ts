/** Turn tracked hand landmarks into movements of the hologram. Pure functions, no DOM. */

export type Point = { x: number; y: number };

/** What the hologram reads every frame. */
export type View = {
	yaw: number;
	pitch: number;
	zoom: number;
	/** Residual spin in radians per second after a swipe or a released grab. */
	spin: number;
};
export const createView = (): View => ({ yaw: 0, pitch: 0, zoom: 1, spin: 0 });
export const MAX_ZOOM = 3;

/** How far the sphere is opened up: 0 closed, 1 fully expanded. */
export const openness = (view: View) => Math.min(1, Math.max(0, (view.zoom - 1) / (MAX_ZOOM - 1)));

export type Gesture = 'none' | 'point' | 'grab' | 'zoom' | 'swipe' | 'reset' | 'hold';

/** Things a held hand shape can ask the voice call to do. */
export type Command = 'stop' | 'mute' | 'send' | 'cancel';
/** Seconds each shape must be held, so that a passing hand does nothing. */
const HOLD: Record<Command, number> = { stop: 0.7, mute: 1, send: 0.8, cancel: 0.8 };

export type GestureState = {
	pinched: boolean[];
	last: Point | null;
	lastSpan: number | null;
	palm: Point | null;
	fistFor: number;
	swipeRest: number;
	/** The command being held, how far along it is (0 to 1), and whether it has run. */
	pose: Command | null;
	poseFor: number;
	progress: number;
	done: boolean;
	/** Set for the single step in which a command is triggered. */
	command: Command | null;
};
export const createGestureState = (): GestureState => ({
	pinched: [false, false],
	last: null,
	lastSpan: null,
	palm: null,
	fistFor: 0,
	swipeRest: 0,
	pose: null,
	poseFor: 0,
	progress: 0,
	done: false,
	command: null
});

const distance = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.y - b.y);
const clamp = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value));

/** `hand` is the 21 MediaPipe landmarks, already mirrored to match what the user sees. */
export function readHand(hand: Point[]) {
	const wrist = hand[0];
	const size = distance(wrist, hand[9]) || 1e-6;
	// A finger is extended when its tip is farther from the wrist than its middle joint.
	const [index, middle, ring, little] = [8, 12, 16, 20].map(
		(tip) => distance(hand[tip], wrist) > distance(hand[tip - 2], wrist) * 1.12
	);
	const extended = [index, middle, ring, little].filter(Boolean).length;
	// A thumb sticking out of curled fingers, pointing clearly up or down.
	const thumbOut = distance(hand[4], hand[5]) > size * 0.5;
	const rise = (hand[2].y - hand[4].y) / size;
	const thumb =
		extended === 0 && thumbOut ? (rise > 0.3 ? 'up' : rise < -0.3 ? 'down' : null) : null;
	return {
		pinch: distance(hand[4], hand[8]) / size,
		pinchPoint: { x: (hand[4].x + hand[8].x) / 2, y: (hand[4].y + hand[8].y) / 2 },
		palm: hand[9],
		open: extended === 4,
		fist: extended === 0 && !thumb,
		thumb,
		victory: index && middle && !ring && !little
	};
}

/** Which command, if any, the shape of this hand is asking for. */
function poseOf(hand: ReturnType<typeof readHand>, speed: number): Command | null {
	if (hand.thumb) return hand.thumb === 'up' ? 'send' : 'cancel';
	if (hand.victory) return 'mute';
	// A moving open palm is a swipe; only a still one means stop.
	if (hand.open && speed < 0.35) return 'stop';
	return null;
}

export function stepGestures(
	state: GestureState,
	view: View,
	hands: Point[][],
	dt: number,
	/** Commands that make sense right now; other shapes are ignored. */
	allowed: Command[] = []
): Gesture {
	state.command = null;
	const read = hands.slice(0, 2).map(readHand);
	// Separate close and release distances stop a pinch from flickering.
	state.pinched = [0, 1].map((i) =>
		read[i] ? read[i].pinch < (state.pinched[i] ? 0.55 : 0.32) && !read[i].fist : false
	);
	state.swipeRest = Math.max(0, state.swipeRest - dt);
	const previousPalm = state.palm;
	state.palm = read.length === 1 ? read[0].palm : null;

	const speed =
		read.length === 1 && previousPalm
			? distance(read[0].palm, previousPalm) / Math.max(dt, 0.016)
			: Infinity;
	const shape =
		read.length === 1 && !state.pinched[0] && !state.swipeRest ? poseOf(read[0], speed) : null;
	const pose = shape && allowed.includes(shape) ? shape : null;
	// A command that has run stays spent until the hand changes shape or leaves, even if
	// running it changes what is allowed.
	if (state.done && shape === state.pose) {
		state.progress = 0;
		state.last = null;
		state.lastSpan = null;
		state.fistFor = 0;
		return 'point';
	}
	if (pose !== state.pose) {
		state.pose = pose;
		state.poseFor = 0;
		state.done = false;
	}
	state.progress = 0;
	if (pose) {
		state.poseFor += dt;
		state.progress = Math.min(1, state.poseFor / HOLD[pose]);
		state.last = null;
		state.lastSpan = null;
		state.fistFor = 0;
		view.spin = 0;
		if (state.progress >= 1) {
			state.command = pose;
			state.done = true;
		}
		return 'hold';
	}

	// Both hands pinching: pull apart to open the sphere up, push together to close it.
	if (state.pinched[0] && state.pinched[1]) {
		const span = distance(read[0].pinchPoint, read[1].pinchPoint);
		if (state.lastSpan && span > 0.02) {
			view.zoom = clamp(view.zoom * (span / state.lastSpan), 0.5, MAX_ZOOM);
		}
		state.lastSpan = span;
		state.last = null;
		state.fistFor = 0;
		view.spin = 0;
		return 'zoom';
	}
	state.lastSpan = null;

	// One hand pinching: take hold of the sphere and turn it.
	const holding = state.pinched[0] ? 0 : state.pinched[1] ? 1 : -1;
	if (holding >= 0) {
		const point = read[holding].pinchPoint;
		if (state.last) {
			const dx = point.x - state.last.x;
			view.yaw += dx * 6;
			view.pitch = clamp(view.pitch + (point.y - state.last.y) * 4, -1.2, 1.2);
			// Remember the speed so that letting go throws the sphere.
			view.spin = clamp((dx * 6) / Math.max(dt, 0.016), -6, 6);
		}
		state.last = point;
		state.fistFor = 0;
		return 'grab';
	}
	state.last = null;

	if (!read.length) {
		state.fistFor = 0;
		return 'none';
	}

	// Closed fist held briefly: put everything back.
	if (read.every((hand) => hand.fist)) {
		state.fistFor += dt;
		if (state.fistFor >= 0.7) {
			const ease = Math.min(1, dt * 6);
			view.yaw -= view.yaw * ease;
			view.pitch -= view.pitch * ease;
			view.zoom += (1 - view.zoom) * ease;
			view.spin = 0;
			return 'reset';
		}
		return 'point';
	}
	state.fistFor = 0;

	// Open palm moved quickly sideways: spin it.
	if (read.length === 1 && read[0].open && previousPalm && !state.swipeRest) {
		const speed = (read[0].palm.x - previousPalm.x) / Math.max(dt, 0.016);
		if (Math.abs(speed) > 1.1) {
			view.spin = clamp(speed * 3.2, -7, 7);
			state.swipeRest = 0.45;
			return 'swipe';
		}
	}
	return 'point';
}

/** Let a thrown sphere glide to a stop. */
export function coast(view: View, dt: number, held: boolean) {
	if (held || !view.spin) return;
	view.yaw += view.spin * dt;
	view.spin *= Math.exp(-1.5 * dt);
	if (Math.abs(view.spin) < 0.02) view.spin = 0;
}
