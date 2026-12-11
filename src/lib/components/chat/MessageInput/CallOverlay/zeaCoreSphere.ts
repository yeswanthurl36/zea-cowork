/** Geometry and voice response for the voice-mode hologram core. Pure functions, no DOM. */

export type Stroke = {
	/** x, y, z triples on a unit-radius sphere. */
	points: number[];
	/** Which independently rotating layer the stroke belongs to. */
	layer: number;
	/** 0 hairline, 1 medium, 2 heavy, 3 short bright block, 4 broad soft ribbon. */
	weight: number;
	/** Closed strokes are faintly filled, like glass data panels. */
	panel?: boolean;
};

export const LAYERS = { shell: 0, middle: 1, inner: 2, swirl: 3, rings: 4, rim: 5 };

export function seeded(seed: number) {
	return () => {
		seed = (seed * 1664525 + 1013904223) % 4294967296;
		return seed / 4294967296;
	};
}

const onSphere = (latitude: number, longitude: number, radius: number) => [
	Math.cos(latitude) * Math.sin(longitude) * radius,
	Math.sin(latitude) * radius,
	Math.cos(latitude) * Math.cos(longitude) * radius
];

/** An arc that follows latitude or longitude, which gives the circuit-board look. */
function track(
	latitude: number,
	longitude: number,
	radius: number,
	length: number,
	alongLatitude: boolean
) {
	const steps = Math.max(2, Math.ceil(length / 0.07));
	const points: number[] = [];
	for (let i = 0; i <= steps; i++) {
		const offset = (i / steps) * length;
		points.push(
			...onSphere(
				alongLatitude ? latitude : latitude + offset,
				alongLatitude ? longitude + offset / Math.max(0.35, Math.cos(latitude)) : longitude,
				radius
			)
		);
	}
	return points;
}

/** A circle of `radius` tilted about the x and z axes, optionally only partly drawn. */
function circle(radius: number, tiltX: number, tiltZ: number, from = 0, length = Math.PI * 2) {
	const steps = Math.max(8, Math.ceil(length * 18));
	const points: number[] = [];
	for (let i = 0; i <= steps; i++) {
		const angle = from + (i / steps) * length;
		const x = Math.cos(angle) * radius;
		const y = Math.sin(angle) * radius;
		const y1 = y * Math.cos(tiltX);
		const z1 = y * Math.sin(tiltX);
		points.push(
			x * Math.cos(tiltZ) - y1 * Math.sin(tiltZ),
			x * Math.sin(tiltZ) + y1 * Math.cos(tiltZ),
			z1
		);
	}
	return points;
}

