import type { SourceArtifact } from './sourceArtifacts';
import type { WebsiteProject } from './websiteProject';

/** Stable identities distinguish imported project baseline from subsequent replies. */
export function artifactIdentity(item: SourceArtifact): string {
	return JSON.stringify([item.messageId ?? '', item.type, item.filename ?? '', item.content]);
}
export function mergeImportedArtifacts(
	imported: SourceArtifact[],
	chat: SourceArtifact[],
	baseline: Set<string>
): SourceArtifact[] {
	if (!imported.length) return chat;
	return [
		...imported,
		...chat.filter(
			(item) =>
				item.type === 'source' && item.complete !== false && !baseline.has(artifactIdentity(item))
		)
	];
}
/** Only completed files participate in a live project; partial streaming never triggers a build. */
export function completedArtifacts(items: SourceArtifact[]): SourceArtifact[] {
	return items.filter((item) => item.complete !== false);
}
export function websiteRevision(project: WebsiteProject | undefined): string {
	if (!project) return '';
	return JSON.stringify([
		Object.entries(project.files).sort(([a], [b]) => a.localeCompare(b)),
		Object.entries(project.routes).sort(([a], [b]) => a.localeCompare(b))
	]);
}
