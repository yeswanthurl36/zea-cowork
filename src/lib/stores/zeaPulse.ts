import { writable } from 'svelte/store';

export type PulseTarget = {
	sender: string;
	channel: string;
	path: string;
};

// The message the analytics card was opened from (null = card closed).
export const pulseCard = writable<PulseTarget | null>(null);

// Messages surfaced by the popups this session, so the analytics card can summarise them.
export const pulseStats = writable<{ total: number; channels: Record<string, number> }>({
	total: 0,
	channels: {}
});

export const recordPulse = (channel: string) =>
	pulseStats.update((stats) => ({
		total: stats.total + 1,
		channels: { ...stats.channels, [channel]: (stats.channels[channel] ?? 0) + 1 }
	}));
