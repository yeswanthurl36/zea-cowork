/**
 * Recolours the voice-call hologram for the active Zea theme.
 *
 * The hologram is drawn with fixed amber (the orb) and blue (the room) colours. Rather than
 * threading a palette through every draw call, each canvas context is wrapped so that any colour
 * it is given is shifted on the way in: warm orb colours take the theme's accent hue, and for the
 * Nothing theme the cool room colours lose their colour entirely.
 */
type ThemeName = 'macos' | 'kali' | 'nothing' | string | undefined;

const ACCENT_HUE: Record<string, number> = { macos: 212, kali: 218, nothing: 3 };
const cache = new Map<string, string>();

function parse(color: string): [number, number, number, number] | null {
	const value = color.trim().toLowerCase();
	if (value === 'transparent') return null;
	const rgb = value.match(
		/^rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:[,\s/]+([\d.]+))?\s*\)$/
	);
	if (rgb) return [+rgb[1], +rgb[2], +rgb[3], rgb[4] === undefined ? 1 : +rgb[4]];
	const hex = value.match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/);
	if (hex) {
		const h = hex[1].length === 3 ? hex[1].replace(/./g, (c) => c + c) : hex[1];
		return [
			parseInt(h.slice(0, 2), 16),
			parseInt(h.slice(2, 4), 16),
			parseInt(h.slice(4, 6), 16),
			1
		];
	}
	return null;
}

function toHsl(r: number, g: number, b: number): [number, number, number] {
	r /= 255;
	g /= 255;
	b /= 255;
	const max = Math.max(r, g, b);
	const min = Math.min(r, g, b);
	const l = (max + min) / 2;
	const d = max - min;
	if (d === 0) return [0, 0, l];
	const s = d / (1 - Math.abs(2 * l - 1));
	let h = 0;
	if (max === r) h = ((g - b) / d) % 6;
	else if (max === g) h = (b - r) / d + 2;
	else h = (r - g) / d + 4;
	return [(h * 60 + 360) % 360, s, l];
}

function fromHsl(h: number, s: number, l: number): [number, number, number] {
	const c = (1 - Math.abs(2 * l - 1)) * s;
	const x = c * (1 - Math.abs(((h / 60) % 2) - 1));
	const m = l - c / 2;
	const [r, g, b] =
		h < 60
			? [c, x, 0]
			: h < 120
				? [x, c, 0]
				: h < 180
					? [0, c, x]
					: h < 240
						? [0, x, c]
						: h < 300
							? [x, 0, c]
							: [c, 0, x];
	return [Math.round((r + m) * 255), Math.round((g + m) * 255), Math.round((b + m) * 255)];
}

export function currentTheme(): ThemeName {
	return typeof document === 'undefined' ? undefined : document.documentElement.dataset.zeaTheme;
}

/** Shift one CSS colour for the active theme. Unknown formats pass through unchanged. */
export function shade(color: string, theme: ThemeName = currentTheme()): string {
	const accent = theme ? ACCENT_HUE[theme] : undefined;
	if (accent === undefined) return color;
	const key = `${theme}|${color}`;
	const hit = cache.get(key);
	if (hit) return hit;
	const parsed = parse(color);
	if (!parsed) return color;
	const [r, g, b, a] = parsed;
	let [h, s, l] = toHsl(r, g, b);
	const warm = s > 0.15 && (h < 75 || h > 345);
	if (warm) {
		h = accent;
		if (theme === 'nothing') s = l > 0.8 ? 0 : Math.min(1, s * 0.95);
	} else if (theme === 'nothing') {
		s = 0;
		l = Math.min(1, l * 1.1);
	}
	const [nr, ng, nb] = fromHsl(h, s, l);
	const out = `rgba(${nr}, ${ng}, ${nb}, ${a})`;
	cache.set(key, out);
	return out;
}

const wrapped = new WeakSet<CanvasRenderingContext2D>();

/** Wrap a 2D context so every colour it receives is shifted for the active theme. Safe to call repeatedly. */
export function themed(ctx: CanvasRenderingContext2D): CanvasRenderingContext2D {
	if (wrapped.has(ctx)) return ctx;
	wrapped.add(ctx);
	const proto = Object.getPrototypeOf(ctx);
	for (const key of ['fillStyle', 'strokeStyle', 'shadowColor'] as const) {
		const descriptor = Object.getOwnPropertyDescriptor(proto, key);
		if (!descriptor?.get || !descriptor.set) continue;
		Object.defineProperty(ctx, key, {
			configurable: true,
			get: () => descriptor.get!.call(ctx),
			set: (value) => descriptor.set!.call(ctx, typeof value === 'string' ? shade(value) : value)
		});
	}
	for (const method of ['createRadialGradient', 'createLinearGradient'] as const) {
		const original = (ctx[method] as (...args: number[]) => CanvasGradient).bind(ctx);
		(ctx as any)[method] = (...args: number[]) => {
			const gradient = original(...args);
			const add = gradient.addColorStop.bind(gradient);
			gradient.addColorStop = (offset: number, color: string) => add(offset, shade(color));
			return gradient;
		};
	}
	return ctx;
}
