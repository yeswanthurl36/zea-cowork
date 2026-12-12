/**
 * Theme backdrops for the voice-call hologram. The original 3D room is kept for themes without
 * their own; macOS, Kali and Nothing each get a background that matches the rest of the interface.
 * Returns true when it painted a backdrop (so the room is skipped).
 */
type Context = CanvasRenderingContext2D;

function blob(ctx: Context, x: number, y: number, radius: number, colour: string) {
	const g = ctx.createRadialGradient(x, y, 0, x, y, radius);
	g.addColorStop(0, colour);
	g.addColorStop(1, 'rgba(0, 0, 0, 0)');
	ctx.fillStyle = g;
	ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2);
}

/** A macOS "Big Sur / Monterey" style wallpaper: flowing violet, magenta and blue ribbons. */
function macos(ctx: Context, w: number, h: number, cx: number, cy: number, r: number) {
	const base = ctx.createLinearGradient(0, 0, w, h);
	base.addColorStop(0, '#1b1450');
	base.addColorStop(0.5, '#3a1a7a');
	base.addColorStop(1, '#14103a');
	ctx.fillStyle = base;
	ctx.fillRect(0, 0, w, h);

	// Flowing ribbons rising from the bottom, each a filled wave with its own gradient.
	const ribbon = (y: number, amp: number, phase: number, top: string, bottom: string) => {
		const g = ctx.createLinearGradient(0, y - amp, 0, h);
		g.addColorStop(0, top);
		g.addColorStop(1, bottom);
		ctx.beginPath();
		ctx.moveTo(0, h);
		ctx.lineTo(0, y);
		for (let i = 0; i <= 24; i++) {
			const t = i / 24;
			const x = t * w;
			ctx.lineTo(
				x,
				y +
					Math.sin(t * Math.PI * 2 + phase) * amp +
					Math.sin(t * Math.PI * 4 + phase * 1.7) * amp * 0.35
			);
		}
		ctx.lineTo(w, h);
		ctx.closePath();
		ctx.fillStyle = g;
		ctx.fill();
	};
	ribbon(h * 0.58, h * 0.07, 0.4, 'rgba(255, 70, 160, 0.55)', 'rgba(120, 40, 200, 0.05)');
	ribbon(h * 0.68, h * 0.06, 2.2, 'rgba(120, 90, 255, 0.6)', 'rgba(30, 20, 120, 0.1)');
	ribbon(h * 0.8, h * 0.05, 4.1, 'rgba(40, 170, 255, 0.55)', 'rgba(10, 30, 120, 0.2)');
	ribbon(h * 0.9, h * 0.035, 1.1, 'rgba(0, 120, 255, 0.5)', 'rgba(5, 10, 60, 0.4)');

	// Light bloom behind the orb and a soft top glow.
	const bloom = (x: number, y: number, radius: number, colour: string) => {
		const g = ctx.createRadialGradient(x, y, 0, x, y, radius);
		g.addColorStop(0, colour);
		g.addColorStop(1, 'rgba(0, 0, 0, 0)');
		ctx.fillStyle = g;
		ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2);
	};
	bloom(cx, cy, r * 2.6, 'rgba(90, 120, 255, 0.28)');
	bloom(w * 0.15, h * 0.05, r * 3, 'rgba(255, 90, 190, 0.22)');
	bloom(w * 0.9, h * 0.1, r * 3, 'rgba(60, 160, 255, 0.2)');
}

/** Kali: a near-black terminal with a perspective grid, scanlines and faint data columns. */
function kali(ctx: Context, w: number, h: number, cx: number, cy: number, r: number) {
	ctx.fillStyle = '#05080d';
	ctx.fillRect(0, 0, w, h);
	blob(ctx, cx, cy, r * 3, 'rgba(40, 110, 220, 0.16)');
	// Perspective floor grid.
	const horizon = cy + r * 0.95;
	ctx.strokeStyle = 'rgba(77, 155, 255, 0.2)';
	ctx.lineWidth = Math.max(1, r * 0.006);
	for (let i = -14; i <= 14; i++) {
		ctx.beginPath();
		ctx.moveTo(cx + i * r * 0.18, horizon);
		ctx.lineTo(cx + i * r * 1.1, h);
		ctx.stroke();
	}
	for (let i = 1; i <= 9; i++) {
		const y = horizon + (h - horizon) * (i / 9) ** 1.7;
		ctx.beginPath();
		ctx.moveTo(0, y);
		ctx.lineTo(w, y);
		ctx.stroke();
	}
	// Scanlines.
	ctx.fillStyle = 'rgba(77, 155, 255, 0.035)';
	for (let y = 0; y < h; y += 4) ctx.fillRect(0, y, w, 1);
	// Sparse data columns in the upper half.
	ctx.fillStyle = 'rgba(61, 213, 109, 0.22)';
	const step = Math.max(10, r * 0.12);
	let seed = 7;
	const next = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
	for (let x = step; x < w; x += step * 2.4) {
		const len = Math.floor(next() * 9) + 2;
		const top = next() * horizon * 0.6;
		for (let i = 0; i < len; i++) ctx.fillRect(x, top + i * step * 0.7, step * 0.35, step * 0.35);
	}
}

/** Nothing: pure black with a dot-matrix field that brightens towards the orb. */
function nothing(ctx: Context, w: number, h: number, cx: number, cy: number, r: number) {
	ctx.fillStyle = '#000';
	ctx.fillRect(0, 0, w, h);
	const step = Math.max(12, Math.round(r * 0.17));
	const reach = Math.max(w, h) * 0.6;
	for (let y = step / 2; y < h; y += step) {
		for (let x = step / 2; x < w; x += step) {
			const d = Math.hypot(x - cx, y - cy);
			const near = Math.max(0, 1 - d / reach);
			ctx.fillStyle = `rgba(255, 255, 255, ${0.07 + near * 0.28})`;
			ctx.beginPath();
			ctx.arc(x, y, Math.max(1, step * 0.07), 0, Math.PI * 2);
			ctx.fill();
		}
	}
	// A thin ring of red dots around the orb, like a Glyph interface.
	const ring = r * 1.62;
	const dots = 72;
	for (let i = 0; i < dots; i++) {
		const a = (i / dots) * Math.PI * 2;
		ctx.fillStyle = i % 6 === 0 ? 'rgba(255, 42, 31, 0.9)' : 'rgba(255, 255, 255, 0.22)';
		ctx.beginPath();
		ctx.arc(
			cx + Math.cos(a) * ring,
			cy + Math.sin(a) * ring,
			Math.max(1.4, r * 0.012),
			0,
			Math.PI * 2
		);
		ctx.fill();
	}
}

export function paintBackdrop(
	ctx: Context,
	theme: string | undefined,
	w: number,
	h: number,
	cx: number,
	cy: number,
	r: number
): boolean {
	if (theme === 'macos') macos(ctx, w, h, cx, cy, r);
	else if (theme === 'kali') kali(ctx, w, h, cx, cy, r);
	else if (theme === 'nothing') nothing(ctx, w, h, cx, cy, r);
	else return false;
	return true;
}