export function coreStrokes(): Stroke[] {
	const random = seeded(19);
	const strokes: Stroke[] = [];
	const add = (points: number[], layer: number, weight: number, panel = false) =>
		strokes.push({ points, layer, weight, panel });

	// Clustered circuitry on three nested shells.
	for (const [layer, radius, clusters] of [
		[LAYERS.shell, 1, 240],
		[LAYERS.middle, 0.76, 110],
		[LAYERS.inner, 0.48, 55]
	]) {
		for (let c = 0; c < clusters; c++) {
			const latitude = Math.asin(random() * 1.94 - 0.97);
			const longitude = random() * Math.PI * 2;
			const height = radius * (0.96 + random() * 0.08);
			const horizontal = random() < 0.6;
			const rows = 2 + Math.floor(random() * 5);
			for (let row = 0; row < rows; row++) {
				const shift = row * (0.018 + random() * 0.014);
				const lat = latitude + (horizontal ? shift : (random() - 0.5) * 0.09);
				const lon = longitude + (horizontal ? (random() - 0.5) * 0.14 : shift);
				const length = 0.03 + random() ** 2 * 0.34;
				add(
					track(lat, lon, height, length, horizontal),
					layer,
					random() < 0.05 ? 2 : random() < 0.36 ? 1 : 0
				);
				// Short branches at right angles, some stepping outwards.
				if (random() < 0.55) {
					add(track(lat, lon, height, 0.02 + random() * 0.09, !horizontal), layer, 0);
				}
				if (random() < 0.16) {
					add(
						[...onSphere(lat, lon, height), ...onSphere(lat, lon, height + 0.03 + random() * 0.09)],
						layer,
						1
					);
				}
			}
			if (random() < 0.2) {
				const w = 0.05 + random() * 0.12;
				const h = 0.025 + random() * 0.07;
				add(
					[
						...onSphere(latitude, longitude, height),
						...onSphere(latitude, longitude + w, height),
						...onSphere(latitude + h, longitude + w, height),
						...onSphere(latitude + h, longitude, height),
						...onSphere(latitude, longitude, height)
					],
					layer,
					0,
					true
				);
			}
		}
		// Broken bands of latitude that hold the shell together.
		for (let band = 0; band < 7; band++) {
			const latitude = -1.2 + band * 0.4;
			let longitude = random() * Math.PI * 2;
			for (let piece = 0; piece < 3; piece++) {
				const length = 0.5 + random() * 1.1;
				add(track(latitude, longitude, radius, length, true), layer, band % 3 === 0 ? 1 : 0);
				longitude += length / Math.max(0.35, Math.cos(latitude)) + 0.3 + random() * 0.6;
			}
		}
	}

	// Toothed rings at different tilts.
	for (const [radius, tiltX, tiltZ, teeth] of [
		[1.04, 1.32, 0.18, 90],
		[0.9, 0.5, -0.7, 64],
		[0.66, -0.9, 0.5, 46],
		[1.1, 0.12, 0.05, 0]
	]) {
		for (let piece = 0; piece < 3; piece++) {
			const from = (piece * Math.PI * 2) / 3 + random();
			add(circle(radius, tiltX, tiltZ, from, 0.8 + random() * 0.6), LAYERS.rings, 1);
			add(circle(radius * 0.965, tiltX, tiltZ, from + 0.2, 1 + random()), LAYERS.rings, 0);
		}
		for (let i = 0; i < teeth; i++) {
			const angle = (i / teeth) * Math.PI * 2;
			add(
				[
					...circle(radius, tiltX, tiltZ, angle, 0).slice(0, 3),
					...circle(radius * (i % 6 ? 1.035 : 1.08), tiltX, tiltZ, angle, 0).slice(0, 3)
				],
				LAYERS.rings,
				0
			);
		}
	}

	// Machinery around the silhouette: broken concentric tracks, radial teeth and blocks.
	for (let i = 0; i < 440; i++) {
		const angle = random() * Math.PI * 2;
		const radius = 0.86 + random() ** 1.6 * 0.24;
		const z = (random() - 0.5) * 0.22;
		const at = (a: number, r: number) => [Math.cos(a) * r, Math.sin(a) * r, z];
		const kind = random();
		if (kind < 0.5) {
			const length = 0.03 + random() ** 2 * 0.3;
			const points: number[] = [];
			for (let step = 0; step <= 6; step++) points.push(...at(angle + (length * step) / 6, radius));
			add(points, LAYERS.rim, random() < 0.18 ? 1 : 0);
		} else if (kind < 0.86) {
			add(
				[...at(angle, radius), ...at(angle, radius + 0.025 + random() * 0.09)],
				LAYERS.rim,
				random() < 0.3 ? 1 : 0
			);
		} else {
			add([...at(angle, radius), ...at(angle + 0.012 + random() * 0.022, radius)], LAYERS.rim, 3);
		}
	}
	// Glints scattered through the shells.
	for (let i = 0; i < 300; i++) {
		const latitude = Math.asin(random() * 1.9 - 0.95);
		const longitude = random() * Math.PI * 2;
		const radius = [1, 0.76, 0.56][i % 3];
		add(track(latitude, longitude, radius, 0.012 + random() * 0.026, true), i % 3, 3);
	}

	// Broad ribbons of light sweeping around and into the centre.
	for (const [x, y, rx, ry, tilt, from, length] of [
		[-0.04, 0.02, 0.5, 0.56, 0.2, 1.5, 3.9],
		[0.02, -0.01, 0.36, 0.3, -0.5, 3.6, 4.4],
		[-0.1, 0.04, 0.62, 0.44, 0.9, 2.6, 2.4],
		[0, 0, 0.25, 0.17, 0.35, 0.3, 4.8],
		[0.06, 0.03, 0.7, 0.68, -0.2, 5.1, 1.7]
	]) {
		for (let strand = 0; strand < 6; strand++) {
			const points: number[] = [];
			for (let i = 0; i <= 40; i++) {
				const t = i / 40;
				const angle = from + t * length;
				const shrink = 1 - t * 0.22 + strand * 0.014;
				const px = Math.cos(angle) * rx * shrink;
				const py = Math.sin(angle) * ry * shrink;
				points.push(
					x + px * Math.cos(tilt) - py * Math.sin(tilt),
					y + px * Math.sin(tilt) + py * Math.cos(tilt),
					Math.sin(angle * 1.3) * 0.1
				);
			}
			add(points, LAYERS.swirl, strand === 2 ? 4 : strand === 3 ? 2 : strand % 5 === 0 ? 1 : 0);
		}
	}
	// The eye at the heart: two lids and nested irises.
	for (const lift of [1, -1]) {
		for (let strand = 0; strand < 3; strand++) {
			const points: number[] = [];
			for (let i = 0; i <= 24; i++) {
				const x = (i / 24) * 2 - 1;
				points.push(
					x * (0.25 + strand * 0.025),
					lift * (1 - x * x) * (0.12 + strand * 0.022),
					0.05
				);
			}
			add(points, LAYERS.swirl, strand === 0 ? 2 : 0);
		}
	}
	for (const [radius, weight] of [
		[0.045, 2],
		[0.075, 2],
		[0.11, 1],
		[0.16, 0]
	]) {
		add(circle(radius, random() * 0.4, random()), LAYERS.swirl, weight);
	}

	// Spokes reaching between the shells.
	for (let i = 0; i < 90; i++) {
		const latitude = Math.asin(random() * 1.8 - 0.9);
		const longitude = random() * Math.PI * 2;
		const start = 0.2 + random() * 0.5;
		add(
			[
				...onSphere(latitude, longitude, start),
				...onSphere(latitude, longitude, start + 0.12 + random() * 0.34)
			],
			LAYERS.middle,
			0
		);
	}
	return strokes;
}

