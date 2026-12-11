<script lang="ts">
	import { getContext, onMount, tick } from 'svelte';
	import { get } from 'svelte/store';
	import { goto } from '$app/navigation';
	import { page } from '$app/stores';
	import {
		config,
		user,
		models,
		showSearch,
		showSettings,
		showSidebar,
		voiceCall
	} from '$lib/stores';
	import {
		zeaCommandMode,
		zeaPaletteOpen,
		zeaSoundEnabled,
		zeaCompanionMinimized,
		zeaTelemetry,
		zeaMapOpen,
		zeaTheme,
		setZeaTheme,
		zeaThemes,
		zeaThemeName,
		zeaAssistantOpen,
		zeaAppearanceOpen
	} from '$lib/stores/zeaCommand';
	import type { AppLayoutContext } from '$lib/types';
	import ZeaCore from '../home/ZeaCore.svelte';
	import ZeaRobot from './ZeaRobot.svelte';
	import ZeaReminderBubble from './ZeaReminderBubble.svelte';
	import ZeaAssistantPanel from './ZeaAssistantPanel.svelte';
	import ZeaAppearancePanel from './ZeaAppearancePanel.svelte';
	import ZeaHelpAnswer from './ZeaHelpAnswer.svelte';
	import {
		HELP,
		searchHelp,
		looksLikeQuestion,
		available,
		type HelpContext,
		type HelpTarget,
		type HelpTopic
	} from './zeaHelp';
	import { coreStateLabel, type CoreState, type HologramModule } from '../home/zeaCoreState';
	import Modal from '../common/Modal.svelte';
	import ZeaNeuralMap from './ZeaNeuralMap.svelte';
	type Command = {
		id: string;
		label: string;
		detail: string;
		group: string;
		icon: string;
		keywords?: string;
		keepOpen?: boolean;
		action: () => unknown;
	};
	const appLayout = getContext<AppLayoutContext>('appLayout');
	let mounted = false,
		widget: HTMLDivElement,
		searchInput: HTMLInputElement;
	let query = '',
		selectedIndex = 0,
		filtered: Command[] = [];
	let position = { x: 0.98, y: 0.68 },
		screenW = 1,
		screenH = 1,
		widgetW = 100,
		widgetH = 140;
	let drag: {
		pointerId: number;
		offsetX: number;
		offsetY: number;
		startX: number;
		startY: number;
		moved: boolean;
		target: HTMLElement;
	} | null = null;
	let suppressClickUntil = 0;
	let controlsOpen = false;
	let audio: AudioContext | null = null;
	const clamp = (n: number) => Math.max(0, Math.min(1, n));
	const availableW = () => Math.max(1, screenW - widgetW - 16);
	const availableH = () => Math.max(1, screenH - widgetH - 16);
	function savePosition() {
		try {
			localStorage.setItem('zeaCompanionPosition', JSON.stringify(position));
		} catch {}
	}
	function resize() {
		screenW = innerWidth;
		screenH = innerHeight;
		if (widget) {
			widgetW = widget.offsetWidth || 100;
			widgetH = widget.offsetHeight || 140;
		}
	}
	function startDrag(event: PointerEvent) {
		if (event.button !== 0) return;
		const rect = widget.getBoundingClientRect();
		drag = {
			pointerId: event.pointerId,
			offsetX: event.clientX - rect.left,
			offsetY: event.clientY - rect.top,
			startX: event.clientX,
			startY: event.clientY,
			moved: false,
			target: event.currentTarget as HTMLElement
		};
	}
	function moveDrag(event: PointerEvent) {
		if (!drag || event.pointerId !== drag.pointerId) return;
		if (!drag.moved && Math.hypot(event.clientX - drag.startX, event.clientY - drag.startY) < 5)
			return;
		if (!drag.moved) {
			drag.moved = true;
			try {
				drag.target.setPointerCapture(event.pointerId);
			} catch {}
		}
		event.preventDefault();
		position = {
			x: clamp((event.clientX - drag.offsetX - 8) / availableW()),
			y: clamp((event.clientY - drag.offsetY - 8) / availableH())
		};
	}
	function stopDrag(event: PointerEvent) {
		if (drag?.pointerId !== event.pointerId) return;
		if (drag.moved) {
			suppressClickUntil = performance.now() + 300;
			savePosition();
		}
		drag = null;
	}
	function guardToyClick(event: MouseEvent) {
		if (event.detail !== 0 && performance.now() < suppressClickUntil) {
			event.preventDefault();
			event.stopImmediatePropagation();
		}
	}
	function openToyMenu(event: MouseEvent) {
		event.preventDefault();
		controlsOpen = !controlsOpen;
	}
	function moveWithKeys(event: KeyboardEvent) {
		const delta: Record<string, [number, number]> = {
			ArrowLeft: [-18, 0],
			ArrowRight: [18, 0],
			ArrowUp: [0, -18],
			ArrowDown: [0, 18]
		};
		if (!delta[event.key]) return;
		event.preventDefault();
		const [x, y] = delta[event.key];
		position = { x: clamp(position.x + x / availableW()), y: clamp(position.y + y / availableH()) };
		savePosition();
	}
	function openPage(href: string, label: string, inSplit = false) {
		if (appLayout?.openPageTab) appLayout.openPageTab({ href, label, inSplit });
		else void goto(href);
	}
	function newChat() {
		if (appLayout?.initNewChat) void appLayout.initNewChat({ preserveTabs: true });
		else void goto('/');
	}
	function openVoice() {
		if (appLayout?.zeaOpenVoice) appLayout.zeaOpenVoice();
		else void goto('/?call=true');
	}
	function openActivity() {
		appLayout?.zeaOpenActivity?.();
	}
	function openArtifacts() {
		appLayout?.zeaOpenArtifacts?.();
	}
	function openPalette() {
		query = '';
		selectedIndex = 0;
		zeaPaletteOpen.set(true);
	}
	/** The open help answer: a guide topic, or a null topic to ask the AI. */
	let help: { topic: HelpTopic | null; question: string } | null = null;
	let browsing = false;
	function showHelp(topic: HelpTopic | null, question: string) {
		help = { topic, question };
	}
	function backToResults() {
		help = null;
		tick().then(() => searchInput?.focus());
	}
	async function goTo(target: HelpTarget) {
		closePalette();
		await tick();
		if ('settings' in target) showSettings.set(target.settings);
		else if ('page' in target) openPage(target.page, target.label.replace(/^Open /, ''));
		else if (target.run === 'voice') openVoice();
		else if (target.run === 'newChat') newChat();
		else if (target.run === 'search') showSearch.set(true);
		else if (target.run === 'assistant') zeaAssistantOpen.set(true);
		else if (target.run === 'appearance') zeaAppearanceOpen.set(true);
		else zeaMapOpen.set(true);
	}
	function closePalette() {
		zeaPaletteOpen.set(false);
	}
	async function run(command: Command) {
		if (command.keepOpen) {
			command.action();
			return;
		}
		closePalette();
		await tick();
		command.action();
	}
	function selectWithKeyboard(event: KeyboardEvent) {
		if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
			event.preventDefault();
			if (filtered.length) {
				selectedIndex =
					(selectedIndex + (event.key === 'ArrowDown' ? 1 : -1) + filtered.length) %
					filtered.length;
				tick().then(() =>
					document
						.querySelector('.zea-palette-item[data-selected="true"]')
						?.scrollIntoView({ block: 'nearest' })
				);
			}
		} else if (event.key === 'Enter' && !event.isComposing && filtered[selectedIndex]) {
			event.preventDefault();
			void run(filtered[selectedIndex]);
		}
	}
	function unlockAudio() {
		if (!get(zeaSoundEnabled)) return;
		try {
			audio ??= new AudioContext();
			if (audio.state === 'suspended') void audio.resume().catch(() => {});
		} catch {}
	}
	function playTone(error = false) {
		if (
			!audio ||
			audio.state !== 'running' ||
			document.hidden ||
			get(voiceCall) ||
			!get(zeaCommandMode) ||
			!get(zeaSoundEnabled)
		)
			return;
		try {
			const time = audio.currentTime;
			[error ? 330 : 660, error ? 247 : 880].forEach((freq, i) => {
				const wave = audio!.createOscillator(),
					gain = audio!.createGain();
				wave.type = 'sine';
				wave.frequency.value = freq;
				gain.gain.setValueAtTime(0.001, time + i * 0.09);
				gain.gain.exponentialRampToValueAtTime(0.055, time + i * 0.09 + 0.025);
				gain.gain.exponentialRampToValueAtTime(0.001, time + i * 0.09 + 0.17);
				wave.connect(gain).connect(audio!.destination);
				wave.start(time + i * 0.09);
				wave.stop(time + i * 0.09 + 0.18);
				wave.onended = () => {
					wave.disconnect();
					gain.disconnect();
				};
			});
		} catch {}
	}
	function toggleSound() {
		zeaSoundEnabled.update((v) => !v);
		unlockAudio();
	}
	$: isAdmin = $user?.role === 'admin';
	$: canVoice = !!(
		$user &&
		(isAdmin || ($user?.permissions?.chat?.call ?? true)) &&
		($config?.audio?.realtime?.enabled ||
			($config?.audio?.stt?.engine !== 'web' &&
				(isAdmin || ($user?.permissions?.chat?.stt ?? true))))
	);
	$: canNotes = !!(
		$config?.features?.enable_notes &&
		(isAdmin || ($user?.permissions?.features?.notes ?? true))
	);
	$: canCalendar = !!(
		$config?.features?.enable_calendar &&
		(isAdmin || $user?.permissions?.features?.calendar)
	);
	$: canAutomations = !!(
		$config?.features?.enable_automations &&
		(isAdmin || $user?.permissions?.features?.automations)
	);
	$: canWorkspace = isAdmin || Object.values($user?.permissions?.workspace ?? {}).some(Boolean);
	let helpContext: HelpContext;
	$: helpContext = {
		isAdmin,
		features: {
			notes: canNotes,
			calendar: canCalendar,
			automations: canAutomations,
			workspace: canWorkspace,
			voice: canVoice,
			channels: !!(
				$config?.features?.enable_channels &&
				(isAdmin || ($user?.permissions?.features?.channels ?? true))
			)
		}
	};
	let actualState: CoreState = 'ready';
	$: actualState =
		$voiceCall &&
		!['listening', 'speaking', 'thinking', 'loading', 'error'].includes($zeaTelemetry.state)
			? 'voice'
			: $zeaTelemetry.state;
	$: scope = $zeaTelemetry.hasConversation
		? $zeaTelemetry.visible
			? 'Current conversation'
			: 'Main conversation in background'
		: 'Workspace ready';
	$: route = $page.url.pathname;
	$: commands = [
		{
			id: 'help',
			label: 'Help: how do I…?',
			detail: 'Browse answers about using Zea Cowork',
			group: 'Help',
			icon: '?',
			keywords: 'guide support question doubt where',
			keepOpen: true,
			action: () => {
				browsing = true;
				query = '';
				selectedIndex = 0;
				tick().then(() => searchInput?.focus());
			}
		},
		{
			id: 'appearance',
			label: 'Appearance',
			detail: 'Theme, accent colour, glass, motion and performance',
			group: 'Appearance',
			icon: '◐',
			keywords:
				'theme dark light mode color colour accent glass blur performance fast slow motion macos',
			action: () => zeaAppearanceOpen.set(true)
		},
		{
			id: 'map',
			label: 'Neural intelligence map',
			detail: 'Visualize live tool and conversation activity',
			group: 'AI assistant',
			icon: '◎',
			action: () => zeaMapOpen.set(true)
		},
		...zeaThemes.map((theme) => ({
			id: 'theme-' + theme,
			label: zeaThemeName(theme),
			detail: theme === 'macos' ? 'Apply the macOS look' : 'Apply the Kali Linux look',
			group: 'Appearance',
			icon: '◈',
			action: () => setZeaTheme(theme)
		})),
		...($zeaTelemetry.hasConversation
			? [
					{
						id: 'activity',
						label: 'Live AI activity',
						detail: 'Inspect the main conversation timeline',
						group: 'Current conversation',
						icon: '◉',
						action: openActivity
					}
				]
			: []),
		...($zeaTelemetry.artifactCount > 0
			? [
					{
						id: 'artifacts',
						label: 'Artifact workbench',
						detail: `${$zeaTelemetry.artifactCount} artifacts in the main conversation`,
						group: 'Current conversation',
						icon: '◇',
						action: openArtifacts
					}
				]
			: []),
		...(canVoice
			? [
					{
						id: 'voice',
						label: 'Start voice conversation',
						detail: 'Open the existing voice interface',
						group: 'AI assistant',
						icon: '◍',
						keywords: 'microphone talk call audio',
						action: openVoice
					}
				]
			: []),
		{
			id: 'assistant',
			label: 'Personal assistant',
			detail: 'Reminders, quiet hours and reminder history',
			group: 'AI assistant',
			icon: '⏰',
			keywords: 'water break notification snooze briefing dnd',
			action: () => zeaAssistantOpen.set(true)
		},
		{
			id: 'new',
			label: 'New conversation',
			detail: 'Start a new chat without clearing saved chats',
			group: 'AI assistant',
			icon: '＋',
			keywords: 'chat ask',
			action: newChat
		},
		{
			id: 'search',
			label: 'Search conversations',
			detail: 'Find previous chats',
			group: 'AI assistant',
			icon: '⌕',
			action: () => showSearch.set(true)
		},
		{
			id: 'home',
			label: 'Cowork Home',
			detail: 'Workspace command center',
			group: 'Workspace',
			icon: '▦',
			action: () => openPage('/home', 'Cowork Home')
		},
		{
			id: 'tasks',
			label: 'Workspace tasks',
			detail: 'Open the task workspace',
			group: 'Workspace',
			icon: '✓',
			action: () => openPage('/home?section=tasks', 'Tasks')
		},
		{
			id: 'reports',
			label: 'End-of-day reports',
			detail: 'View and edit daily reports',
			group: 'Workspace',
			icon: '▤',
			keywords: 'eod daily report',
			action: () => openPage('/home?section=eod', 'Reports')
		},
		{
			id: 'files',
			label: 'Generated files',
			detail: 'Open saved documents and downloads',
			group: 'Workspace',
			icon: '▧',
			keywords: 'excel word powerpoint pdf',
			action: () => openPage('/home?section=files', 'Files')
		},
		...(canNotes
			? [
					{
						id: 'notes',
						label: 'Notes',
						detail: 'Open workspace notes',
						group: 'Workspace',
						icon: '▱',
						action: () => openPage('/notes', 'Notes')
					}
				]
			: []),
		...(canCalendar
			? [
					{
						id: 'calendar',
						label: 'Calendar',
						detail: 'View your schedule',
						group: 'Workspace',
						icon: '▦',
						action: () => openPage('/calendar', 'Calendar')
					}
				]
			: []),
		...(canAutomations
			? [
					{
						id: 'automations',
						label: 'Automations',
						detail: 'Open scheduled workflows',
						group: 'Workspace',
						icon: '⟳',
						action: () => openPage('/automations', 'Automations')
					}
				]
			: []),
		...(canWorkspace
			? [
					{
						id: 'workspace',
						label: 'Model & knowledge workspace',
						detail: 'Open permitted models, knowledge, prompts, skills and tools',
						group: 'Workspace',
						icon: '▧',
						action: () => openPage('/workspace', 'Workspace')
					}
				]
			: []),
		{
			id: 'split',
			label: 'Open Cowork Home alongside chat',
			detail: 'Use the existing resizable split workspace',
			group: 'Layout',
			icon: '◧',
			keywords: 'split screen panel resize',
			action: () => openPage('/home', 'Cowork Home', true)
		},
		{
			id: 'sidebar',
			label: 'Toggle navigation',
			detail: 'Expand or minimize the sidebar',
			group: 'Layout',
			icon: '▥',
			action: () => showSidebar.update((v) => !v)
		},
		{
			id: 'settings',
			label: 'Settings',
			detail: 'Open personal and permitted admin settings',
			group: 'Layout',
			icon: '⚙',
			action: () => showSettings.set(true)
		},
		{
			id: 'sound',
			label: $zeaSoundEnabled ? 'Disable completion sounds' : 'Enable completion sounds',
			detail: 'Optional subtle audio cues',
			group: 'Layout',
			icon: '♪',
			action: toggleSound
		},
		{
			id: 'minimize',
			label: $zeaCompanionMinimized ? 'Restore AI companion' : 'Minimize AI companion',
			detail: 'Keep the workspace clear',
			group: 'Layout',
			icon: '−',
			action: () => zeaCompanionMinimized.update((v) => !v)
		},
		{
			id: 'standard',
			label: 'Switch to standard mode',
			detail: 'Hide the companion and immersive welcome display',
			group: 'Layout',
			icon: '○',
			action: () => zeaCommandMode.set(false)
		}
	] satisfies Command[];
	$: matching = commands.filter((c) =>
		query
			.toLowerCase()
			.trim()
			.split(/\s+/)
			.every((term) =>
				`${c.label} ${c.detail} ${c.group} ${c.keywords ?? ''}`.toLowerCase().includes(term)
			)
	);
	const helpItem = (topic: HelpTopic, context: HelpContext): Command => ({
		id: 'help-' + topic.id,
		label: topic.question,
		detail: available(topic, context) ? 'Step-by-step answer' : 'Needs an administrator',
		group: 'Help',
		icon: '?',
		keepOpen: true,
		action: () => showHelp(topic, query.trim())
	});
	function results(
		text: string,
		found: Command[],
		context: HelpContext,
		browse: boolean
	): Command[] {
		const asked = text.trim();
		if (!asked)
			return browse
				? HELP.filter((topic) => available(topic, context)).map((topic) => helpItem(topic, context))
				: found;
		const answers = searchHelp(asked).map((topic) => helpItem(topic, context));
		const askAI: Command = {
			id: 'ask-ai',
			label: `Ask AI: ${asked}`,
			detail: 'Get an answer about the platform from one of your models',
			group: 'Help',
			icon: '✦',
			keepOpen: true,
			action: () => showHelp(null, asked)
		};
		return looksLikeQuestion(asked) ? [...answers, ...found, askAI] : [...found, ...answers, askAI];
	}
	$: filtered = results(query, matching, helpContext, browsing);
	$: if (selectedIndex >= filtered.length) selectedIndex = Math.max(0, filtered.length - 1);
	$: modules = [
		{ label: 'Intelligence state', value: coreStateLabel[actualState], detail: scope },
		{
			label: 'Available models',
			value: ($models ?? []).length,
			detail: $zeaTelemetry.model || 'Select a model in chat'
		},
		{
			label: 'Active tasks',
			value: $zeaTelemetry.taskCount,
			detail: 'Main conversation activity',
			...($zeaTelemetry.hasConversation
				? { actionLabel: 'View activity', action: openActivity }
				: {})
		},
		{
			label: 'Workspace',
			value: 'Cowork Home',
			detail: 'Tasks, reports and files',
			actionLabel: 'Open workspace',
			action: () => openPage('/home', 'Cowork Home')
		},
		{
			label: 'Conversation',
			value: 'New chat',
			detail: 'Start a conversation',
			actionLabel: 'Open chat',
			action: newChat
		},
		{
			label: 'Deliverables',
			value: $zeaTelemetry.artifactCount,
			detail: 'Artifacts in the main conversation',
			...($zeaTelemetry.artifactCount > 0
				? { actionLabel: 'Open artifacts', action: openArtifacts }
				: {
						actionLabel: 'Open saved files',
						action: () => openPage('/home?section=files', 'Files')
					})
		}
	] satisfies HologramModule[];
	$: if (mounted) {
		document.documentElement.dataset.zeaCommand = $zeaCommandMode ? 'on' : 'off';
		document.documentElement.dataset.zeaActivity = actualState;
		if (!$zeaCommandMode) closePalette();
	}
	// Reset only when the palette opens. Done in a function so that the search box being removed
	// (while an answer is shown) cannot re-run it.
	let wasOpen = false;
	function paletteChanged(open: boolean) {
		if (open && !wasOpen) {
			query = '';
			selectedIndex = 0;
			help = null;
			browsing = false;
			tick().then(() => {
				requestAnimationFrame(() => searchInput?.focus());
			});
		}
		wasOpen = open;
	}
	$: paletteChanged(mounted && $zeaPaletteOpen);
	$: if (mounted) {
		$zeaCompanionMinimized;
		$zeaCommandMode;
		tick().then(resize);
	}
	onMount(() => {
		mounted = true;
		try {
			const saved = JSON.parse(localStorage.getItem('zeaCompanionPosition') ?? 'null');
			if (saved && Number.isFinite(saved.x) && Number.isFinite(saved.y))
				position = { x: clamp(saved.x), y: clamp(saved.y) };
		} catch {}
		resize();
		window.addEventListener('resize', resize);
		window.addEventListener('pointermove', moveDrag);
		window.addEventListener('pointerup', stopDrag);
		window.addEventListener('pointercancel', stopDrag);
		document.addEventListener('pointerdown', unlockAudio, true);
		document.addEventListener('keydown', unlockAudio, true);
		let previous = get(zeaTelemetry);
		const unsubscribe = zeaTelemetry.subscribe((next) => {
			const running = ['working', 'thinking', 'generating', 'creating', 'searching'].includes(
				previous.state
			);
			if (
				running &&
				previous.chatId &&
				previous.chatId === next.chatId &&
				(next.state === 'completed' || next.state === 'error')
			)
				playTone(next.state === 'error');
			previous = next;
		});
		return () => {
			unsubscribe();
			window.removeEventListener('resize', resize);
			window.removeEventListener('pointermove', moveDrag);
			window.removeEventListener('pointerup', stopDrag);
			window.removeEventListener('pointercancel', stopDrag);
			document.removeEventListener('pointerdown', unlockAudio, true);
			document.removeEventListener('keydown', unlockAudio, true);
			if (audio) void audio.close().catch(() => {});
			closePalette();
			delete document.documentElement.dataset.zeaCommand;
			delete document.documentElement.dataset.zeaActivity;
		};
	});
