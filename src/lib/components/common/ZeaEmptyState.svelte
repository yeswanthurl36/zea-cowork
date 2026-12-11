<script lang="ts">
	/** A friendly empty page: an icon tile, a title and a hint, with room for an action. */
	export let icon:
		| 'models'
		| 'knowledge'
		| 'prompts'
		| 'skills'
		| 'tools'
		| 'notes'
		| 'files'
		| 'reports'
		| 'tasks' = 'notes';
	export let title = '';
	export let hint = '';
	export let compact = false;

	// 24x24 stroke paths, one per kind.
	const PATHS: Record<string, string[]> = {
		models: ['M12 3 4 7.5v9L12 21l8-4.5v-9L12 3Z', 'M4 7.5 12 12l8-4.5', 'M12 12v9'],
		knowledge: [
			'M5 4.5A1.5 1.5 0 0 1 6.5 3H19v15H6.5A1.5 1.5 0 0 0 5 19.5v-15Z',
			'M5 19.5A1.5 1.5 0 0 0 6.5 21H19v-3'
		],
		prompts: [
			'M4 5.5A1.5 1.5 0 0 1 5.5 4h13A1.5 1.5 0 0 1 20 5.5v9a1.5 1.5 0 0 1-1.5 1.5H10l-4 4v-4H5.5A1.5 1.5 0 0 1 4 14.5v-9Z',
			'M8 9h8M8 12h5'
		],
		skills: [
			'M12 3.5 13.9 9l5.6 1.9-5.6 1.9L12 18.5l-1.9-5.7L4.5 10.9 10.1 9 12 3.5Z',
			'M18.5 16.5v3M17 18h3'
		],
		tools: ['M14.5 6.5a4 4 0 0 0 4.9 4.9l-8.8 8.8a2.1 2.1 0 0 1-3-3l8.8-8.8a4 4 0 0 0-1.9-1.9Z'],
		notes: ['M6 3.5h8l4 4v13H6v-17Z', 'M14 3.5v4h4', 'M9 12h6M9 15.5h6'],
		files: [
			'M3.5 6.5A1.5 1.5 0 0 1 5 5h4l2 2.5h8A1.5 1.5 0 0 1 20.5 9v8.5A1.5 1.5 0 0 1 19 19H5a1.5 1.5 0 0 1-1.5-1.5v-11Z'
		],
		reports: [
			'M7 4h10a1 1 0 0 1 1 1v15H6V5a1 1 0 0 1 1-1Z',
			'M9 4V3h6v1',
			'M9 10h6M9 13.5h6M9 17h3'
		],
		tasks: ['M5 12.5 9.5 17 19 7', 'M4 4.5h16v15H4z']
	};
</script>

<div class="zea-empty" class:compact role="status">
	<div class="tile" aria-hidden="true">
		<svg
			viewBox="0 0 24 24"
			fill="none"
			stroke="currentColor"
			stroke-width="1.6"
			stroke-linecap="round"
			stroke-linejoin="round"
		>
			{#each PATHS[icon] ?? PATHS.notes as path}<path d={path} />{/each}
		</svg>
	</div>
	<div class="title">{title}</div>
	{#if hint}<div class="hint">{hint}</div>{/if}
	<slot />
</div>

<style>
	.zea-empty {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 6px;
		max-width: 340px;
		margin: 0 auto;
		padding: 36px 16px;
		text-align: center;
		color: var(--app-fg, inherit);
	}
	.zea-empty.compact {
		padding: 18px 12px;
	}
	.tile {
		display: grid;
		place-items: center;
		width: 56px;
		height: 56px;
		margin-bottom: 6px;
		border-radius: 17px;
		color: var(--zea-accent, #007aff);
		background:
			radial-gradient(
				90% 90% at 20% 10%,
				color-mix(in srgb, var(--zea-accent, #007aff) 22%, transparent),
				transparent 70%
			),
			color-mix(in srgb, var(--zea-panel, #fff) 70%, transparent);
		box-shadow:
			0 0 0 0.5px var(--zea-line, rgba(0, 0, 0, 0.12)),
			0 8px 20px -12px var(--zea-accent, #007aff),
			inset 0 1px 0 rgba(255, 255, 255, 0.5);
		animation: float-in 0.45s cubic-bezier(0.2, 0.9, 0.3, 1.2) both;
	}
	.compact .tile {
		width: 42px;
		height: 42px;
		border-radius: 13px;
	}
	.tile svg {
		width: 26px;
		height: 26px;
	}
	.compact .tile svg {
		width: 20px;
		height: 20px;
	}
	.title {
		font-size: 15px;
		font-weight: 600;
		letter-spacing: -0.01em;
	}
	.compact .title {
		font-size: 13px;
	}
	.hint {
		font-size: 12.5px;
		line-height: 1.5;
		color: var(--mac-secondary, color-mix(in srgb, currentColor 62%, transparent));
	}
	@keyframes float-in {
		from {
			opacity: 0;
			transform: translateY(6px) scale(0.94);
		}
		to {
			opacity: 1;
			transform: none;
		}
	}
	:global(html[data-zea-motion='off']) .tile,
	:global(html[data-zea-perf='on']) .tile {
		animation: none;
	}
	@media (prefers-reduced-motion: reduce) {
		.tile {
			animation: none;
		}
	}
</style>
