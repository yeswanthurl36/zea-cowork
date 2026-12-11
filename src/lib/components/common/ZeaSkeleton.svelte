<script lang="ts">
	/** Shimmering placeholder blocks shown while content loads. */
	export let rows = 3;
	export let label = 'Loading';
</script>

<div class="zea-skeleton" role="status" aria-busy="true" aria-label={label}>
	<div class="bar title"></div>
	{#each Array(rows) as _, i}
		<div class="bar" style:width={`${92 - i * 14}%`}></div>
	{/each}
</div>

<style>
	.zea-skeleton {
		display: flex;
		flex-direction: column;
		gap: 12px;
		padding: 12px 0;
	}
	.bar {
		height: 14px;
		border-radius: 8px;
		background: linear-gradient(
			100deg,
			color-mix(in srgb, currentColor 8%, transparent) 30%,
			color-mix(in srgb, currentColor 17%, transparent) 50%,
			color-mix(in srgb, currentColor 8%, transparent) 70%
		);
		background-size: 220% 100%;
		animation: shimmer 1.4s ease-in-out infinite;
	}
	.bar.title {
		width: 38%;
		height: 22px;
		border-radius: 10px;
	}
	@keyframes shimmer {
		from {
			background-position: 120% 0;
		}
		to {
			background-position: -120% 0;
		}
	}
	:global(html[data-zea-motion='off']) .bar,
	:global(html[data-zea-perf='on']) .bar {
		animation: none;
	}
	@media (prefers-reduced-motion: reduce) {
		.bar {
			animation: none;
		}
	}
</style>