</script>

{#if $zeaCommandMode}
	<div
		class="zea-companion"
		class:minimized={$zeaCompanionMinimized}
		class:dragging={!!drag?.moved}
		class:controlsOpen
		class:controlsAbove={position.y > 0.75}
		style:left={`${8 + position.x * Math.max(1, screenW - widgetW - 16)}px`}
		style:top={`${8 + position.y * Math.max(1, screenH - widgetH - 16)}px`}
		bind:this={widget}
		aria-label="Zea floating AI companion"
	>
		{#if $zeaCompanionMinimized}
			<button
				type="button"
				class="companion-restore"
				aria-label="Restore AI companion"
				title="Restore AI companion"
				on:pointerdown={startDrag}
				on:click|capture={guardToyClick}
				on:keydown={moveWithKeys}
				on:click={() => zeaCompanionMinimized.set(false)}
				><ZeaRobot compact state={actualState} /></button
			>
		{:else}
			<div
				class="companion-core"
				role="presentation"
				title={coreStateLabel[actualState] + ' · Drag to move · Tap to open'}
				on:pointerdown={startDrag}
				on:click|capture={guardToyClick}
				on:keydown={moveWithKeys}
				on:contextmenu={openToyMenu}
			>
				<ZeaCore mini cinematic expandable state={actualState} hologramModules={modules}
					><ZeaRobot state={actualState} level={$zeaTelemetry.audioLevel ?? 0} /></ZeaCore
				>
			</div>
			<div class="companion-menu">
				<div class="companion-state" data-state={actualState} title={scope}>
					{coreStateLabel[actualState]}
				</div>

				<div class="companion-actions">
					<button
						type="button"
						class="companion-command"
						on:click={openPalette}
						aria-label="Commands"
						title="Commands">⌘</button
					><button
						type="button"
						aria-label="Neural intelligence map"
						title="Neural intelligence map"
						on:click={() => zeaMapOpen.set(true)}>◎</button
					>{#if canVoice}<button
							type="button"
							aria-label="Start voice conversation"
							title="Voice conversation"
							on:click={openVoice}>◍</button
						>{/if}<button
						type="button"
						aria-label="Reminders and assistant settings"
						title="Personal assistant"
						on:click={() => zeaAssistantOpen.set(true)}>⏰</button
					><button
						type="button"
						aria-label="Minimize AI companion"
						title="Minimize companion"
						on:click={() => {
							controlsOpen = false;
							zeaCompanionMinimized.set(true);
						}}>−</button
					>
				</div>
			</div>
		{/if}
		<ZeaReminderBubble alignRight={position.x > 0.5} alignBottom={position.y > 0.5} {openPage} />
	</div>
{/if}
<ZeaAssistantPanel {canNotes} {canCalendar} />
<ZeaAppearancePanel />
<ZeaNeuralMap
	{openActivity}
	{openArtifacts}
	openWorkspace={() => openPage(canWorkspace ? '/workspace' : '/home', 'Workspace')}
	openFiles={() => openPage('/home?section=files', 'Files')}
/>
{#if $zeaPaletteOpen && $zeaCommandMode}
	<Modal
		bind:show={$zeaPaletteOpen}
		size="lg"
		ariaLabel="Zea command palette"
		className="zea-palette-modal max-h-[85dvh] overflow-hidden"
	>
		<div class="zea-palette">
			<header>
				<span class="palette-orbit" aria-hidden="true">Z</span>
				<div>
					<small>ZEA COWORK / COMMAND MODE</small>
					<h2>What would you like to do?</h2>
					<p>{scope} · {coreStateLabel[actualState]}</p>
				</div>
				<button
					type="button"
					class="palette-close"
					aria-label="Close command palette"
					on:click={closePalette}>×</button
				>
			</header>
			{#if help}
				<ZeaHelpAnswer
					topic={help.topic}
					question={help.question}
					context={helpContext}
					onBack={backToResults}
					onGo={goTo}
				/>
			{:else}
				<div class="palette-input">
					<span aria-hidden="true">⌕</span><input
						bind:this={searchInput}
						bind:value={query}
						aria-label="Search commands or ask a question"
						placeholder="Search, or ask: where do I add models?"
						on:input={() => (selectedIndex = 0)}
						on:keydown={selectWithKeyboard}
					/><kbd>ESC</kbd>
				</div>
				<div class="palette-context">
					<span
						>{route.startsWith('/admin')
							? 'ADMIN WORKSPACE'
							: $zeaTelemetry.hasConversation
								? 'CONVERSATION ACCESS'
								: 'WORKSPACE ACCESS'}</span
					><span>{filtered.length} results</span>
				</div>
				<div class="palette-results">
					{#each filtered as command, index (command.id)}
						<button
							type="button"
							class="zea-palette-item"
							data-selected={selectedIndex === index}
							on:mouseenter={() => (selectedIndex = index)}
							on:click={() => run(command)}
							><span class="command-icon" aria-hidden="true">{command.icon}</span><span
								class="command-body"
								><strong>{command.label}</strong><small>{command.detail}</small></span
							><span class="command-group">{command.group}</span><span
								aria-hidden="true"
								class="command-arrow">↗</span
							></button
						>
					{:else}<p class="palette-empty">Nothing here yet. Type a command or a question.</p>{/each}
				</div>
			{/if}
			<footer>
				<span><kbd>↑ ↓</kbd> Navigate <kbd>↵</kbd> Open</span><span
					>Commands act only when selected</span
				>
			</footer>
		</div>
	</Modal>
{/if}

<style>
	.zea-companion {
		position: fixed;
		z-index: 65;
		width: 106px;
		height: 116px;
		display: grid;
		place-items: center;
		isolation: isolate;
		touch-action: none;
		background: transparent !important;
		border: 0;
		box-shadow: none;
		padding: 0;
	}
	.zea-companion.minimized {
		width: 42px;
		height: 46px;
	}
	.companion-core {
		width: 106px;
		height: 116px;
		display: grid;
		place-items: center;
		cursor: grab;
		touch-action: none;
	}
	.companion-core :global(.zea-core-stage.mini) {
		width: 100%;
		height: 100%;
		cursor: grab;
	}
	.companion-core :global(.core-expand.avatar-trigger) {
		cursor: grab;
		touch-action: none;
	}
	.zea-companion.dragging .companion-core :global(.core-expand.avatar-trigger) {
		cursor: grabbing;
	}
	.companion-menu {
		position: absolute;
		top: 100%;
		left: 50%;
		transform: translateX(-50%);
		width: 140px;
		display: flex;
		flex-direction: column;
		gap: 3px;
		align-items: center;
		opacity: 0;
		visibility: hidden;
		pointer-events: none;
		transition: opacity 0.14s ease;
		z-index: 2;
	}
	.controlsAbove .companion-menu {
		top: auto;
		bottom: 100%;
	}
	.zea-companion:hover .companion-menu,
	.zea-companion:focus-within .companion-menu,
	.zea-companion.controlsOpen .companion-menu {
		opacity: 1;
		visibility: visible;
		pointer-events: auto;
	}
	.zea-companion.dragging .companion-menu {
		opacity: 0;
		visibility: hidden;
		pointer-events: none;
	}
	.companion-state {
		font:
			600 9px ui-monospace,
			monospace;
		color: var(--zea-accent);
		line-height: 1.25;
		text-align: center;
		max-width: 100%;
		white-space: nowrap;
		text-shadow: 0 1px var(--app-bg);
	}
	.companion-state[data-state='error'] {
		color: #dc514f !important;
	}
	.companion-state[data-state='completed'] {
		color: #18845b !important;
	}
	:global(.dark) .companion-state[data-state='completed'] {
		color: #6cf0b4 !important;
	}
	.companion-actions {
		display: flex;
		gap: 4px;
		justify-content: center;
		align-items: center;
	}
	.companion-actions button {
		width: 24px;
		height: 24px;
		display: grid;
		place-items: center;
		border: 1px solid var(--zea-line);
		background: var(--zea-panel);
		color: var(--zea-accent);
		border-radius: 50%;
		font-size: 13px;
		line-height: 1;
		box-shadow: 0 2px 6px #0002;
	}
	.companion-actions button:hover {
		border-color: var(--zea-accent);
	}
	.companion-restore {
		display: grid;
		place-items: center;
		width: 42px;
		height: 46px;
		background: transparent !important;
		border: 0;
		cursor: grab;
		touch-action: none;
	}
	.zea-companion :is(button):focus-visible {
		outline: 2px solid var(--zea-accent);
		outline-offset: 2px;
	}
	:global(html[data-zea-motion='off']) .companion-menu {
		transition: none;
	}
	.zea-palette {
		color: var(--app-fg);
		background: var(--zea-panel);
		display: flex;
		flex-direction: column;
		max-height: 85dvh;
		min-width: 0;
		border: 1px solid var(--zea-line);
		border-radius: 11px;
		overflow: hidden;
		box-shadow: 0 0 60px #01090c66;
	}
	header {
		display: flex;
		align-items: center;
		gap: 13px;
		padding: 20px 21px 14px;
		background: radial-gradient(ellipse at 0% 0%, var(--zea-glow), transparent 75%);
		border-bottom: 1px solid var(--zea-line);
	}
	.palette-orbit {
		width: 42px;
		height: 42px;
		flex-shrink: 0;
		display: grid;
		place-items: center;
		border-radius: 50%;
		border: 1px solid var(--zea-amber);
		color: var(--zea-amber);
		font-size: 23px;
		font-weight: 700;
		box-shadow: 0 0 16px var(--zea-glow);
	}
	header > div {
		min-width: 0;
		flex: 1;
	}
	header small {
		font:
			600 9px ui-monospace,
			monospace;
		letter-spacing: 0.13em;
		color: var(--zea-accent);
	}
	h2 {
		font-size: 21px;
		letter-spacing: -0.03em;
		font-weight: 600;
		margin: 4px 0;
	}
	header p {
		font-size: 11px;
		color: var(--zea-accent);
		opacity: 0.8;
		margin: 0;
	}
	.palette-close {
		width: 29px;
		height: 29px;
		display: grid;
		place-items: center;
		font-size: 21px;
		border: 1px solid var(--zea-line);
		border-radius: 5px;
		color: var(--zea-accent);
	}
	.palette-input {
		display: flex;
		align-items: center;
		gap: 10px;
		background: var(--zea-chrome);
		border: 1px solid var(--zea-line);
		border-radius: 7px;
		margin: 13px 17px 8px;
		padding: 8px 12px;
		color: var(--zea-accent);
	}
	.palette-input:focus-within {
		border-color: var(--zea-accent);
	}
	.palette-input input {
		flex: 1;
		min-width: 0;
		outline: none;
		font-size: 14px;
		color: var(--app-fg);
		background: none;
		border: 0;
		padding: 7px 0;
	}
	kbd {
		font:
			9px ui-monospace,
			monospace;
		border: 1px solid var(--zea-line);
		border-radius: 3px;
		padding: 3px 5px;
		color: var(--zea-accent);
	}
	.palette-context {
		display: flex;
		justify-content: space-between;
		padding: 5px 18px 9px;
		color: var(--zea-accent);
		font:
			9px ui-monospace,
			monospace;
		letter-spacing: 0.08em;
	}
	.palette-results {
		min-height: 0;
		flex: 1;
		overflow: auto;
		padding: 0 13px 10px;
		scrollbar-width: thin;
	}
	.zea-palette-item {
		display: flex;
		align-items: center;
		gap: 10px;
		padding: 9px 10px;
		width: 100%;
		text-align: left;
		min-width: 0;
		border: 1px solid transparent;
		border-radius: 6px;
		margin: 2px 0;
	}
	.zea-palette-item[data-selected='true'] {
		background: var(--zea-glow);
		border-color: var(--zea-line);
		box-shadow: inset 2px 0 var(--zea-accent);
	}
	.command-icon {
		width: 34px;
		height: 34px;
		display: grid;
		place-items: center;
		flex-shrink: 0;
		background: var(--zea-chrome);
		border: 1px solid var(--zea-line);
		border-radius: 7px;
		color: var(--zea-amber);
		font-size: 17px;
	}
	.command-body {
		flex: 1;
		min-width: 0;
		display: flex;
		flex-direction: column;
		gap: 3px;
	}
	.command-body strong {
		font-size: 13px;
		font-weight: 550;
	}
	.command-body small {
		font-size: 11px;
		color: var(--color-base-500);
		line-height: 1.35;
	}
	:global(.dark) .command-body small {
		color: var(--color-base-400);
	}
	.command-group {
		font:
			9px ui-monospace,
			monospace;
		color: var(--zea-accent);
		white-space: nowrap;
		opacity: 0.75;
	}
	.command-arrow {
		font-size: 12px;
		color: var(--zea-accent);
	}
	.palette-empty {
		padding: 24px;
		text-align: center;
		font-size: 13px;
		opacity: 0.7;
	}
	footer {
		display: flex;
		justify-content: space-between;
		gap: 10px;
		border-top: 1px solid var(--zea-line);
		padding: 11px 17px;
		color: var(--zea-accent);
		font-size: 10px;
	}
	@media (max-width: 600px) {
		.zea-companion:not(.minimized) {
			width: 81px;
			height: 89px;
		}
		.companion-core {
			width: 81px;
			height: 89px;
		}
		.companion-menu {
			width: 140px;
		}
		header {
			padding: 14px 12px;
			gap: 9px;
		}
		h2 {
			font-size: 17px;
		}
		.palette-orbit {
			width: 34px;
			height: 34px;
			font-size: 18px;
		}
		.command-group {
			display: none;
		}
		.palette-input {
			margin-inline: 10px;
		}
		.palette-results {
			padding-inline: 7px;
		}
		footer span:last-child {
			display: none;
		}
	}
</style>
