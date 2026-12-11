<script>
	import { getContext } from 'svelte';
	const i18n = getContext('i18n');

	export let show = true;
	export let getStartedHandler = () => {};
</script>

{#if show}
	<main class="zea-welcome">
		<div class="zea-shell">
			<header class="zea-header">
				<div class="zea-brand">
					<span class="zea-mark" aria-hidden="true">Z</span>
					<span>Zea <span class="zea-brand-light">Cowork</span></span>
				</div>
				<span class="zea-badge"><span></span> Internal AI workspace</span>
			</header>

			<div class="zea-content">
				<section class="zea-intro">
					<div class="zea-eyebrow">WORK SMARTER. TOGETHER.</div>
					<h1>Great work starts<br class="zea-break" /> with a little <em>AI.</em></h1>
					<p>
						Meet Zea Cowork, your team's AI workspace. Explore ideas, find answers in your
						knowledge, and turn everyday tasks into meaningful progress.
					</p>
					<div class="zea-actions">
						<button type="button" class="zea-primary" on:click={getStartedHandler}>
							{$i18n.t('Get started')}
							<svg
								width="19"
								height="19"
								viewBox="0 0 24 24"
								fill="none"
								stroke="currentColor"
								stroke-width="1.8"
								aria-hidden="true"
								><path
									d="M4 12h15m-6-6 6 6-6 6"
									stroke-linecap="round"
									stroke-linejoin="round"
								/></svg
							>
						</button>
						<a
							class="zea-docs"
							href="https://docs.openwebui.com/"
							target="_blank"
							rel="noopener noreferrer"
							>{$i18n.t('Read the docs')} <span aria-hidden="true">↗</span></a
						>
					</div>
				</section>

				<section class="zea-visual" aria-label="Workspace capabilities">
					<div class="zea-orbit orbit-one"></div>
					<div class="zea-orbit orbit-two"></div>
					<div class="zea-visual-label">YOUR WORKSPACE, CONNECTED.</div>
					<div class="zea-center">
						<span class="zea-center-mark">Z</span><strong>Zea Cowork</strong><small
							>One space. More possibilities.</small
						>
					</div>
					<div class="zea-feature feature-chat">
						<span class="zea-feature-icon">✦</span>
						<div><strong>AI conversations</strong><small>Find clarity, faster</small></div>
					</div>
					<div class="zea-feature feature-knowledge">
						<span class="zea-feature-icon">▤</span>
						<div><strong>Team knowledge</strong><small>Connect the dots</small></div>
					</div>
					<div class="zea-feature feature-workflow">
						<span class="zea-feature-icon">↗</span>
						<div><strong>Everyday workflows</strong><small>From ideas to action</small></div>
					</div>
				</section>
			</div>

			<footer class="zea-footer">
				<span>Designed for a more connected workday.</span>
				<span class="zea-attribution">
					<img id="logo" src="/static/zea-logo.svg" alt="Zea Cowork logo" /> Internal team workspace
				</span>
			</footer>
		</div>
	</main>
{/if}

<style>
	.zea-welcome {
		min-height: 100dvh;
		width: 100%;
		display: flex;
		background: #f7f8f4;
		color: #132e27;
		font-family: inherit;
	}
	.zea-shell {
		width: 100%;
		max-width: 1600px;
		margin: 0 auto;
		padding: 46px clamp(24px, 6vw, 104px) 30px;
		display: flex;
		flex-direction: column;
	}
	.zea-header,
	.zea-footer {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 16px;
	}
	.zea-brand {
		display: flex;
		align-items: center;
		gap: 12px;
		font-size: 24px;
		font-weight: 750;
		letter-spacing: -1px;
	}
	.zea-brand-light {
		font-weight: 450;
	}
	.zea-mark {
		display: grid;
		place-items: center;
		width: 42px;
		height: 42px;
		border-radius: 12px;
		color: #fff;
		background: #173e33;
		font-size: 25px;
		font-weight: 800;
	}
	.zea-badge {
		display: inline-flex;
		align-items: center;
		gap: 8px;
		padding: 8px 13px;
		border: 1px solid #d9e2d8;
		border-radius: 99px;
		font-size: 12px;
		color: #49675b;
		white-space: nowrap;
	}
	.zea-badge > span {
		width: 7px;
		height: 7px;
		border-radius: 50%;
		background: #428b67;
	}
	.zea-content {
		flex: 1;
		display: grid;
		grid-template-columns: 1.05fr 1fr;
		align-items: center;
		gap: clamp(30px, 6vw, 90px);
		padding: 70px 0;
	}
	.zea-eyebrow,
	.zea-visual-label {
		font-size: 11px;
		font-weight: 700;
		letter-spacing: 0.18em;
	}
	.zea-eyebrow {
		color: #54816d;
		margin-bottom: 24px;
	}
	.zea-intro h1 {
		font-size: clamp(44px, 5.5vw, 88px);
		line-height: 1.06;
		font-weight: 560;
		letter-spacing: -0.065em;
		margin: 0;
	}
	.zea-intro h1 em {
		color: #558669;
		font-family: Georgia, serif;
		font-weight: 400;
	}
	.zea-intro p {
		color: #53665e;
		max-width: 490px;
		font-size: clamp(16px, 1.3vw, 20px);
		line-height: 1.75;
		margin: 27px 0 34px;
	}
	.zea-actions {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: 24px;
	}
	.zea-primary {
		display: inline-flex;
		align-items: center;
		justify-content: space-between;
		min-width: 183px;
		gap: 24px;
		padding: 15px 21px;
		border-radius: 10px;
		background: #173e33;
		color: white;
		font-weight: 600;
		transition:
			background 160ms,
			transform 160ms;
	}
	.zea-primary:hover {
		background: #285f4d;
		transform: translateY(-2px);
	}
	.zea-primary:focus-visible,
	.zea-docs:focus-visible {
		outline: 3px solid #7db991;
		outline-offset: 4px;
	}
	.zea-docs {
		color: #365b4b;
		font-size: 14px;
		font-weight: 600;
		text-decoration: none;
	}
	.zea-docs:hover {
		text-decoration: underline;
	}
	.zea-visual {
		position: relative;
		overflow: hidden;
		min-height: 460px;
		aspect-ratio: 1 / 1;
		border-radius: 28px;
		isolation: isolate;
		background: radial-gradient(ellipse at 20% 10%, #456c53 0%, #234a3a 36%, #112e27 78%);
		color: #e9f2e6;
		box-shadow: 0 30px 80px #173e3320;
	}
	.zea-visual::before {
		content: '';
		position: absolute;
		inset: 0;
		z-index: -1;
		opacity: 0.22;
		background-image:
			linear-gradient(#b0d7b515 1px, transparent 1px),
			linear-gradient(90deg, #b0d7b515 1px, transparent 1px);
		background-size: 36px 36px;
	}
	.zea-orbit {
		position: absolute;
		z-index: -1;
		width: 68%;
		aspect-ratio: 1;
		border: 1px solid #a3c6a74b;
		border-radius: 50%;
		left: 50%;
		top: 50%;
		transform: translate(-50%, -50%);
	}
	.orbit-two {
		width: 92%;
		border-style: dashed;
		opacity: 0.5;
	}
	.zea-visual-label {
		position: absolute;
		top: 26px;
		left: 28px;
		color: #c6d9c5;
	}
	.zea-center {
		position: absolute;
		top: 50%;
		left: 50%;
		transform: translate(-50%, -50%);
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 7px;
		white-space: nowrap;
	}
	.zea-center-mark {
		display: grid;
		place-items: center;
		width: 85px;
		height: 85px;
		border-radius: 24px;
		color: #173e33;
		background: #d5e8bb;
		font-size: 48px;
		font-weight: 800;
		margin-bottom: 9px;
		box-shadow: 0 0 70px #d5e8bb38;
	}
	.zea-center strong {
		font-size: 22px;
		letter-spacing: -0.7px;
	}
	.zea-center small {
		font-size: 11px;
		color: #b4cbb8;
	}
	.zea-feature {
		position: absolute;
		display: flex;
		align-items: center;
		gap: 11px;
		padding: 13px 15px;
		border: 1px solid #c5e0c339;
		border-radius: 13px;
		background: #244b3fe6;
		box-shadow: 0 8px 25px #0c241e28;
	}
	.zea-feature-icon {
		display: grid;
		place-items: center;
		width: 34px;
		height: 34px;
		flex-shrink: 0;
		border-radius: 8px;
		background: #c8e4a920;
		color: #d7efad;
		font-size: 20px;
	}
	.zea-feature strong,
	.zea-feature small {
		display: block;
		white-space: nowrap;
	}
	.zea-feature strong {
		font-size: 12px;
		font-weight: 650;
	}
	.zea-feature small {
		font-size: 10px;
		color: #b4cbb8;
		margin-top: 3px;
	}
	.feature-chat {
		top: 18%;
		left: 8%;
	}
	.feature-knowledge {
		top: 24%;
		right: 5%;
	}
	.feature-workflow {
		bottom: 13%;
		left: 13%;
	}
	.zea-footer {
		border-top: 1px solid #dce4db;
		padding-top: 22px;
		color: #667b6f;
		font-size: 12px;
	}
	.zea-attribution {
		display: inline-flex;
		gap: 8px;
		align-items: center;
		color: #334f42;
		font-weight: 600;
		text-decoration: none;
		white-space: nowrap;
	}
	.zea-attribution img {
		width: 22px;
		height: 22px;
		border-radius: 5px;
	}
	@media (max-width: 1050px) {
		.zea-content {
			grid-template-columns: 1fr;
			padding: 58px 0;
			gap: 45px;
		}
		.zea-visual {
			width: 100%;
			max-width: 580px;
			min-height: 360px;
			aspect-ratio: 1.2;
		}
		.zea-break {
			display: none;
		}
	}
	@media (max-width: 480px) {
		.zea-shell {
			padding-top: 25px;
		}
		.zea-badge {
			display: none;
		}
		.zea-content {
			padding: 48px 0 32px;
		}
		.zea-visual {
			min-height: 370px;
		}
		.zea-feature {
			padding: 8px 10px;
			gap: 6px;
		}
		.zea-feature-icon {
			width: 26px;
			height: 26px;
		}
		.zea-footer {
			flex-wrap: wrap;
		}
		.zea-center {
			top: 56%;
		}
		.feature-knowledge {
			right: 3%;
			top: 26%;
		}
		.feature-chat {
			top: 12%;
			left: 5%;
		}
		.feature-workflow {
			bottom: 8%;
		}
	}
</style>
