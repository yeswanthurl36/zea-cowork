// Hands-free voice input that works in every browser and keeps the audio on your own Zea server.
//
// The microphone is watched for speech. When you start talking a short recording begins; when you stop for a
// moment it ends and is handed over as one utterance, to be turned into text by Zea's own speech-to-text
// (open-source Whisper). Nothing is recorded while nobody is talking.

export type VoiceOptions = {
	onUtterance: (audio: Blob) => void;
	onSpeechStart?: () => void;
	/** Returns true while Zea is speaking. Then a louder voice is needed, so Zea does not hear itself. */
	isSpeaking?: () => boolean;
	/** Silence, in milliseconds, that ends an utterance. */
	endSilenceMs?: number;
	/** Recordings shorter than this are treated as noise. */
	minSpeechMs?: number;
};

/** Loudness (0..1) of one block of audio samples. */
export function loudness(samples: Float32Array): number {
	if (!samples.length) return 0;
	let sum = 0;
	for (let i = 0; i < samples.length; i++) sum += samples[i] * samples[i];
	return Math.sqrt(sum / samples.length);
}

/**
 * Decides, from a stream of loudness readings, when speech starts and ends. Kept apart from the microphone
 * so it can be tested. It follows the background noise, so a noisy room does not count as speech.
 */
export class SpeechGate {
	noise = 0.01;
	speaking = false;
	private lastVoice = 0;
	private started = 0;

	constructor(
		private endSilenceMs = 900,
		private minSpeechMs = 350
	) {}

	/** Returns 'start', 'end', 'drop' (too short to be speech) or null. `loud` raises the bar. */
	feed(level: number, now: number, loud = false): 'start' | 'end' | 'drop' | null {
		const bar = Math.max(0.02, this.noise * 3) * (loud ? 3 : 1);
		const voiced = level > bar;
		if (!voiced && !this.speaking) {
			this.noise = this.noise * 0.95 + level * 0.05;
		}
		if (voiced) {
			this.lastVoice = now;
			if (!this.speaking) {
				this.speaking = true;
				this.started = now;
				return 'start';
			}
			return null;
		}
		if (this.speaking && now - this.lastVoice > this.endSilenceMs) {
			this.speaking = false;
			return this.lastVoice - this.started >= this.minSpeechMs ? 'end' : 'drop';
		}
		return null;
	}
}

export class VoiceListener {
	private stream: MediaStream | null = null;
	private context: AudioContext | null = null;
	private timer: ReturnType<typeof setInterval> | null = null;
	private recorder: MediaRecorder | null = null;
	private chunks: Blob[] = [];
	private gate: SpeechGate;

	constructor(private options: VoiceOptions) {
		this.gate = new SpeechGate(options.endSilenceMs ?? 900, options.minSpeechMs ?? 350);
	}

	get active() {
		return this.stream !== null;
	}

	async start() {
		if (this.stream) return;
		this.stream = await navigator.mediaDevices.getUserMedia({
			audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true }
		});
		this.context = new AudioContext();
		const source = this.context.createMediaStreamSource(this.stream);
		const analyser = this.context.createAnalyser();
		analyser.fftSize = 1024;
		source.connect(analyser);
		const samples = new Float32Array(analyser.fftSize);

		this.timer = setInterval(() => {
			analyser.getFloatTimeDomainData(samples);
			const event = this.gate.feed(
				loudness(samples),
				performance.now(),
				this.options.isSpeaking?.() ?? false
			);
			if (event === 'start') this.beginRecording();
			else if (event === 'end') this.endRecording(true);
			else if (event === 'drop') this.endRecording(false);
		}, 50);
	}

	private beginRecording() {
		if (!this.stream) return;
		this.options.onSpeechStart?.();
		this.chunks = [];
		const recorder = new MediaRecorder(this.stream);
		recorder.ondataavailable = (e) => e.data.size && this.chunks.push(e.data);
		recorder.start();
		this.recorder = recorder;
	}

	private endRecording(keep: boolean) {
		const recorder = this.recorder;
		this.recorder = null;
		if (!recorder || recorder.state === 'inactive') return;
		recorder.onstop = () => {
			if (keep && this.chunks.length) {
				this.options.onUtterance(
					new Blob(this.chunks, { type: recorder.mimeType || 'audio/webm' })
				);
			}
			this.chunks = [];
		};
		recorder.stop();
	}

	stop() {
		if (this.timer) clearInterval(this.timer);
		this.timer = null;
		this.endRecording(false);
		this.stream?.getTracks().forEach((t) => t.stop());
		this.stream = null;
		this.context?.close().catch(() => {});
		this.context = null;
	}
}
