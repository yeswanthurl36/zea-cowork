import { writable, get } from 'svelte/store';
import { theme as appTheme } from '$lib/stores';
import { setTheme } from '$lib/utils/theme';
import type { CoreState } from '$lib/components/home/zeaCoreState';
export type CommandTelemetry = {
	state: CoreState;
	model: string;
	chatId: string;
	taskCount: number;
	contextTokens: number | null;
	artifactCount: number;
	visible: boolean;
	hasConversation: boolean;
	audioLevel?: number;
};
export const emptyCommandTelemetry: CommandTelemetry = {
	state: 'ready',
	model: '',
	chatId: '',
	taskCount: 0,
	contextTokens: null,
	artifactCount: 0,
	visible: false,
	hasConversation: false
};
export const zeaTelemetry = writable<CommandTelemetry>(emptyCommandTelemetry);
export const zeaPaletteOpen = writable(false);
export const zeaMapOpen = writable(false);
export const zeaAssistantOpen = writable(false);
// Bumped when settings or reminders change so the companion re-checks at once.
export const zeaRemindersChanged = writable(0);
export const zeaMapEvents = writable<import('$lib/components/chat/zeaActivity').ActivityEvent[]>(
	[]
);
export type ZeaTheme = 'macos' | 'kali' | 'nothing';
export const zeaThemes: ZeaTheme[] = ['macos', 'kali', 'nothing'];
export const zeaThemeName = (theme: ZeaTheme) =>
	theme === 'kali' ? 'Zea Kali Linux' : theme === 'nothing' ? 'Zea Nothing' : 'Zea macOS';
function readTheme(): ZeaTheme {
	try {
		const value = localStorage.getItem('zeaTheme') as ZeaTheme;
		return zeaThemes.includes(value) ? value : 'macos';
	} catch {
		return 'macos';
	}
}
export const zeaTheme = writable<ZeaTheme>(readTheme());
export function setZeaTheme(theme: ZeaTheme) {
	if (!zeaThemes.includes(theme)) return;
	zeaTheme.set(theme);
	if (typeof document !== 'undefined') {
		document.documentElement.dataset.zeaTheme = theme;
		try {
			localStorage.setItem('zeaTheme', theme);
		} catch {}
		if (theme === 'kali' && get(appTheme) !== 'dark' && get(appTheme) !== 'her') setTheme('dark');
	}
}
function savedBool(key: string, defaultValue: boolean) {
	try {
		const saved = typeof window !== 'undefined' ? localStorage.getItem(key) : null;
		return saved === null ? defaultValue : saved === 'true';
	} catch {
		return defaultValue;
	}
}
function preference(key: string, defaultValue: boolean) {
	const value = writable(savedBool(key, defaultValue));
	return {
		subscribe: value.subscribe,
		set(next: boolean) {
			value.set(next);
			try {
				localStorage.setItem(key, String(next));
			} catch {}
		},
		update(fn: (value: boolean) => boolean) {
			value.update((old) => {
				const next = fn(old);
				try {
					localStorage.setItem(key, String(next));
				} catch {}
				return next;
			});
		}
	};
}
export const zeaCommandMode = preference('zeaCommandMode', true);
export const zeaSoundEnabled = preference('zeaCommandSound', false);
export const zeaCompanionMinimized = preference('zeaCompanionMinimized', false);
export function closeCommandPalette() {
	zeaPaletteOpen.set(false);
}

// Appearance choices beyond the theme: glass strength, accent colour and performance mode.
export type ZeaGlass = 'solid' | 'subtle' | 'standard' | 'vivid';
export const zeaGlassLevels: ZeaGlass[] = ['solid', 'subtle', 'standard', 'vivid'];
export type ZeaAccent =
	| 'blue'
	| 'purple'
	| 'pink'
	| 'red'
	| 'orange'
	| 'yellow'
	| 'green'
	| 'graphite';
export const zeaAccents: ZeaAccent[] = [
	'blue',
	'purple',
	'pink',
	'red',
	'orange',
	'yellow',
	'green',
	'graphite'
];
export type ZeaPerformance = 'off' | 'auto' | 'on';
export const zeaPerformanceModes: ZeaPerformance[] = ['off', 'auto', 'on'];
function storedChoice<T extends string>(key: string, values: T[], fallback: T): T {
	try {
		const value = localStorage.getItem(key) as T;
		return values.includes(value) ? value : fallback;
	} catch {
		return fallback;
	}
}
export const zeaGlass = writable<ZeaGlass>(storedChoice('zeaGlass', zeaGlassLevels, 'standard'));
export const zeaAccent = writable<ZeaAccent>(storedChoice('zeaAccent', zeaAccents, 'blue'));
export const zeaPerformance = writable<ZeaPerformance>(
	storedChoice('zeaPerformance', zeaPerformanceModes, 'off')
);
export const zeaAppearanceOpen = writable(false);
/** Devices that are likely to struggle with blur and animation. */
export const isLowEndDevice = () =>
	typeof navigator !== 'undefined' &&
	((navigator.hardwareConcurrency ?? 8) <= 4 || ((navigator as any).deviceMemory ?? 8) <= 4);
function remember(key: string, value: string) {
	try {
		localStorage.setItem(key, value);
	} catch {}
}
export function setZeaGlass(level: ZeaGlass) {
	if (!zeaGlassLevels.includes(level)) return;
	zeaGlass.set(level);
	document.documentElement.dataset.zeaGlass = level;
	remember('zeaGlass', level);
}
export function setZeaAccent(accent: ZeaAccent) {
	if (!zeaAccents.includes(accent)) return;
	zeaAccent.set(accent);
	document.documentElement.dataset.zeaAccent = accent;
	remember('zeaAccent', accent);
}
/** Performance mode switches off blur and animation. It borrows the motion and effect settings without overwriting them. */
export function applyPerformance(mode: ZeaPerformance) {
	const root = document.documentElement;
	const on = mode === 'on' || (mode === 'auto' && isLowEndDevice());
	root.dataset.zeaPerf = on ? 'on' : 'off';
	let motion = 'on',
		intensity = 'full';
	try {
		motion = localStorage.getItem('zeaMotion') === 'off' ? 'off' : 'on';
		intensity = localStorage.getItem('zeaIntensity') === 'subtle' ? 'subtle' : 'full';
	} catch {}
	root.dataset.zeaMotion = on ? 'off' : motion;
	root.dataset.zeaIntensity = on ? 'subtle' : intensity;
}
export function setZeaPerformance(mode: ZeaPerformance) {
	if (!zeaPerformanceModes.includes(mode)) return;
	zeaPerformance.set(mode);
	remember('zeaPerformance', mode);
	applyPerformance(mode);
}
export function resetZeaAppearance() {
	setZeaTheme('macos');
	setZeaGlass('standard');
	setZeaAccent('blue');
	setZeaPerformance('off');
}
