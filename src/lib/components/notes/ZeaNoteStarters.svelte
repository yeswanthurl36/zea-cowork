<script lang="ts">
	// One-click starters: create a note from a Note Studio template, with its icon and cover already set.
	import { goto } from '$app/navigation';
	import { createNoteHandler } from './utils';
	import { TEMPLATES, setNoteStyle, gradientFor } from './zeaNoteStudio';

	export let folderId: string | null = null;
	let busy = '';

	const toText = (html: string) =>
		html
			.replace(/<\/(h\d|p|li|tr)>/g, '\n')
			.replace(/<[^>]+>/g, '')
			.replace(/\n{3,}/g, '\n\n')
			.trim();

	async function start(template: (typeof TEMPLATES)[number]) {
		if (busy) return;
		busy = template.id;
		try {
			const html = template.html();
			const res = await createNoteHandler(template.label, toText(html), html, folderId);
			if (res?.id) {
				setNoteStyle(res.id, { emoji: template.icon, mood: template.mood });
				await goto(`/notes/${res.id}`);
			}
		} finally {
			busy = '';
		}
	}
	async function blank() {
		if (busy) return;
		busy = 'blank';
		try {
			const res = await createNoteHandler(new Date().toISOString().slice(0, 10), '', '', folderId);
			if (res?.id) await goto(`/notes/${res.id}`);
		} finally {
			busy = '';
		}
	}
</script>

<section class="zst" aria-label="Start a note">
	<p class="zst-kicker">✦ Start with Note Studio</p>
	<div class="zst-grid">
		<button type="button" class="zst-card blank" disabled={!!busy} on:click={blank}>
			<span class="zst-cover"><b>＋</b></span>
			<span class="zst-text"><b>Blank note</b><small>Start from nothing</small></span>
		</button>
		{#each TEMPLATES as template}
			<button
				type="button"
				class="zst-card"
				disabled={!!busy}
				aria-busy={busy === template.id}
				on:click={() => start(template)}
			>
				<span class="zst-cover" style:background={gradientFor(template.mood)}
					><i>{template.icon}</i></span
				>
				<span class="zst-text"><b>{template.label}</b><small>{template.detail}</small></span>
			</button>
		{/each}
	</div>
</section>

<style>
	.zst {
		width: min(860px, 100%);
		margin: 26px auto 0;
		padding: 0 16px;
	}
	.zst-kicker {
		margin: 0 0 12px;
		text-align: center;
		font-size: 12px;
		font-weight: 700;
		letter-spacing: 0.06em;
		text-transform: uppercase;
		color: var(--zea-accent, #007aff);
	}
	.zst-grid {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
		gap: 12px;
	}
	.zst-card {
		display: flex;
		flex-direction: column;
		overflow: hidden;
		border-radius: 14px;
		border: 1px solid var(--zea-line, rgba(0, 0, 0, 0.1));
		background: var(--zea-panel, #fff);
		text-align: left;
		transition:
			transform 0.18s ease,
			box-shadow 0.18s ease;
	}
	.zst-card:not(:disabled):hover {
		transform: translateY(-3px);
		box-shadow: 0 16px 32px -18px rgba(0, 0, 0, 0.55);
	}
	.zst-card:disabled {
		opacity: 0.6;
	}
	.zst-card[aria-busy='true'] {
		opacity: 1;
		outline: 2px solid var(--zea-accent, #007aff);
	}
	.zst-cover {
		position: relative;
		display: block;
		height: 58px;
	}
	.zst-cover i {
		position: absolute;
		left: 12px;
		bottom: -14px;
		display: grid;
		place-items: center;
		width: 34px;
		height: 34px;
		border-radius: 10px;
		background: var(--zea-panel, #fff);
		box-shadow: 0 4px 12px -4px rgba(0, 0, 0, 0.4);
		font-style: normal;
		font-size: 18px;
	}
	.blank .zst-cover {
		display: grid;
		place-items: center;
		background: color-mix(in srgb, var(--app-fg, #000) 6%, transparent);
		font-size: 24px;
		color: var(--zea-accent, #007aff);
	}
	.zst-text {
		display: flex;
		flex-direction: column;
		gap: 2px;
		padding: 20px 12px 12px;
		color: var(--app-fg, #1d1d1f);
	}
	.blank .zst-text {
		padding-top: 12px;
	}
	.zst-text b {
		font-size: 13px;
	}
	.zst-text small {
		font-size: 11.5px;
		opacity: 0.65;
	}
	:global(html[data-zea-theme='kali']) .zst-card {
		border-radius: 8px;
		border-color: rgba(77, 155, 255, 0.25);
		background: rgba(9, 16, 24, 0.82);
		font-family: var(--kali-mono, ui-monospace, monospace);
	}
	:global(html[data-zea-theme='kali']) .zst-card:not(:disabled):hover {
		border-color: var(--kali-edge, #2f8cff);
		box-shadow: 0 0 26px -8px rgba(47, 140, 255, 0.7);
	}
	:global(html[data-zea-theme='kali']) .zst-kicker {
		color: #3dd56d;
		font-family: var(--kali-mono, ui-monospace, monospace);
	}
	:global(html[data-zea-theme='kali']) .zst-kicker::before {
		content: '└─$ ';
		color: #3f8cff;
	}
	:global(html[data-zea-theme='kali']) .zst-cover i {
		border-radius: 6px;
		background: #0b141c;
	}
</style>
