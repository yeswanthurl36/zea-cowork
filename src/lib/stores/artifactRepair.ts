import { writable } from 'svelte/store';
export type ArtifactRepairContext = { summary: string; updatedAt: number };
export const artifactRepairContexts = writable<Record<string, ArtifactRepairContext>>({});
export function setArtifactRepairContext(chatId: string, summary: string) {
	if (!chatId) return;
	artifactRepairContexts.update((current) => {
		const next = { ...current };
		if (summary.trim()) next[chatId] = { summary: summary.slice(0, 8000), updatedAt: Date.now() };
		else delete next[chatId];
		return next;
	});
}
export function isArtifactRepairIntent(text: string): boolean {
	return (
		/\b(fix|repair|solve|resolve|correct|debug|patch)\b/i.test(text) &&
		/\b(error|issue|bug|artifact|code|file|website|page|preview|this|it|problem|syntax|crash|dependency)\b/i.test(
			text
		)
	);
}