export type OpenStroke = {
	points: number[];
	weight: number;
	/** Strands grow outwards as the sphere opens; rings keep their size. */
	strand?: boolean;
};

/** What is revealed inside when the sphere is pulled open: an iris, two arcs and long strands. */
export function openStrokes(): OpenStroke[] {
	const random = seeded(73);
	const strokes: OpenStroke[] = [];
	const at = (angle: number, radius: number, z: number) => [
		Math.cos(angle) * radius,
		Math.sin(angle) * radius,
		z
	];
	const arc = (radius: number, from: number, length: number, z: number, weight: number) => {
		const steps = Math.max(6, Math.ceil(length * 14));
		const points: number[] = [];
		for (let i = 0; i <= steps; i++) points.push(...at(from + (i / steps) * length, radius, z));
		strokes.push({ points, weight });
	};

	// The iris: tight bright rings, then looser ones around a dark centre.
	for (const [radius, z, weight, pieces] of [
		[0.13, 0.2, 2, 3],
		[0.165, 0.18, 2, 4],
		[0.2, 0.14, 3, 2],
		[0.3, 0.08, 1, 4],
		[0.35, 0.04, 0, 6]
	]) {
		for (let i = 0; i < pieces; i++) {
			arc(radius * (0.98 + random() * 0.04), random() * 6.3, 2.2 + random() * 3, z, weight);
		}
	}
	// A broad broken band circling everything, wider than it is tall.
	for (let i = 0; i < 150; i++) {
		const from = random() * Math.PI * 2;
		const radius = 1.16 + (random() - 0.5) * 0.13;
		const length = 0.05 + random() ** 2 * 0.5;
		const points: number[] = [];
		for (let step = 0; step <= 8; step++) {
			const [x, y] = at(from + (length * step) / 8, radius, 0);
			points.push(x * 1.12, y * 0.82, (x * x - 0.5) * 0.12);
		}
		strokes.push({ points, weight: i % 9 === 0 ? 4 : i % 4 === 0 ? 2 : i % 3 === 0 ? 3 : 0 });
	}
	// Two latticed arcs either side of it.
	for (const side of [0, Math.PI]) {
		const from = side - 0.7;
		for (const radius of [0.62, 0.66, 0.76]) arc(radius, from, 1.4, -0.05, radius > 0.7 ? 1 : 0);
		for (let i = 0; i <= 30; i++) {
			const angle = from + (i / 30) * 1.4;
			strokes.push({
				points: [...at(angle, 0.62, -0.05), ...at(angle + (i % 2 ? 0.05 : -0.05), 0.76, -0.05)],
				weight: 0
			});
		}
	}
	// Bundles of fine strands from the iris to far outside, plus jagged traces between them.
	for (let bundle = 0; bundle < 11; bundle++) {
		const angle = (bundle / 11) * Math.PI * 2 + random() * 0.35;
		const depth = (random() - 0.5) * 0.9;
		const strands = 3 + Math.floor(random() * 4);
		for (let s = 0; s < strands; s++) {
			const lean = angle + (random() - 0.5) * 0.28;
			const end = 1.3 + random() * 0.9;
			strokes.push({
				points: [...at(angle + (random() - 0.5) * 0.7, 0.21, 0.1), ...at(lean, end, depth)],
				weight: s === 0 ? 1 : 0,
				strand: true
			});
		}
		const jagged: number[] = [];
		let wander = angle + 0.25;
		for (let i = 0; i <= 14; i++) {
			wander += (random() - 0.5) * 0.12;
			jagged.push(...at(wander, 0.18 + i * 0.09, depth * (i / 14)));
		}
		strokes.push({ points: jagged, weight: 0, strand: true });
		// Beads of light riding the strands.
		for (let i = 0; i < 9; i++) {
			const radius = 0.25 + random() * 1.4;
			const bead = angle + (random() - 0.5) * 0.18;
			strokes.push({
				points: [...at(bead, radius, depth / 2), ...at(bead, radius + 0.015, depth / 2)],
				weight: 3,
				strand: true
			});
		}
	}
	return strokes;
}

export type Voice = { strength: number; heard: boolean; since: number };
export const silentVoice = (): Voice => ({ strength: 0, heard: false, since: 0 });

/**
 * Follow the measured speech volume. Browser speech synthesis exposes no audio samples,
 * so if nothing is heard shortly after speech starts, a syllable rhythm stands in.
 */
export function stepVoice(voice: Voice, speaking: boolean, level: number, dt: number): Voice {
	const since = speaking ? voice.since + dt : 0;
	const heard = speaking && (voice.heard || level > 0.004);
	let target = 0;
	if (speaking && heard) {
		target = Math.min(1, Math.pow(Math.max(0, level - 0.008) * 7, 0.8));
	} else if (speaking && since > 0.3) {
		const syllable = Math.abs(Math.sin(since * 11.3));
		const stress = 0.35 + 0.65 * Math.abs(Math.sin(since * 3.7 + 1));
		target = Math.sin(since * 2.1) < -0.9 ? 0 : syllable * stress * 0.85;
	}
	const rate = target > voice.strength ? 26 : 9;
	return {
		strength: voice.strength + (target - voice.strength) * (1 - Math.exp(-rate * dt)),
		heard,
		since
	};
}
