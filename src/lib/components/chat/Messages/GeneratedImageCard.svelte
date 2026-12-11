<script lang="ts">
	import Image from '$lib/components/common/Image.svelte';
	import Photo from '$lib/components/icons/Photo.svelte';

	export let pending = false;
	export let src = '';
	export let alt = 'Generated image';
</script>

<div class="zea-image-card my-2 max-w-full">
	{#if pending}
		<div class="generation-canvas" role="status" aria-live="polite" aria-label="Generating image">
			<div class="glow glow-one"></div>
			<div class="glow glow-two"></div>
			<div class="scan"></div>
			<div class="generation-caption">
				<div class="generation-symbol"><Photo className="size-6" strokeWidth="1.5" /></div>
				<div class="text-sm font-medium">Creating your image</div>
				<div class="text-xs opacity-65">Bringing your idea to life</div>
				<div class="generation-dots" aria-hidden="true">
					<span></span><span></span><span></span>
				</div>
			</div>
		</div>
	{:else if src}
		<div class="image-result">
			<Image
				{src}
				{alt}
				className="block max-w-full rounded-xl focus-visible:outline-2"
				imageClassName="block w-auto max-w-full max-h-[min(58vh,520px)] object-contain rounded-xl"
			/>
		</div>
	{/if}
</div>

<style>
	.zea-image-card {
		width: fit-content;
		max-width: min(100%, 36rem);
	}
	.generation-canvas {
		position: relative;
		display: grid;
		place-items: center;
		overflow: hidden;
		width: min(30rem, 75vw);
		max-width: 100%;
		height: min(24rem, 48vh);
		min-height: 10rem;
		isolation: isolate;
		border-radius: 1rem;
		background: #0b1c2c;
		color: #d8eaf6;
		border: 1px solid rgba(112, 183, 150, 0.18);
	}
	.glow {
		position: absolute;
		width: 65%;
		height: 85%;
		border-radius: 50%;
		filter: blur(44px);
		opacity: 0.55;
		z-index: -1;
		animation: drift 8s ease-in-out infinite alternate;
	}
	.glow-one {
		background: #2676a5;
		top: -25%;
		left: -15%;
	}
	.glow-two {
		background: #c27a2e;
		bottom: -20%;
		right: -20%;
		animation-delay: -4s;
	}
	.scan {
		position: absolute;
		inset: 0;
		z-index: -1;
		background: linear-gradient(
			110deg,
			transparent 30%,
			rgba(231, 255, 239, 0.12) 50%,
			transparent 70%
		);
		transform: translateX(-100%);
		animation: sweep 3.5s ease-in-out infinite;
	}
	.generation-caption {
		display: flex;
		align-items: center;
		flex-direction: column;
		gap: 0.5rem;
		padding: 1rem;
		text-align: center;
	}
	.generation-symbol {
		display: grid;
		place-items: center;
		width: 3rem;
		height: 3rem;
		border-radius: 1rem;
		background: rgba(220, 255, 241, 0.09);
		border: 1px solid rgba(220, 255, 241, 0.18);
		animation: breathe 2.4s ease-in-out infinite;
	}
	.generation-dots {
		display: flex;
		gap: 0.4rem;
		padding-top: 0.4rem;
	}
	.generation-dots span {
		width: 0.35rem;
		height: 0.35rem;
		border-radius: 50%;
		background: #b9e1c9;
		animation: breathe 1.8s infinite;
	}
	.generation-dots span:nth-child(2) {
		animation-delay: 0.2s;
	}
	.generation-dots span:nth-child(3) {
		animation-delay: 0.4s;
	}
	.image-result {
		max-width: 100%;
		overflow: hidden;
		border-radius: 0.8rem;
		animation: reveal 0.45s ease-out both;
	}
	.image-result :global(.group) {
		max-width: 100%;
	}
	@keyframes drift {
		to {
			transform: translate(35%, 20%) scale(1.25);
		}
	}
	@keyframes sweep {
		to {
			transform: translateX(100%);
		}
	}
	@keyframes breathe {
		0%,
		100% {
			opacity: 0.5;
		}
		50% {
			opacity: 1;
		}
	}
	@keyframes reveal {
		from {
			opacity: 0;
			transform: translateY(5px);
		}
		to {
			opacity: 1;
			transform: translateY(0);
		}
	}
	:global(html[data-zea-motion='off']) .glow,
	:global(html[data-zea-motion='off']) .scan,
	:global(html[data-zea-motion='off']) .generation-symbol,
	:global(html[data-zea-motion='off']) .generation-dots span,
	:global(html[data-zea-motion='off']) .image-result {
		animation: none;
	}
	@media (prefers-reduced-motion: reduce) {
		.glow,
		.scan,
		.generation-symbol,
		.generation-dots span,
		.image-result {
			animation: none;
		}
	}
</style>
