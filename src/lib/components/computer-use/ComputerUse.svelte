<script lang="ts">
	import { getContext, onDestroy, onMount } from 'svelte';
	import { toast } from 'svelte-sonner';
	import { models } from '$lib/stores';
	import { transcribeAudio } from '$lib/apis/audio';
	import { VoiceListener } from './voice';
	import ComputerUsePanel from './ComputerUsePanel.svelte';
	import {
		clearHistory,
		confirmAction,
		createPairingCode,
		forgetDevice,
		listDevices,
		type Device,
		deleteTask,
		disconnectAgent,
		getStatus,
		getTask,
		listTasks,
		pauseTask,
		resumeTask,
		startTask,
		askLive,
		getLiveFrame,
		liveStart,
		liveStop,
		type LiveReply,
		stopAll,
		stopTask,
		type Mode,
		type Status,
		type TaskDetail,
		type TaskSummary
	} from '$lib/apis/computeruse';

	const i18n: any = getContext('i18n');

	const MODE_INFO: Record<Mode, { label: string; help: string }> = {
		dry_run: {
			label: 'Dry run',
			help: 'Plans the steps and shows them. Nothing is done on your computer.'
		},
		guide: {
			label: 'Guide',
			help: 'Shows you what to click and where. You do the clicking; nothing is done for you.'
		},
		drive: {
			label: 'Drive',
			help: 'Zea controls your mouse and keyboard to do the task. Sensitive steps ask you first.'
		},
		background: {
			label: 'Background',
			help: 'Zea works inside one app you choose without using your mouse or keyboard, so you can keep working. Only works with apps whose controls Windows can operate.'
		}
	};
	const STATE_LABEL: Record<string, string> = {
		queued: 'Starting',
		running: 'Working',
		paused: 'Paused',
		waiting_confirmation: 'Waiting for your approval',
		completed: 'Completed',
		failed: 'Failed',
		stopped: 'Stopped',
		needs_input: 'Needs your input'
	};
	const FINISHED = ['completed', 'failed', 'stopped', 'needs_input'];

	let status: Status | null = null;
	let history: TaskSummary[] = [];
	let active: TaskDetail | null = null;
	let viewing: TaskDetail | null = null;

	let goal = '';
	let mode: Mode = 'dry_run';
	let modelId = '';
	let confirmEvery = false;
	let targetApp = '';
	let busy = false;

	let pairingCode = '';
	let devices: Device[] = [];
	let waitingForApp = false;
	let installing = false; // the app is being downloaded because it does not seem to be installed
	let waitingTimer: ReturnType<typeof setTimeout> | undefined;
	let pairingLeft = 0;
	let timer: ReturnType<typeof setInterval> | undefined;
	let countdown: ReturnType<typeof setInterval> | undefined;

	$: modelList = ($models ?? []).filter((m: any) => !m?.info?.meta?.hidden);
	$: if (!modelId && modelList.length) {
		const vision = modelList.find((m: any) => m?.info?.meta?.capabilities?.vision);
		modelId = (vision ?? modelList[0]).id;
	}
	$: selectedModel = modelList.find((m: any) => m.id === modelId) as any;
	$: visionKnown = selectedModel?.info?.meta?.capabilities?.vision;
	$: agentOnline = !!status?.agent?.connected;
	$: running = !!active && !FINISHED.includes(active.status);
	$: serverUrl = typeof window !== 'undefined' ? window.location.origin : '';

	async function refresh() {
		try {
			status = await getStatus();
			if (status.active_task_id) {
				active = await getTask(status.active_task_id);
			} else if (active && !FINISHED.includes(active.status)) {
				active = await getTask(active.id);
			}
			if (!running && history.length === 0) history = await listTasks();
		} catch {
			// The server may be restarting; the next tick retries.
		}
	}

	async function loadHistory() {
		history = await listTasks();
	}

	function schedule() {
		clearInterval(timer);
		timer = setInterval(refresh, running ? 1000 : 3000);
	}
	$: (running, schedule());

	async function act(work: () => Promise<unknown>) {
		if (busy) return;
		busy = true;
		try {
			await work();
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Action failed');
		} finally {
			busy = false;
		}
	}

	async function loadDevices() {
		try {
			devices = await listDevices();
		} catch {
			devices = [];
		}
	}

	async function removeDevice(device: Device) {
		if (
			!window.confirm(
				$i18n.t('Remove "{{name}}"? It will disconnect and must be connected again.', {
					name: device.name
				})
			)
		)
			return;
		await act(async () => {
			await forgetDevice(device.id);
			await loadDevices();
			await refresh();
		});
	}

	/** Where the app is downloaded from. A local copy carries the one-time code so a first install connects by itself:
	 * the browser records this address with the file and the app reads the code from it. */
	function agentDownloadHref(code: string) {
		const base = status?.agent_download_url ?? '/api/v1/computer-use/agent/download';
		return base.startsWith('/') ? `${base}?code=${encodeURIComponent(code)}` : base;
	}

	function startDownload(code: string) {
		installing = true;
		const link = document.createElement('a');
		link.href = agentDownloadHref(code);
		link.download = 'ZeaAgent.exe';
		document.body.appendChild(link);
		link.click();
		link.remove();
	}

	/** Open the installed app. If nothing reacts (no window blur or tab change in a moment), it is not installed. */
	function openInstalledApp(code: string) {
		let reacted = false;
		const mark = () => (reacted = true);
		window.addEventListener('blur', mark, { once: true });
		document.addEventListener('visibilitychange', mark, { once: true });
		const link = document.createElement('a');
		link.href = `zea-agent://pair?server=${encodeURIComponent(window.location.origin)}&code=${code}`;
		link.click();
		setTimeout(() => {
			window.removeEventListener('blur', mark);
			document.removeEventListener('visibilitychange', mark);
			if (!reacted && !agentOnline && pairingCode === code) startDownload(code);
		}, 2500);
	}

	/** One click. First time: download the app (it connects by itself when opened). Otherwise: open the app. */
	async function pair() {
		await act(async () => {
			const { code, expires_in } = await createPairingCode();
			pairingCode = code;
			pairingLeft = expires_in;
			clearInterval(countdown);
			countdown = setInterval(() => {
				pairingLeft -= 1;
				if (pairingLeft <= 0) {
					pairingCode = '';
					clearInterval(countdown);
				}
			}, 1000);
			installing = false;
			waitingForApp = true;
			clearTimeout(waitingTimer);
			waitingTimer = setTimeout(() => (waitingForApp = false), 120000);
			const installedBefore =
				devices.length > 0 || localStorage.getItem('zea_agent_installed') === '1';
			if (installedBefore) openInstalledApp(code);
			else startDownload(code);
		});
	}

	// ---- Live view: a picture of your screen while it is on, and a conversation about it.
	let liveOn = false;
	let liveImage = '';
	let liveSeq = 0;
	let liveWindow = '';
	let liveBlocked: string | null = null;
	let liveTimer: ReturnType<typeof setInterval> | undefined;
	let conversation: { role: 'user' | 'assistant'; text: string }[] = [];
	let question = '';
	let asking = false;

	function pollLive() {
		clearInterval(liveTimer);
		liveTimer = setInterval(async () => {
			try {
				const frame = await getLiveFrame(liveSeq);
				if (!frame.live) {
					stopLiveLocally();
					return;
				}
				liveBlocked = frame.blocked ?? null;
				if (frame.image_b64) {
					liveImage = 'data:image/jpeg;base64,' + frame.image_b64;
					liveSeq = frame.seq ?? liveSeq;
					liveWindow = frame.active_window ?? '';
				} else if (liveBlocked) {
					liveImage = '';
				}
			} catch {
				// the server may be restarting: the next tick retries
			}
		}, 500);
	}

	function stopLiveLocally() {
		liveOn = false;
		liveImage = '';
		liveSeq = 0;
		clearInterval(liveTimer);
	}

	async function startLive() {
		await act(async () => {
			await liveStart();
			liveOn = true;
			liveSeq = 0;
			pollLive();
		});
	}

	async function stopLive() {
		stopLiveLocally();
		stopListening();
		await act(liveStop);
	}

	async function runProposedTask(task: NonNullable<LiveReply['task']>) {
		const acting = task.mode === 'drive' || task.mode === 'background';
		if (
			acting &&
			!window.confirm(
				$i18n.t('Zea wants to do this on your computer:\n\n{{goal}}\n\nMode: {{mode}}. Allow it?', {
					goal: task.goal,
					mode: $i18n.t(MODE_INFO[task.mode].label)
				})
			)
		)
			return;
		goal = task.goal;
		mode = task.mode;
		targetApp = task.target_app ?? '';
		await start();
	}

	async function askAboutScreen(text: string, spoken = false) {
		const said = text.trim();
		if (!said || asking || !modelId) return;
		asking = true;
		conversation = [...conversation, { role: 'user' as const, text: said }].slice(-12);
		try {
			const reply = await askLive(said, modelId, conversation.slice(0, -1));
			conversation = [...conversation, { role: 'assistant' as const, text: reply.say }].slice(-12);
			speak(reply.say, spoken);
			if (reply.task) await runProposedTask(reply.task);
		} catch (e) {
			const message = e instanceof Error ? e.message : 'Could not answer.';
			conversation = [...conversation, { role: 'assistant' as const, text: message }].slice(-12);
			speak(message, spoken);
		} finally {
			asking = false;
			question = '';
		}
	}

	$: if (agentOnline) {
		localStorage.setItem('zea_agent_installed', '1');
		installing = false;
		waitingForApp = false;
		pairingCode = '';
		loadDevices();
	}

	async function start() {
		await act(async () => {
			const { id } = await startTask({
				goal,
				mode,
				model_id: modelId,
				confirm_every: confirmEvery,
				target_app: targetApp.trim() || undefined
			});
			viewing = null;
			active = await getTask(id);
		});
	}

	async function finishedTask() {
		if (active && FINISHED.includes(active.status)) {
			await loadHistory();
		}
	}
	$: (active?.status, finishedTask());

	async function openTask(id: string) {
		await act(async () => {
			viewing = await getTask(id);
		});
	}

	async function remove(id: string) {
		if (!window.confirm($i18n.t('Delete this task from your history?'))) return;
		await act(async () => {
			await deleteTask(id);
			if (viewing?.id === id) viewing = null;
			await loadHistory();
		});
	}

	async function clearAll() {
		if (!window.confirm($i18n.t('Delete all Computer Use history?'))) return;
		await act(async () => {
			await clearHistory();
			viewing = null;
			history = [];
		});
	}

	const when = (seconds: number) => new Date(seconds * 1000).toLocaleString();
	const tone = (state: string) =>
		state === 'completed'
			? 'bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-300'
			: state === 'failed'
				? 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300'
				: state === 'waiting_confirmation' || state === 'needs_input'
					? 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300'
					: 'bg-base-100 text-base-700 dark:bg-base-800 dark:text-base-200';

	// ---- Voice. Uses the browser's own speech recognition and speech output, so nothing extra is installed.
	// Some browsers send the audio to their provider's speech service to transcribe it.
	const SpeechRecognitionCtor: any =
		typeof window !== 'undefined'
			? (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
			: null;
	// Preferred: Zea's own open-source speech-to-text (Whisper), which works in every browser and keeps the
	// audio on your Zea server. The browser's own recognition is only the fallback.
	const localVoice =
		typeof window !== 'undefined' &&
		!!navigator.mediaDevices?.getUserMedia &&
		typeof MediaRecorder !== 'undefined' &&
		typeof AudioContext !== 'undefined';
	const voiceSupported =
		(localVoice || !!SpeechRecognitionCtor) &&
		typeof window !== 'undefined' &&
		'speechSynthesis' in window;
	let voiceListener: VoiceListener | null = null;
	let useBrowserVoice = false;
	let listening = false;
	let live = false;
	let speakUpdates = false;
	let heard = '';
	let recognizer: any = null;
	let lastSpoken = '';

	function speak(text: string, force = false) {
		if ((!speakUpdates && !force) || !voiceSupported || !text) return;
		window.speechSynthesis.cancel();
		window.speechSynthesis.speak(new SpeechSynthesisUtterance(text));
	}

	function stopListening() {
		live = false;
		if (voiceListener) {
			voiceListener.stop();
			voiceListener = null;
		}
		if (recognizer) {
			const r = recognizer;
			recognizer = null;
			try {
				r.abort();
			} catch {}
		}
		listening = false;
	}

	async function handleUtterance(text: string) {
		const said = text.toLowerCase().trim();
		// Spoken controls work any time a task is running. Voice can stop, pause and decline, but it can
		// never approve a sensitive step: that needs a click, so misheard speech cannot authorise anything.
		if (running && active) {
			if (/^(stop|cancel|emergency stop|abort)\b/.test(said)) {
				await act(() => stopAll());
				speak($i18n.t('Stopped'));
				return;
			}
			if (/^pause\b/.test(said)) return void act(() => pauseTask(active!.id));
			if (/^(resume|continue)\b/.test(said)) return void act(() => resumeTask(active!.id));
			if (active.live?.confirmation && /^(no|decline|don't|do not)\b/.test(said)) {
				return void act(() => confirmAction(active!.id, active!.live!.confirmation!.id, false));
			}
			return;
		}
		// While Live view is on, what you say is a question or request about your screen.
		if (liveOn) {
			await askAboutScreen(text, true);
			return;
		}
		if (live) {
			goal = text;
			if (agentOnline && modelId && goal.trim().length >= 3) {
				speak($i18n.t('Starting.'));
				await start();
			}
		} else {
			goal = (goal ? goal + ' ' : '') + text;
		}
	}

	async function heardAudio(audio: Blob) {
		heard = $i18n.t('Transcribing…');
		try {
			const ext = audio.type.includes('ogg') ? 'ogg' : audio.type.includes('mp4') ? 'mp4' : 'webm';
			const file = new File([audio], `speech.${ext}`, { type: audio.type });
			const result = await transcribeAudio(
				localStorage.token,
				file,
				navigator.language?.split('-')[0]
			);
			const text = (result?.text ?? '').trim();
			heard = text;
			if (text) await handleUtterance(text);
		} catch (e) {
			heard = '';
			const reason = typeof e === 'string' ? e : 'speech-to-text is not available';
			toast.error($i18n.t('Voice input stopped: {{reason}}', { reason }));
			// Fall back to the browser's own recognition if Zea's speech-to-text cannot be used.
			if (SpeechRecognitionCtor && !useBrowserVoice) {
				const continuous = live;
				stopListening();
				useBrowserVoice = true;
				live = continuous;
				startListening(continuous);
			} else {
				stopListening();
			}
		}
	}

	async function startLocalListening(continuous: boolean) {
		const listener = new VoiceListener({
			onUtterance: async (audio) => {
				// One question: stop after the first thing you say.
				if (!continuous) stopListening();
				await heardAudio(audio);
			},
			// Speaking over Zea interrupts it.
			onSpeechStart: () => window.speechSynthesis.cancel(),
			isSpeaking: () => window.speechSynthesis.speaking
		});
		voiceListener = listener;
		listening = true;
		heard = $i18n.t('Listening…');
		try {
			await listener.start();
		} catch {
			voiceListener = null;
			listening = false;
			live = false;
			toast.error(
				$i18n.t('Zea cannot use the microphone. Allow it in your browser and try again.')
			);
			return;
		}
	}

	function startListening(continuous: boolean) {
		if (!voiceSupported || recognizer || voiceListener) return;
		if (localVoice && !useBrowserVoice) {
			void startLocalListening(continuous);
			return;
		}
		const r = new SpeechRecognitionCtor();
		r.lang = navigator.language || 'en-US';
		r.interimResults = true;
		r.continuous = continuous;
		r.onresult = (event: any) => {
			// Speaking over Zea interrupts it.
			window.speechSynthesis.cancel();
			let interim = '';
			let final = '';
			for (let i = event.resultIndex; i < event.results.length; i++) {
				const part = event.results[i][0].transcript;
				if (event.results[i].isFinal) final += part;
				else interim += part;
			}
			heard = (final || interim).trim();
			if (final.trim()) handleUtterance(final.trim());
		};
		r.onerror = (e: any) => {
			if (e.error !== 'no-speech' && e.error !== 'aborted') {
				toast.error($i18n.t('Voice input stopped: {{reason}}', { reason: e.error }));
				stopListening();
			}
		};
		r.onend = () => {
			recognizer = null;
			listening = false;
			if (live) setTimeout(() => startListening(true), 300);
		};
		recognizer = r;
		listening = true;
		r.start();
	}

	function toggleMic() {
		if (listening) stopListening();
		else startListening(false);
	}

	function toggleLive() {
		if (live) {
			stopListening();
			return;
		}
		if (
			mode === 'drive' &&
			!window.confirm(
				$i18n.t(
					'Live mode will start Drive tasks from what you say, and they control your mouse and keyboard. Continue?'
				)
			)
		)
			return;
		live = true;
		startListening(true);
	}

	function announce(state: string | undefined) {
		if (!state || state === lastSpoken) return;
		lastSpoken = state;
		if (['waiting_confirmation', 'completed', 'failed', 'stopped', 'needs_input'].includes(state)) {
			speak(
				state === 'waiting_confirmation'
					? $i18n.t('I need your approval to continue.')
					: ($i18n.t(STATE_LABEL[state] ?? state) + '. ' + (active?.summary ?? '')).slice(0, 300)
			);
		}
	}
	$: announce(active?.status);

	// ---- First-run guide
	let onboarded =
		typeof localStorage !== 'undefined' && localStorage.getItem('zea_cu_onboarded') === '1';
	function dismissGuide() {
		onboarded = true;
		localStorage.setItem('zea_cu_onboarded', '1');
	}
	function trySample() {
		goal = 'Describe what is on my screen and what I could do next.';
		mode = 'dry_run';
	}

	onMount(async () => {
		await refresh();
		await loadDevices();
		await loadHistory().catch(() => {});
		schedule();
	});
	onDestroy(() => {
		stopListening();
		clearInterval(liveTimer);
		if (liveOn) liveStop().catch(() => {});
		if (voiceSupported) window.speechSynthesis.cancel();
		clearInterval(timer);
		clearInterval(countdown);
		clearTimeout(waitingTimer);
	});

	$: shown = viewing ?? active;
</script>

<div class="h-full w-full overflow-y-auto px-4 py-6 md:px-8">
	<div class="mx-auto flex max-w-6xl flex-col gap-5">
		<header class="flex flex-wrap items-center gap-3">
			<h1 class="text-2xl font-semibold">{$i18n.t('Computer Use')}</h1>
			<span
				class="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-900/40 dark:text-amber-300"
				>{$i18n.t('Beta')}</span
			>
			<div class="ml-auto">
				<button
					class="rounded-lg bg-red-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-40"
					disabled={!running}
					on:click={() => act(stopAll)}>{$i18n.t('Stop everything')}</button
				>
			</div>
		</header>
		<p class="text-sm text-base-600 dark:text-base-300">
			{$i18n.t(
				'Describe a task. Zea looks at your screen through a small program on your computer, plans the steps and, in Drive mode, does them. Nothing runs unless you start a task, and you can stop it at any time.'
			)}
		</p>

		{#if !onboarded}
			<section
				class="rounded-2xl border border-blue-200 bg-blue-50 p-4 text-sm dark:border-blue-900 dark:bg-blue-950/30"
			>
				<div class="flex items-center">
					<h2 class="font-medium">{$i18n.t('Getting started')}</h2>
					<button class="ml-auto text-xs underline" on:click={dismissGuide}
						>{$i18n.t('Dismiss')}</button
					>
				</div>
				<ol class="mt-2 list-decimal space-y-1 pl-5">
					<li>
						{agentOnline ? '✓' : '○'}
						{$i18n.t(
							'Connect your computer (below). Zea can only see and act on it while a task runs.'
						)}
					</li>
					<li>
						{modelId && visionKnown !== false ? '✓' : '○'}
						{$i18n.t(
							'Choose a model that can read images, such as Gemini, and use Settings > Test to check it.'
						)}
					</li>
					<li>
						○ {$i18n.t('Try a safe first task:')}
						<button class="ml-1 underline" on:click={trySample}
							>{$i18n.t('Fill in a sample Dry run')}</button
						>
						— {$i18n.t('it only describes what it sees and does nothing.')}
					</li>
					<li>
						○ {$i18n.t(
							'Dry run plans, Guide shows where to click, Drive acts. Stop works at any time, and moving your mouse stops a Drive task.'
						)}
					</li>
				</ol>
			</section>
		{/if}

		<!-- Desktop agent -->
		<section class="rounded-2xl border border-base-200 p-4 dark:border-base-800">
			<div class="flex flex-wrap items-center gap-3">
				<span
					class="size-2.5 rounded-full {agentOnline ? 'bg-green-500' : 'bg-base-400'}"
					aria-hidden="true"
				></span>
				<h2 class="font-medium">{$i18n.t('Your computer')}</h2>
				{#if agentOnline}
					<span class="text-sm text-base-600 dark:text-base-300">
						{status?.agent?.name} · {status?.agent?.os}
						{#if status?.agent?.screen}· {status.agent.screen.width}×{status.agent.screen
								.height}{/if}
					</span>
					<button
						class="ml-auto rounded-lg border border-base-300 px-3 py-1 text-sm hover:bg-base-100 dark:border-base-700 dark:hover:bg-base-900"
						disabled={busy || running}
						on:click={() => act(disconnectAgent)}>{$i18n.t('Disconnect')}</button
					>
				{:else}
					<span class="text-sm text-base-600 dark:text-base-300">{$i18n.t('Not connected')}</span>
					<button
						class="ml-auto rounded-lg bg-base-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-base-700 dark:bg-white dark:text-base-900"
						disabled={busy}
						on:click={pair}>{$i18n.t('Connect this computer')}</button
					>
				{/if}
			</div>
			{#if !agentOnline && waitingForApp}
				<div class="mt-4 rounded-xl bg-base-100 p-3 text-sm dark:bg-base-900">
					{#if installing}
						<p class="font-medium">{$i18n.t('Downloading Zea Desktop Agent…')}</p>
						<ol class="mt-1 list-decimal space-y-1 pl-5 text-xs text-base-600 dark:text-base-300">
							<li>
								{$i18n.t(
									'Open the downloaded file "ZeaAgent.exe" (your browser shows it in its downloads list).'
								)}
							</li>
							<li>
								{$i18n.t(
									'If Windows shows a blue "protected your PC" notice, choose "More info", then "Run anyway". The app is new and not code-signed yet.'
								)}
							</li>
							<li>
								{$i18n.t(
									'The app asks you once to confirm your Zea address. Press Yes: it connects by itself.'
								)}
							</li>
						</ol>
					{:else}
						<p class="font-medium">{$i18n.t('Waiting for the Zea Desktop Agent app…')}</p>
						<p class="mt-1 text-xs text-base-600 dark:text-base-300">
							{$i18n.t(
								'Your browser may ask to open "Zea Desktop Agent": choose Open. The app then asks you once to confirm and connects by itself.'
							)}
						</p>
					{/if}
					<p class="mt-2 text-xs text-base-500">
						{$i18n.t('Download did not start, or you need it again?')}
						<a
							class="ml-1 underline"
							href={agentDownloadHref(pairingCode || 'AAAA-AAAA')}
							download="ZeaAgent.exe">{$i18n.t('Download Zea Desktop Agent (Windows)')}</a
						>
					</p>
				</div>
			{/if}
			{#if devices.length}
				<div class="mt-4">
					<p class="text-xs font-medium text-base-500">
						{$i18n.t('Computers connected to your account')}
					</p>
					<ul class="mt-1 space-y-1">
						{#each devices as device (device.id)}
							<li class="flex items-center gap-2 text-sm">
								<span
									class="size-2 rounded-full {device.connected ? 'bg-green-500' : 'bg-base-400'}"
								></span>
								<span class="min-w-0 flex-1 truncate">{device.name}</span>
								<span class="hidden text-xs text-base-500 sm:inline"
									>{$i18n.t('last seen')} {when(device.last_seen)}</span
								>
								<button
									class="text-xs text-red-600 underline"
									disabled={busy || running}
									on:click={() => removeDevice(device)}>{$i18n.t('Remove')}</button
								>
							</li>
						{/each}
					</ul>
				</div>
			{/if}
			<details class="mt-3 text-xs text-base-500">
				<summary class="cursor-pointer"
					>{$i18n.t('Advanced: run the agent from a terminal instead')}</summary
				>
				<ol class="mt-2 list-decimal space-y-1 pl-5">
					<li>
						{$i18n.t('Download')}
						<a class="underline" href="/static/zea-agent/zea_agent.py" download>zea_agent.py</a>
						·
						<a class="underline" href="/static/zea-agent/requirements.txt" download
							>requirements.txt</a
						>
					</li>
					<li>
						<code>pip install -r requirements.txt</code>, {$i18n.t('then')}
						<code>python zea_agent.py --server {serverUrl} --code {pairingCode || 'CODE'}</code>
					</li>
				</ol>
			</details>
		</section>

		<!-- Live view -->
		{#if agentOnline}
			<section class="rounded-2xl border border-base-200 p-4 dark:border-base-800">
				<div class="flex flex-wrap items-center gap-3">
					<span
						class="size-2.5 rounded-full {liveOn ? 'bg-red-500' : 'bg-base-400'}"
						aria-hidden="true"
					></span>
					<h2 class="font-medium">{$i18n.t('Live view')}</h2>
					<span class="text-sm text-base-600 dark:text-base-300"
						>{liveOn
							? $i18n.t('Zea can see your screen right now. Press Esc twice to stop.')
							: $i18n.t(
									'Off. Turn it on to ask Zea about your screen, out loud or by typing.'
								)}</span
					>
					<div class="ml-auto flex gap-2">
						{#if liveOn}
							{#if voiceSupported}
								<button
									class="rounded-lg border px-3 py-1 text-sm {listening
										? 'border-red-500 text-red-600'
										: 'border-base-300 dark:border-base-700'}"
									on:click={() => (listening ? stopListening() : startListening(true))}
									aria-pressed={listening}
									>{listening ? $i18n.t('Stop talking') : $i18n.t('Talk to Zea')}</button
								>
							{/if}
							<button class="rounded-lg bg-red-600 px-3 py-1 text-sm text-white" on:click={stopLive}
								>{$i18n.t('Stop live view')}</button
							>
						{:else}
							<button
								class="rounded-lg bg-base-900 px-3 py-1.5 text-sm font-medium text-white dark:bg-white dark:text-base-900"
								disabled={busy}
								on:click={startLive}>{$i18n.t('Start live view')}</button
							>
						{/if}
					</div>
				</div>
				{#if !liveOn}
					<p class="mt-2 text-xs text-base-500">
						{$i18n.t(
							'While it is on, small pictures of your screen are sent to this page and, when you ask something, to the AI model you chose. Pictures are kept in memory only. Windows on your never-capture list (password managers) are skipped.'
						)}
					</p>
				{:else}
					<div class="mt-3 grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
						<div>
							{#if liveImage}
								<img
									class="block w-full rounded-xl border border-base-200 dark:border-base-800"
									alt={$i18n.t('Live picture of your screen')}
									src={liveImage}
								/>
								<p class="mt-1 text-xs text-base-500">{liveWindow}</p>
							{:else if liveBlocked}
								<p class="rounded-xl bg-amber-50 p-3 text-sm dark:bg-amber-950/40">
									{$i18n.t('Paused: "{{window}}" is on your never-capture list.', {
										window: liveBlocked
									})}
								</p>
							{:else}
								<p class="text-sm text-base-500">{$i18n.t('Waiting for the first picture…')}</p>
							{/if}
						</div>
						<div class="flex min-h-40 flex-col gap-2">
							<ul class="flex-1 space-y-2 overflow-y-auto text-sm">
								{#each conversation as turn}
									<li class={turn.role === 'user' ? 'text-right' : ''}>
										<span
											class="inline-block rounded-xl px-3 py-1.5 {turn.role === 'user'
												? 'bg-base-900 text-white dark:bg-white dark:text-base-900'
												: 'bg-base-100 dark:bg-base-900'}">{turn.text}</span
										>
									</li>
								{:else}
									<li class="text-xs text-base-500">
										{$i18n.t(
											'Ask anything about your screen, for example "Where do I click to export this?". Zea can point at it on your screen.'
										)}
									</li>
								{/each}
							</ul>
							<form class="flex gap-2" on:submit|preventDefault={() => askAboutScreen(question)}>
								<input
									class="min-w-0 flex-1 rounded-lg border border-base-300 bg-transparent p-2 text-sm dark:border-base-700"
									placeholder={$i18n.t('Ask about your screen')}
									bind:value={question}
									maxlength="1000"
								/>
								<button
									class="rounded-lg border border-base-300 px-3 text-sm dark:border-base-700"
									disabled={asking || !question.trim()}>{asking ? '…' : $i18n.t('Ask')}</button
								>
							</form>
						</div>
					</div>
				{/if}
			</section>
		{/if}

		<div class="grid gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
			<!-- New task -->
			<section
				class="flex flex-col gap-3 rounded-2xl border border-base-200 p-4 dark:border-base-800"
			>
				<h2 class="font-medium">{$i18n.t('New task')}</h2>
				<textarea
					class="min-h-24 w-full resize-y rounded-lg border border-base-300 bg-transparent p-2 text-sm dark:border-base-700"
					placeholder={$i18n.t('For example: Open Notepad and type a short meeting summary.')}
					bind:value={goal}
					maxlength="2000"
					disabled={running}
				></textarea>

				{#if voiceSupported}
					<div class="flex flex-wrap items-center gap-2 text-sm">
						<button
							class="rounded-lg border px-3 py-1 {listening && !live
								? 'border-red-500 text-red-600'
								: 'border-base-300 dark:border-base-700'}"
							on:click={toggleMic}
							disabled={live}
							aria-pressed={listening && !live}
							>{listening && !live ? $i18n.t('Stop listening') : $i18n.t('Speak')}</button
						>
						<button
							class="rounded-lg border px-3 py-1 {live
								? 'border-red-500 text-red-600'
								: 'border-base-300 dark:border-base-700'}"
							on:click={toggleLive}
							aria-pressed={live}>{live ? $i18n.t('Live: on') : $i18n.t('Live mode')}</button
						>
						<label class="flex items-center gap-1 text-xs">
							<input type="checkbox" bind:checked={speakUpdates} />
							{$i18n.t('Speak updates')}
						</label>
						{#if listening && heard}<span class="text-xs italic text-base-500">“{heard}”</span>{/if}
					</div>
					{#if live}
						<p class="text-xs text-base-500">
							{$i18n.t(
								'Live: say what you want and it starts. Say "stop", "pause" or "resume" any time. Sensitive steps can only be approved by clicking Allow.'
							)}
						</p>
					{/if}
				{:else}
					<p class="text-xs text-base-500">
						{$i18n.t(
							'Voice input needs a browser with speech recognition, such as Chrome or Edge.'
						)}
					</p>
				{/if}

				<fieldset class="flex flex-col gap-1" disabled={running}>
					<legend class="mb-1 text-sm font-medium">{$i18n.t('Mode')}</legend>
					{#each Object.entries(MODE_INFO) as [key, info]}
						<label class="flex cursor-pointer items-start gap-2 text-sm">
							<input type="radio" name="mode" value={key} bind:group={mode} class="mt-1" />
							<span><strong>{$i18n.t(info.label)}</strong> — {$i18n.t(info.help)}</span>
						</label>
					{/each}
					{#if mode === 'background' || targetApp.trim()}
						<label class="mt-1 flex flex-col gap-1 text-sm">
							<span class="font-medium">
								{mode === 'background'
									? $i18n.t('Application to work in (part of its window title)')
									: $i18n.t('Only this application (optional, part of its window title)')}
							</span>
							<input
								class="rounded-lg border border-base-300 bg-transparent p-2 dark:border-base-700"
								placeholder={$i18n.t('For example: Notepad')}
								bind:value={targetApp}
								maxlength="120"
							/>
							<span class="text-xs text-base-500">
								{mode === 'background'
									? $i18n.t(
											'The window must be open and not minimized. Only that window is captured, even if other windows cover it. If it already holds your own content, Zea shows you the window and asks before anything is sent to the AI model.'
										)
									: $i18n.t(
											'Private mode: only that window is captured, and input is refused if it is not the window in front.'
										)}
							</span>
						</label>
					{:else}
						<p class="mt-1 text-xs text-base-500">
							{$i18n.t(
								'Tip: type an application name below to capture only that window (private mode).'
							)}
						</p>
						<input
							class="rounded-lg border border-base-300 bg-transparent p-2 text-sm dark:border-base-700"
							placeholder={$i18n.t('Only this application (optional)')}
							bind:value={targetApp}
							maxlength="120"
						/>
					{/if}
				</fieldset>

				<label class="flex flex-col gap-1 text-sm">
					<span class="font-medium">{$i18n.t('Model')}</span>
					<select
						class="rounded-lg border border-base-300 bg-transparent p-2 dark:border-base-700 dark:bg-base-900"
						bind:value={modelId}
						disabled={running}
					>
						{#each modelList as m}
							<option value={m.id}>{m.name ?? m.id}</option>
						{/each}
					</select>
					{#if visionKnown === false}
						<span class="text-xs text-amber-700 dark:text-amber-300">
							{$i18n.t(
								'This model is not marked as able to read images. It will work from the list of controls and on-screen text only, which is less reliable. A vision model, such as Gemini, works best.'
							)}
						</span>
					{:else}
						<span class="text-xs text-base-500">
							{$i18n.t('The screenshot is sent to this model through your existing connection.')}
						</span>
					{/if}
				</label>

				{#if mode === 'drive'}
					<label class="flex items-center gap-2 text-sm">
						<input type="checkbox" bind:checked={confirmEvery} disabled={running} />
						{$i18n.t('Ask me before every step')}
					</label>
				{/if}

				<button
					class="rounded-lg bg-base-900 px-4 py-2 text-sm font-medium text-white hover:bg-base-700 disabled:opacity-40 dark:bg-white dark:text-base-900"
					disabled={busy ||
						running ||
						!agentOnline ||
						goal.trim().length < 3 ||
						!modelId ||
						(mode === 'background' && !targetApp.trim())}
					on:click={start}
					>{agentOnline ? $i18n.t('Start') : $i18n.t('Connect your computer first')}</button
				>
			</section>

			<!-- Live view -->
			<section
				class="flex min-h-64 flex-col gap-3 rounded-2xl border border-base-200 p-4 dark:border-base-800"
			>
				{#if shown}
					<div class="flex flex-wrap items-center gap-2">
						<span class="rounded-full px-2 py-0.5 text-xs font-medium {tone(shown.status)}"
							>{$i18n.t(STATE_LABEL[shown.status] ?? shown.status)}</span
						>
						<span class="text-xs text-base-500"
							>{$i18n.t(MODE_INFO[shown.mode]?.label ?? shown.mode)}</span
						>
						<span class="truncate text-sm font-medium">{shown.goal}</span>
						{#if shown === active && running}
							<div class="ml-auto flex gap-2">
								{#if shown.live?.paused || shown.status === 'paused'}
									<button
										class="rounded-lg border border-base-300 px-3 py-1 text-sm dark:border-base-700"
										on:click={() => act(() => resumeTask(shown.id))}>{$i18n.t('Resume')}</button
									>
								{:else}
									<button
										class="rounded-lg border border-base-300 px-3 py-1 text-sm dark:border-base-700"
										on:click={() => act(() => pauseTask(shown.id))}>{$i18n.t('Pause')}</button
									>
								{/if}
								<button
									class="rounded-lg bg-red-600 px-3 py-1 text-sm text-white"
									on:click={() => act(() => stopTask(shown.id))}>{$i18n.t('Stop')}</button
								>
							</div>
						{/if}
					</div>

					{#if shown.live?.confirmation}
						<div
							class="rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm dark:border-amber-700 dark:bg-amber-950/40"
						>
							<p class="font-medium">
								{$i18n.t('Zea wants to:')}
								{shown.live.confirmation.description}
							</p>
							<p class="mt-1 text-xs">{shown.live.confirmation.reason}</p>
							<div class="mt-2 flex gap-2">
								<button
									class="rounded-lg bg-green-600 px-3 py-1 text-white"
									on:click={() =>
										act(() => confirmAction(shown.id, shown.live?.confirmation?.id ?? '', true))}
									>{$i18n.t('Allow')}</button
								>
								<button
									class="rounded-lg border border-base-300 px-3 py-1 dark:border-base-700"
									on:click={() =>
										act(() => confirmAction(shown.id, shown.live?.confirmation?.id ?? '', false))}
									>{$i18n.t('Decline')}</button
								>
							</div>
						</div>
					{/if}

					{#if shown.live?.preview?.image_b64}
						<div
							class="relative overflow-hidden rounded-xl border border-base-200 dark:border-base-800"
						>
							<img
								class="block w-full"
								alt={$i18n.t('Current screen')}
								src={'data:image/jpeg;base64,' + shown.live.preview.image_b64}
							/>
							{#each shown.live.guide ?? [] as step (step.seq)}
								{#if step.point}
									<div
										class="pointer-events-none absolute flex size-6 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full border-2 border-red-500 bg-red-500/30 text-[10px] font-bold text-white"
										style="left:{(step.point.x / step.image_size.width) * 100}%;top:{(step.point.y /
											step.image_size.height) *
											100}%"
									>
										{step.seq}
									</div>
								{/if}
							{/each}
						</div>
						<p class="text-xs text-base-500">
							{shown.live.preview.active_window} · {$i18n.t(
								'latest screenshot, kept only in memory'
							)}
						</p>
					{/if}

					{#if shown.summary}
						<p class="rounded-lg bg-base-100 p-2 text-sm dark:bg-base-900">{shown.summary}</p>
					{/if}

					{#if shown.live?.guide?.length}
						<ol class="list-decimal space-y-1 pl-5 text-sm">
							{#each shown.live.guide as step (step.seq)}
								<li>
									{step.instruction}{#if step.target}
										<em class="text-base-500">({step.target})</em>{/if}
								</li>
							{/each}
						</ol>
					{/if}

					{#if shown.actions?.length}
						<ul class="space-y-1 text-sm">
							{#each shown.actions as action (action.id)}
								<li class="flex items-start gap-2">
									<span class="mt-0.5 w-5 shrink-0 text-xs text-base-500">{action.seq}</span>
									<span class="flex-1">
										{action.description}
										{#if action.risk}<span
												class="ml-1 rounded bg-amber-100 px-1 text-xs text-amber-800 dark:bg-amber-900/40 dark:text-amber-300"
												>{$i18n.t('sensitive')}</span
											>{/if}
										{#if action.error}<span class="block text-xs text-red-600">{action.error}</span
											>{/if}
									</span>
									<span class="text-xs text-base-500">{action.status}</span>
								</li>
							{/each}
						</ul>
					{/if}

					{#if shown.live?.notes?.length}
						<details class="text-xs text-base-500">
							<summary class="cursor-pointer">{$i18n.t('Activity notes')}</summary>
							<ul class="mt-1 space-y-0.5">
								{#each shown.live.notes as note}<li>{note}</li>{/each}
							</ul>
						</details>
					{/if}

					{#if viewing}
						<button class="self-start text-sm underline" on:click={() => (viewing = null)}
							>{$i18n.t('Back')}</button
						>
					{/if}
				{:else}
					<div class="m-auto text-center text-sm text-base-500">
						{$i18n.t('Start a task and its progress appears here.')}
					</div>
				{/if}
			</section>
		</div>

		<!-- History -->
		<section class="rounded-2xl border border-base-200 p-4 dark:border-base-800">
			<div class="mb-2 flex items-center">
				<h2 class="font-medium">{$i18n.t('History')}</h2>
				{#if history.length}
					<button class="ml-auto text-sm underline" disabled={busy || running} on:click={clearAll}
						>{$i18n.t('Clear history')}</button
					>
				{/if}
			</div>
			<p class="mb-2 text-xs text-base-500">
				{$i18n.t(
					'History keeps what was done, not screenshots, and typed text is kept only as a length.'
				)}
			</p>
			{#each history as task (task.id)}
				<div
					class="flex items-center gap-2 border-t border-base-200 py-2 text-sm dark:border-base-800"
				>
					<span class="rounded-full px-2 py-0.5 text-xs {tone(task.status)}"
						>{$i18n.t(STATE_LABEL[task.status] ?? task.status)}</span
					>
					<button
						class="min-w-0 flex-1 truncate text-left hover:underline"
						on:click={() => openTask(task.id)}>{task.goal}</button
					>
					<span class="hidden text-xs text-base-500 sm:inline">{when(task.created_at)}</span>
					<button
						class="text-xs text-red-600 underline"
						disabled={busy || (running && active?.id === task.id)}
						on:click={() => remove(task.id)}>{$i18n.t('Delete')}</button
					>
				</div>
			{:else}
				<p class="text-sm text-base-500">{$i18n.t('No tasks yet.')}</p>
			{/each}
		</section>

		<ComputerUsePanel {busy} {running} onChanged={refresh} />
	</div>
</div>
