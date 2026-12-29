import { describe, expect, it } from 'vitest';
import { SpeechGate, loudness } from './voice';

const run = (gate: SpeechGate, levels: number[], stepMs = 50, loud = false) => {
	const events: (string | null)[] = [];
	levels.forEach((level, i) => events.push(gate.feed(level, i * stepMs, loud)));
	return events.filter(Boolean);
};

describe('loudness', () => {
	it('is zero for silence and larger for louder sound', () => {
		expect(loudness(new Float32Array(0))).toBe(0);
		expect(loudness(new Float32Array([0, 0, 0]))).toBe(0);
		expect(loudness(new Float32Array([0.5, -0.5]))).toBeGreaterThan(
			loudness(new Float32Array([0.1, -0.1]))
		);
	});
});

describe('SpeechGate', () => {
	it('starts on speech and ends after enough silence', () => {
		const gate = new SpeechGate(900, 350);
		const speech = Array(20).fill(0.2); // one second of speech
		const silence = Array(30).fill(0.001); // 1.5 s of silence
		expect(run(gate, [...speech, ...silence])).toEqual(['start', 'end']);
	});

	it('ignores a short click as noise', () => {
		const gate = new SpeechGate(900, 350);
		const click = Array(2).fill(0.3);
		const silence = Array(30).fill(0.001);
		expect(run(gate, [...click, ...silence])).toEqual(['start', 'drop']);
	});

	it('does not end during a short pause between words', () => {
		const gate = new SpeechGate(900, 350);
		const words = [...Array(10).fill(0.2), ...Array(8).fill(0.001), ...Array(10).fill(0.2)];
		expect(run(gate, words)).toEqual(['start']);
	});

	it('does not treat steady background noise as speech', () => {
		const gate = new SpeechGate();
		expect(run(gate, Array(100).fill(0.015))).toEqual([]);
	});

	it('needs a louder voice while Zea is speaking', () => {
		const quiet = new SpeechGate();
		expect(run(quiet, Array(10).fill(0.04), 50, true)).toEqual([]);
		const normal = new SpeechGate();
		expect(run(normal, Array(10).fill(0.04), 50, false)).toEqual(['start']);
	});
});
