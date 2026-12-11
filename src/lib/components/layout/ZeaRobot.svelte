<script lang="ts">
	import type { CoreState } from '../home/zeaCoreState';
	export let state: CoreState = 'ready';
	export let level = 0;
	export let compact = false;
	$: busy = ['thinking', 'working', 'generating', 'creating', 'searching', 'loading'].includes(
		state
	);
	$: audio = ['voice', 'listening', 'speaking'].includes(state);
	$: signal =
		state === 'error'
			? '#ff7775'
			: state === 'completed'
				? '#70f2b3'
				: audio
					? '#70eaff'
					: busy
						? '#ffc879'
						: '#8ee4ff';
	$: normalizedLevel = Math.max(0, Math.min(1, Number(level || 0) * 12));
	$: mouthHeight = state === 'speaking' ? Math.max(2, Math.min(9, 2 + level * 90)) : 2;
</script>

<div
	class="zea-robot"
	class:compact
	class:busy
	class:audio
	data-state={state}
	style:--robot-signal={signal}
	style:--robot-level={normalizedLevel}
	aria-hidden="true"
>
	<svg viewBox="0 0 120 132" xmlns="http://www.w3.org/2000/svg">
		<defs>
			<linearGradient id="zea-robot-shell" x1="0" y1="0" x2=".82" y2="1"
				><stop stop-color="#a8eaff" /><stop offset=".48" stop-color="#467ed4" /><stop
					offset="1"
					stop-color="#223c8d"
				/></linearGradient
			>
			<linearGradient id="zea-robot-body" x2="1" y2="1"
				><stop stop-color="#5ab6fa" /><stop offset="1" stop-color="#263b85" /></linearGradient
			>
			<linearGradient id="zea-robot-visor" x1="0" y1="0" x2="0" y2="1"
				><stop stop-color="#172f62" /><stop offset="1" stop-color="#07152d" /></linearGradient
			>
			<radialGradient id="zea-robot-glow"
				><stop stop-color="#8cddff" stop-opacity=".38" /><stop
					offset="1"
					stop-color="#68b6f4"
					stop-opacity="0"
				/></radialGradient
			>
		</defs>
		<ellipse class="floor-glow" cx="60" cy="119" rx="39" ry="10" fill="url(#zea-robot-glow)" />
		<ellipse class="floor-shadow" cx="60" cy="119" rx="26" ry="3" fill="#071c32" opacity=".35" />
		<g
			class="orbit"
			fill="none"
			stroke={signal}
			stroke-width={audio ? 1.2 + normalizedLevel * 1.8 : 1.2}
			opacity={audio ? 0.55 + normalizedLevel * 0.4 : 0.7}
		>
			{#if busy || audio}<ellipse
					cx="60"
					cy="64"
					rx="52"
					ry="38"
					stroke-dasharray="7 8 2 7"
					transform="rotate(-22 60 64)"
				/><circle cx="108" cy="52" r="2.3" fill={signal} /><circle
					cx="14"
					cy="76"
					r="1.8"
					fill={signal}
				/>{/if}
		</g>
		<g class="robot-body">
			<!-- Compact powered exoskeleton, independently articulating arms and boots. -->
			<path
				d="M44 91h14l-2 20q-1 6-9 5l-7-2q-3-2-1-8z"
				fill="url(#zea-robot-body)"
				stroke="#193872"
				stroke-width="2"
			/>
			<path
				d="M62 91h14l5 15q2 6-4 8l-8 2q-7 1-8-6z"
				fill="url(#zea-robot-body)"
				stroke="#193872"
				stroke-width="2"
			/>
			<path d="M40 108q8 1 15 0l-1 6-8 2-7-3zM65 108q8 1 15-1l-1 6-9 3-6-3z" fill="#132951" />
			<g class="left-arm"
				><path
					d="M42 77q-7-1-12 5l-6 14q-2 8 5 10 6 1 9-5l6-14z"
					fill="url(#zea-robot-shell)"
					stroke="#1a3973"
					stroke-width="2"
				/><path d="M25 99l11 4" stroke="#8bd4ff" stroke-width="2" stroke-linecap="round" /></g
			>
			<g class="right-arm"
				><path
					d="M78 77q7-1 12 5l6 14q2 8-5 10-6 1-9-5l-6-14z"
					fill="url(#zea-robot-shell)"
					stroke="#1a3973"
					stroke-width="2"
				/><path d="M84 103l11-4" stroke="#8bd4ff" stroke-width="2" stroke-linecap="round" /></g
			>
			<path
				d="M43 73q17-7 34 0l5 18q3 11-8 15H46q-11-4-8-15z"
				fill="url(#zea-robot-body)"
				stroke="#1a3973"
				stroke-width="2.2"
			/>
			<path d="M46 80h28l2 13q0 7-8 8H52q-8-1-8-8z" fill="#142c57" opacity=".95" />
			<path
				d="M53 84h14l-13 12h13"
				fill="none"
				stroke={signal}
				stroke-width="2.6"
				stroke-linecap="round"
				stroke-linejoin="round"
				class="chest-light"
			/>
			<path d="M45 79l5-2m25 2-5-2" stroke="#b3eaff" stroke-width="1.4" opacity=".75" />
			<!-- Helmet crown, antenna and side panels. -->
			<g class="helmet">
				<path d="M60 17V8" stroke="#427ed4" stroke-width="3" stroke-linecap="round" />
				<circle
					class="antenna-light"
					cx="60"
					cy="7"
					r="4.2"
					fill={signal}
					stroke="#b9e9ff"
					stroke-width="1"
				/>
				<path
					d="M26 39q0-24 34-25t34 25v23q0 16-17 17H43Q26 78 26 62z"
					fill="url(#zea-robot-shell)"
					stroke="#1d3974"
					stroke-width="2.2"
				/>
				<path
					d="M33 34q3-14 23-15 12-1 23 4"
					fill="none"
					stroke="#d6f7ff"
					stroke-width="2.2"
					opacity=".85"
					stroke-linecap="round"
				/>
				<rect
					x="20"
					y="42"
					width="11"
					height="23"
					rx="5"
					fill="#2c5cb0"
					stroke="#1b326b"
					stroke-width="2"
				/>
				<rect
					x="89"
					y="42"
					width="11"
					height="23"
					rx="5"
					fill="#2c5cb0"
					stroke="#1b326b"
					stroke-width="2"
				/>
				<path
					d="M25 47v12m70-12v12"
					stroke={signal}
					stroke-width="2"
					stroke-linecap="round"
					class="ear-light"
				/>
				<rect
					x="34"
					y="34"
					width="52"
					height="35"
					rx="12"
					fill="url(#zea-robot-visor)"
					stroke="#152a55"
					stroke-width="2"
				/>
				<path
					d="M39 40q5-3 18-3h16"
					stroke="#8fdbff"
					stroke-width="1.5"
					opacity=".34"
					stroke-linecap="round"
				/>
				<g class="eyes" stroke={signal} stroke-width="3" stroke-linecap="round" fill="none">
					{#if state === 'error'}<path d="M43 47l9 4m16 0 9-4" /><path d="M44 53h6m20 0h6" />
					{:else if state === 'completed'}<path d="M43 51q5-6 10 0m14 0q5-6 10 0" />
					{:else if busy}<path d="M43 49h9m16 0h9" stroke-dasharray="6 2" />
					{:else}<path d="M43 49q4 6 10 0m14 0q5 6 10 0" />{/if}
				</g>
				{#if state === 'speaking'}<rect
						class="mouth-speaking"
						x="56"
						y={59 - mouthHeight / 2}
						width="8"
						height={mouthHeight}
						rx="3"
						fill={signal}
					/>
				{:else if state === 'error'}<path
						d="M56 61q4-4 8 0"
						stroke={signal}
						stroke-width="1.7"
						fill="none"
						stroke-linecap="round"
					/>
				{:else if state === 'completed'}<path
						d="M54 57q6 6 12 0"
						stroke={signal}
						stroke-width="1.9"
						fill="none"
						stroke-linecap="round"
					/>
				{:else if busy}<g fill={signal} class="thinking-dots"
						><circle cx="54" cy="59" r="1.3" /><circle cx="60" cy="59" r="1.3" /><circle
							cx="66"
							cy="59"
							r="1.3"
						/></g
					>
				{:else}<path d="M57 59h6" stroke={signal} stroke-width="1.5" stroke-linecap="round" />{/if}
				<path
					d="M48 72h24"
					stroke="#c6edff"
					stroke-width="1.2"
					stroke-linecap="round"
					opacity=".6"
				/>
			</g>
		</g>
	</svg>
</div>

<style>
	.zea-robot {
		width: 100%;
		height: 100%;
		display: grid;
		place-items: center;
		pointer-events: none;
		isolation: isolate;
	}
	svg {
		width: 100%;
		height: 100%;
		overflow: visible;
	}
	.robot-body {
		transform-origin: 60px 65px;
		animation: float 3.8s ease-in-out infinite;
	}
	.floor-shadow {
		transform-origin: 60px 119px;
		animation: shadow 3.8s ease-in-out infinite;
	}
	.eyes {
		transform-origin: 60px 50px;
		animation: blink 6.4s infinite;
	}
	.antenna-light,
	.chest-light,
	.ear-light {
		filter: drop-shadow(0 0 3px var(--robot-signal));
	}
	.audio .ear-light {
		filter: drop-shadow(0 0 calc(2px + 5px * var(--robot-level)) var(--robot-signal));
	}
	.busy .antenna-light,
	.audio .ear-light,
	.busy .chest-light {
		animation: pulse 1.15s ease-in-out infinite;
	}
	.busy .orbit,
	.audio .orbit {
		transform-origin: 60px 64px;
		animation: spin 6s linear infinite;
	}
	.busy .left-arm,
	.busy .right-arm {
		transform-origin: 37px 82px;
		animation: gesture 1.8s ease-in-out infinite;
	}
	.busy .right-arm {
		transform-origin: 83px 82px;
		animation-delay: -0.9s;
	}
	.thinking-dots circle {
		animation: pulse 1.1s ease-in-out infinite;
	}
	.thinking-dots circle:nth-child(2) {
		animation-delay: 0.15s;
	}
	.thinking-dots circle:nth-child(3) {
		animation-delay: 0.3s;
	}
	.zea-robot[data-state='completed'] .robot-body {
		animation:
			celebrate 0.7s cubic-bezier(0.2, 0.7, 0.3, 1) 1,
			float 3.8s 0.7s ease-in-out infinite;
	}
	.zea-robot[data-state='error'] .antenna-light {
		animation: pulse 1.5s ease-in-out infinite;
	}
	.compact .robot-body,
	.compact .floor-shadow {
		animation: none;
	}
	@keyframes float {
		50% {
			transform: translateY(-4px);
		}
	}
	@keyframes shadow {
		50% {
			transform: scaleX(0.85);
			opacity: 0.22;
		}
	}
	@keyframes blink {
		0%,
		46%,
		50%,
		100% {
			transform: scaleY(1);
		}
		48% {
			transform: scaleY(0.13);
		}
	}
	@keyframes pulse {
		50% {
			opacity: 0.45;
		}
	}
	@keyframes spin {
		to {
			transform: rotate(360deg);
		}
	}
	@keyframes gesture {
		50% {
			transform: rotate(-8deg);
		}
	}
	@keyframes celebrate {
		45% {
			transform: translateY(-8px) scale(1.06);
		}
	}
	:global(html[data-zea-motion='off']) .zea-robot *,
	:global(html[data-zea-theme='minimal']) .zea-robot * {
		animation: none !important;
		filter: none !important;
	}
	:global(html[data-zea-intensity='subtle'])
		.zea-robot
		:is(.orbit, .left-arm, .right-arm, .floor-shadow) {
		animation: none !important;
	}
	@media (prefers-reduced-motion: reduce) {
		.zea-robot * {
			animation: none !important;
		}
	}
</style>
