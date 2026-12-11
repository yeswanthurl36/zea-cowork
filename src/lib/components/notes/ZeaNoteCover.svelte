<script lang="ts">
	// The note's cover banner and icon, chosen in Note Studio. Nothing is shown until one is picked.
	import { noteStyles, styleFor, gradientFor } from './zeaNoteStudio';
	export let noteId: string;
	$: style = styleFor($noteStyles, noteId);
</script>

{#if style.mood !== 'none' || style.emoji}
	<div class="znc" class:bare={style.mood === 'none'}>
		{#if style.mood !== 'none'}
			<div class="znc-band" style:background={gradientFor(style.mood)}>
				<span class="znc-shine"></span>
			</div>
		{/if}
		{#if style.emoji}
			<div class="znc-icon" aria-hidden="true">{style.emoji}</div>
		{/if}
	</div>
{/if}

<style>
	.znc {
		position: relative;
		margin: 6px 4px 22px;
	}
	.znc.bare {
		margin-bottom: 4px;
	}
	.znc-band {
		position: relative;
		height: 112px;
		border-radius: 14px;
		overflow: hidden;
		box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.12);
	}
	.znc-shine {
		position: absolute;
		inset: 0;
		background:
			radial-gradient(60% 120% at 15% 0%, rgba(255, 255, 255, 0.35), transparent 60%),
			radial-gradient(40% 80% at 90% 100%, rgba(0, 0, 0, 0.25), transparent 70%);
		mix-blend-mode: soft-light;
	}
	.znc-icon {
		position: absolute;
		left: 18px;
		bottom: -24px;
		display: grid;
		place-items: center;
		width: 56px;
		height: 56px;
		border-radius: 14px;
		background: var(--zea-panel, #fff);
		box-shadow:
			0 8px 22px -8px rgba(0, 0, 0, 0.45),
			0 0 0 1px var(--zea-line, rgba(0, 0, 0, 0.08));
		font-size: 32px;
		line-height: 1;
	}
	.znc.bare .znc-icon {
		position: static;
		margin-left: 14px;
		box-shadow: none;
		background: transparent;
		font-size: 44px;
		width: auto;
		height: auto;
		justify-content: start;
	}
	:global(html[data-zea-theme='kali']) .znc-band {
		border-radius: 8px;
		box-shadow:
			inset 0 0 0 1px rgba(47, 140, 255, 0.45),
			0 0 26px -10px rgba(47, 140, 255, 0.7);
	}
	:global(html[data-zea-theme='kali']) .znc-icon {
		border-radius: 8px;
	}
	@media (max-width: 640px) {
		.znc-band {
			height: 84px;
		}
	}
</style>
