<script lang="ts">
	import { createEventDispatcher, getContext, onMount } from 'svelte';
	import { WEBUI_API_BASE_URL } from '$lib/constants';
	import { settings, isLastActiveTab } from '$lib/stores';
	import { playNotificationSound } from '$lib/utils/audio';

	const i18n: any = getContext('i18n');
	const dispatch = createEventDispatcher();

	export let sender = '';
	export let senderId = '';
	export let channel = '';
	export let content = '';
	export let onOpen: () => void = () => {};

	let imageFailed = false;
	$: initial = (sender || '?').trim().charAt(0).toUpperCase();

	const open = () => {
		onOpen();
		dispatch('closeToast');
	};

	onMount(() => {
		if (($settings?.notificationSound ?? true) && $isLastActiveTab) {
			void playNotificationSound($settings?.notificationSoundType);
		}
	});
</script>

<div
	role="button"
	tabindex="0"
	data-toast-custom
	class="zp-pill"
	aria-label={$i18n.t('Show usage analytics')}
	on:click={open}
	on:keydown={(e) => {
		if (e.target !== e.currentTarget) return;
		if (e.key === 'Enter' || e.key === ' ') {
			e.preventDefault();
			open();
		}
	}}
>
	<span class="zp-avatar">
		{#if senderId && !imageFailed}
			<img
				src={`${WEBUI_API_BASE_URL}/users/${senderId}/profile/image`}
				alt=""
				on:error={() => (imageFailed = true)}
			/>
		{:else}
			{initial}
		{/if}
	</span>
	<span class="zp-text">
		<span class="zp-head"
			><span class="zp-sender">{sender || $i18n.t('Message')}</span>{#if channel}<span
					class="zp-channel">#{channel}</span
				>{/if}</span
		>
		<span class="zp-body">{content}</span>
	</span>
	<span class="zp-chart" aria-hidden="true">
		<i></i><i></i><i></i>
	</span>
	<button
		type="button"
		class="zp-close"
		aria-label={$i18n.t('Dismiss notification')}
		on:click|stopPropagation={() => dispatch('closeToast')}>×</button
	>
</div>

<style>
	.zp-pill {
		--zp-fg: #1d1d1f;
		--zp-dim: #6e6e73;
		--zp-chip: rgba(0, 0, 0, 0.06);
		--zp-accent: #0a84ff;
		display: flex;
		align-items: center;
		gap: 0.6rem;
		margin: -1px;
		padding: 0.5rem 0.55rem 0.5rem 0.5rem;
		border-radius: 1rem;
		cursor: pointer;
		user-select: none;
		color: var(--zp-fg);
		background: rgba(255, 255, 255, 0.82);
		-webkit-backdrop-filter: saturate(180%) blur(22px);
		backdrop-filter: saturate(180%) blur(22px);
		box-shadow:
			0 8px 28px rgba(0, 0, 0, 0.14),
			0 0 0 0.5px rgba(0, 0, 0, 0.08);
		font-family: -apple-system, BlinkMacSystemFont, 'SF Pro Text', 'Segoe UI', sans-serif;
		transition: transform 0.15s ease;
	}
	.zp-pill:hover {
		transform: translateY(-1px);
	}
	.zp-pill:focus-visible {
		outline: 2px solid var(--zp-accent);
		outline-offset: 1px;
	}
	:global(.dark) .zp-pill {
		--zp-fg: #f5f5f7;
		--zp-dim: #a1a1a6;
		--zp-chip: rgba(255, 255, 255, 0.1);
		background: rgba(40, 40, 44, 0.78);
		box-shadow:
			0 10px 32px rgba(0, 0, 0, 0.5),
			0 0 0 0.5px rgba(255, 255, 255, 0.12);
	}
	.zp-avatar {
		flex: none;
		display: grid;
		place-items: center;
		width: 2rem;
		height: 2rem;
		border-radius: 50%;
		overflow: hidden;
		background: linear-gradient(135deg, #5ac8fa, #0a84ff);
		color: #fff;
		font-size: 0.8rem;
		font-weight: 600;
	}
	.zp-avatar img {
		width: 100%;
		height: 100%;
		object-fit: cover;
	}
	.zp-text {
		display: flex;
		flex-direction: column;
		min-width: 0;
		flex: 1;
		line-height: 1.25;
	}
	.zp-head {
		display: flex;
		gap: 0.4rem;
		align-items: baseline;
		font-size: 0.78rem;
	}
	.zp-sender {
		font-weight: 600;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.zp-channel {
		color: var(--zp-dim);
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.zp-body {
		font-size: 0.75rem;
		color: var(--zp-dim);
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	/* tiny "tap for analytics" bars */
	.zp-chart {
		flex: none;
		display: flex;
		align-items: flex-end;
		gap: 2px;
		height: 0.9rem;
		padding: 0.25rem 0.35rem;
		box-sizing: content-box;
		border-radius: 0.5rem;
		background: var(--zp-chip);
	}
	.zp-chart i {
		display: block;
		width: 3px;
		border-radius: 1px;
		background: var(--zp-accent);
	}
	.zp-chart i:nth-child(1) {
		height: 40%;
	}
	.zp-chart i:nth-child(2) {
		height: 100%;
	}
	.zp-chart i:nth-child(3) {
		height: 65%;
	}
	.zp-close {
		flex: none;
		width: 1.1rem;
		height: 1.1rem;
		line-height: 1;
		border-radius: 50%;
		border: 0;
		background: transparent;
		color: var(--zp-dim);
		cursor: pointer;
		font-size: 0.95rem;
	}
	.zp-close:hover {
		background: var(--zp-chip);
	}

	/* Kali: a terminal line */
	:global([data-zea-theme='kali']) .zp-pill {
		--zp-fg: #d7e3f4;
		--zp-dim: #8fa6c4;
		--zp-chip: rgba(47, 140, 255, 0.14);
		--zp-accent: #2f8cff;
		border-radius: 0.4rem;
		background: rgba(10, 19, 34, 0.94);
		box-shadow:
			0 0 0 1px #2f8cff,
			0 6px 22px rgba(0, 0, 0, 0.6);
		font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, Consolas, monospace;
		-webkit-backdrop-filter: none;
		backdrop-filter: none;
	}
	:global([data-zea-theme='kali']) .zp-avatar {
		border-radius: 0.25rem;
		background: #2a2826;
		box-shadow: inset 0 0 0 1px #2f8cff;
		color: #7fd4ff;
	}
	:global([data-zea-theme='kali']) .zp-sender {
		color: #7fd4ff;
	}
	:global([data-zea-theme='kali']) .zp-sender::before {
		content: '┌──(';
		color: #2f8cff;
		font-weight: 400;
	}
	:global([data-zea-theme='kali']) .zp-sender::after {
		content: '㉿';
		color: #2f8cff;
	}
	:global([data-zea-theme='kali']) .zp-channel {
		color: #7fd4ff;
	}
	:global([data-zea-theme='kali']) .zp-channel::after {
		content: ')';
		color: #2f8cff;
	}
	:global([data-zea-theme='kali']) .zp-body::before {
		content: '└─$ ';
		color: #2f8cff;
	}
	:global([data-zea-theme='kali']) .zp-chart {
		border-radius: 0.2rem;
	}
	:global([data-zea-theme='kali']) .zp-head {
		gap: 0;
	}
</style>
