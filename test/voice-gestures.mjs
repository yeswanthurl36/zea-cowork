// Check hand-gesture handling with synthetic landmarks. Run: node test/voice-gestures.mjs
import assert from 'node:assert/strict';
import { build } from 'esbuild';

const out = await build({
	entryPoints: ['src/lib/components/chat/MessageInput/CallOverlay/zeaGestures.ts'],
	bundle: true,
	write: false,
	format: 'esm'
});
const { createView, createGestureState, stepGestures, coast } = await import(
	`data:text/javascript,${encodeURIComponent(out.outputFiles[0].text)}`
);

/** A 21-point hand centred on (x, y). Poses: open, fist, pinch, victory, up, down. */
function hand(x, y, pose = 'open') {
	const points = Array.from({ length: 21 }, () => ({ x, y: y + 0.1 }));
	points[0] = { x, y: y + 0.12 }; // wrist
	points[9] = { x, y }; // base of the middle finger
	for (const [i, tip] of [8, 12, 16, 20].entries()) {
		const column = x - 0.045 + i * 0.03;
		points[tip - 2] = { x: column, y: y - 0.04 };
		const curled = ['fist', 'up', 'down'].includes(pose) || (pose === 'victory' && i > 1);
		points[tip] = { x: column, y: curled ? y + 0.07 : y - 0.11 };
	}
	points[4] = { x: x - 0.11, y: y + 0.01 }; // thumb tip, well away from the index finger
	points[5] = { x: x - 0.045, y }; // base of the index finger
	points[2] = { x: x - 0.07, y: y + 0.04 }; // thumb joint
	if (pose === 'fist') points[4] = { x: x - 0.03, y: y + 0.03 }; // thumb tucked in
	if (pose === 'up') points[4] = { x: x - 0.08, y: y - 0.07 };
	if (pose === 'down') points[4] = { x: x - 0.08, y: y + 0.15 };
	if (pose === 'pinch') {
		points[4] = { x: points[8].x - 0.01, y: points[8].y };
	}
	return points;
}

const dt = 1 / 30;
const setup = () => ({ state: createGestureState(), view: createView() });

{
	// A relaxed open hand held still changes nothing.
	const { state, view } = setup();
	for (let i = 0; i < 10; i++)
		assert.equal(stepGestures(state, view, [hand(0.5, 0.5)], dt), 'point');
	assert.deepEqual(view, createView());
}
{
	// Pinch and drag right and down turns the sphere; letting go keeps it gliding to a stop.
	const { state, view } = setup();
	for (let i = 0; i <= 5; i++) {
		assert.equal(
			stepGestures(state, view, [hand(0.4 + i * 0.03, 0.5 + i * 0.02, 'pinch')], dt),
			'grab'
		);
	}
	assert.ok(view.yaw > 0.5, 'yaw follows the hand');
	assert.ok(view.pitch > 0.2, 'pitch follows the hand');
	const released = view.yaw;
	stepGestures(state, view, [], dt);
	for (let i = 0; i < 300; i++) coast(view, dt, false);
	assert.ok(view.yaw > released, 'momentum continues');
	assert.equal(view.spin, 0, 'and settles');
}
{
	// Two pinching hands moving apart open the sphere, within limits.
	const { state, view } = setup();
	for (let i = 0; i <= 8; i++) {
		const gap = 0.1 + i * 0.05;
		stepGestures(state, view, [hand(0.5 - gap, 0.5, 'pinch'), hand(0.5 + gap, 0.5, 'pinch')], dt);
	}
	assert.equal(view.zoom, 3);
	assert.equal(view.yaw, 0, 'resizing does not rotate');
}
{
	// A quick open-palm swipe spins, in the direction of travel.
	const { state, view } = setup();
	stepGestures(state, view, [hand(0.7, 0.5)], dt);
	assert.equal(stepGestures(state, view, [hand(0.6, 0.5)], dt), 'swipe');
	assert.ok(view.spin < -2);
}
{
	// A fist must be held before it resets.
	const { state, view } = setup();
	Object.assign(view, { yaw: 2, pitch: 0.8, zoom: 1.6 });
	assert.equal(stepGestures(state, view, [hand(0.5, 0.5, 'fist')], dt), 'point');
	assert.equal(view.yaw, 2);
	for (let i = 0; i < 90; i++) stepGestures(state, view, [hand(0.5, 0.5, 'fist')], dt);
	assert.ok(
		Math.abs(view.yaw) < 0.01 && Math.abs(view.pitch) < 0.01 && Math.abs(view.zoom - 1) < 0.01
	);
}
{
	const { state, view } = setup();
	assert.equal(stepGestures(state, view, [], dt), 'none');
}
const all = ['stop', 'mute', 'send', 'cancel'];
/** Hold one shape for some seconds and collect the commands it triggers. */
function held(state, view, pose, seconds, allowed = all, x = 0.5) {
	const commands = [];
	for (let i = 0; i < Math.round(seconds / dt); i++) {
		stepGestures(state, view, [hand(x, 0.5, pose)], dt, allowed);
		if (state.command) commands.push(state.command);
	}
	return commands;
}
for (const [pose, command] of [
	['open', 'stop'],
	['victory', 'mute'],
	['up', 'send'],
	['down', 'cancel']
]) {
	// Nothing on a brief glimpse; exactly once however long it is held.
	const { state, view } = setup();
	assert.deepEqual(held(state, view, pose, 0.4), [], `${pose} needs holding`);
	assert.deepEqual(held(state, view, pose, 3), [command], `${pose} runs once`);
	// Taking the hand away re-arms it.
	stepGestures(state, view, [], dt, all);
	assert.deepEqual(held(state, view, pose, 1.5), [command], `${pose} runs again`);
}
{
	// Running a command may remove it from what is allowed; it must not run twice.
	const { state, view } = setup();
	assert.deepEqual(held(state, view, 'open', 1), ['stop']);
	assert.deepEqual(held(state, view, 'open', 0.2, ['mute']), []);
	assert.deepEqual(held(state, view, 'open', 2), []);
}
{
	// Commands that do not apply are ignored, and a thumbs-up is not a reset fist.
	const { state, view } = setup();
	view.yaw = 2;
	assert.deepEqual(held(state, view, 'up', 2, ['mute']), []);
	assert.equal(view.yaw, 2);
}
{
	// A drifting open palm is not a request to stop.
	const { state, view } = setup();
	for (let i = 0; i < 60; i++) {
		stepGestures(state, view, [hand(0.2 + i * 0.02, 0.5)], dt, all);
		assert.equal(state.command, null);
	}
}
console.log('Gesture checks passed');
