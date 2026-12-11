import type { WebsiteProject } from './websiteProject';

export type WebsiteImageSlot = { source: string; description: string };
export type WebsiteAsset = { slot: string; id: string; content_type: string; size?: number };

/** Find literal image placeholders only. Never fetch or send the original URL to a provider. */
export function findWebsiteImageSlots(project: WebsiteProject): WebsiteImageSlot[] {
	const slots = new Map<string, WebsiteImageSlot>();
	for (const source of Object.values(project.files)) {
		for (const match of source.matchAll(
			/['"]((?:https?:\/\/|\/(?:images|img|assets)\/|\.\.?\/)[^'"\s<>]{1,1000})['"]/g
		)) {
			const ref = match[1];
			const prefix = source.slice(Math.max(0, match.index - 100), match.index);
			if (
				!/\.(?:png|jpe?g|webp|gif|avif)(?:[?#]|$)/i.test(ref) &&
				!/\b(?:src|image|imageUrl|thumbnail|poster|backgroundImage)\s*[:=]\s*\{?\s*$/i.test(
					prefix
				) &&
				!/^https:\/\/images\.unsplash\.com\//i.test(ref)
			)
				continue;
			if (slots.has(ref)) continue;
			const lineStart = source.lastIndexOf('\n', match.index) + 1;
			const lineEnd = source.indexOf('\n', match.index);
			const line = source.slice(lineStart, lineEnd === -1 ? undefined : lineEnd);
			const name = line.match(/\b(?:name|title|alt)\s*[:=]\s*['"]([^'"<>]{2,100})['"]/i)?.[1];
			const basename = ref
				.split(/[?#]/)[0]
				.split('/')
				.pop()
				?.replace(/\.[a-z]+$/i, '')
				.replace(/[-_]/g, ' ');
			const label =
				name ||
				(basename && !/^photo\s\d|^\d|^https?/i.test(basename)
					? basename
					: 'website product or feature illustration');
			slots.set(ref, { source: ref, description: label.slice(0, 100) });
		}
		// CSS url() with or without quotes.
		for (const match of source.matchAll(
			/url\(\s*['"]?((?:https?:\/\/|\/(?:images|img|assets)\/)[^\s'"()<>]{1,1000})['"]?\s*\)/g
		)) {
			if (
				!/\.(?:png|jpe?g|webp|gif|avif)(?:[?#]|$)/i.test(match[1]) &&
				!/(?:background|background-image)\s*:[^;{}]*$/i.test(
					source.slice(Math.max(0, match.index - 120), match.index)
				)
			)
				continue;
			if (!slots.has(match[1]))
				slots.set(match[1], { source: match[1], description: 'website background or banner' });
		}
	}
	return [...slots.values()].slice(0, 12);
}

export async function websiteSlotId(source: string): Promise<string> {
	const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(source));
	return Array.from(new Uint8Array(bytes), (b) => b.toString(16).padStart(2, '0')).join('');
}

export function replaceWebsiteImages(
	project: WebsiteProject,
	replacements: Map<string, string>
): WebsiteProject {
	const refs = [...replacements.keys()].sort((a, b) => b.length - a.length);
	const files = Object.fromEntries(
		Object.entries(project.files).map(([name, original]) => {
			let code = original;
			// Replacements are image data URLs or controlled relative export paths, not executable code.
			for (const ref of refs) code = code.split(ref).join(replacements.get(ref)!);
			return [name, code];
		})
	);
	return { ...project, files };
}

export function websiteAssetExtension(mime: string): string | undefined {
	return (
		{ 'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp' } as Record<string, string>
	)[mime];
}
