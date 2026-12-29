<script lang="ts">
	import { getContext, onMount } from 'svelte';
	import { toast } from 'svelte-sonner';
	import { models } from '$lib/stores';
	import {
		checkModel,
		clearHistory,
		disconnectAgent,
		getDiagnostics,
		getSettings,
		saveSettings,
		type Diagnostics,
		type ModelHealth,
		type Settings
	} from '$lib/apis/computeruse';

	const i18n: any = getContext('i18n');

	export let busy = false;
	export let running = false;
	export let onChanged: () => void = () => {};

	const DEFAULTS: Settings = {
		enabled: true,
		planner_model: '',
		decision_model: '',
		fallback_models: [],
		free_models_only: false,
		confirm_every: false,
		use_ocr: true,
		risk_check: false,
		retention_days: 30,
		excluded_apps: []
	};

	let settings: Settings = { ...DEFAULTS };
	let excludedText = '';
	let diagnostics: Diagnostics | null = null;
	let health: ModelHealth | null = null;
	let checking = false;
	let saving = false;

	$: modelList = ($models ?? []).filter((m: any) => !m?.info?.meta?.hidden);
	$: mcpUrl =
		(typeof window !== 'undefined' ? window.location.origin : '') + '/api/v1/computer-use/mcp';
	$: freeModels = modelList.filter((m: any) => String(m.id).toLowerCase().endsWith(':free'));

	function useFreeModels() {
		// Every free OpenRouter model you already have, after the planner, in the order they are listed.
		settings.fallback_models = freeModels
			.map((m: any) => m.id)
			.filter((id: string) => id !== settings.planner_model)
			.slice(0, 5);
		settings.free_models_only = true;
		if (!settings.planner_model && freeModels.length) settings.planner_model = freeModels[0].id;
		settings.fallback_models = settings.fallback_models.filter(
			(id) => id !== settings.planner_model
		);
	}

	function toggleFallback(id: string, on: boolean) {
		settings.fallback_models = on
			? [...settings.fallback_models, id].slice(0, 5)
			: settings.fallback_models.filter((x) => x !== id);
	}

	$: healthModel = settings.planner_model || modelList[0]?.id || '';

	async function load() {
		try {
			settings = await getSettings();
			excludedText = settings.excluded_apps.join('\n');
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Could not load settings');
		}
	}

	async function refreshDiagnostics() {
		try {
			diagnostics = await getDiagnostics();
		} catch {
			diagnostics = null;
		}
	}

	async function save(next: Settings = settings) {
		saving = true;
		try {
			settings = await saveSettings({
				...next,
				excluded_apps: excludedText
					.split('\n')
					.map((s) => s.trim())
					.filter(Boolean)
			});
			excludedText = settings.excluded_apps.join('\n');
			toast.success($i18n.t('Settings saved'));
			onChanged();
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Could not save settings');
		} finally {
			saving = false;
		}
	}

	async function test() {
		checking = true;
		health = null;
		try {
			health = await checkModel(healthModel);
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Test failed');
		} finally {
			checking = false;
		}
	}

	async function reset() {
		if (!window.confirm($i18n.t('Reset all Computer Use settings to their defaults?'))) return;
		excludedText = '';
		await save({ ...DEFAULTS });
	}

	async function clearAllData() {
		if (!window.confirm($i18n.t('Delete all Computer Use history and disconnect your computer?')))
			return;
		try {
			await clearHistory();
			await disconnectAgent();
			toast.success($i18n.t('History cleared'));
			onChanged();
			await refreshDiagnostics();
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Could not clear');
		}
	}

	const pct = (v: number | null) => (v === null ? '–' : `${Math.round(v * 100)}%`);
	const ms = (v: number | null) => (v === null ? '–' : `${v} ms`);

	onMount(async () => {
		await load();
		await refreshDiagnostics();
	});
</script>

<section class="rounded-2xl border border-base-200 p-4 dark:border-base-800">
	<details>
		<summary class="cursor-pointer font-medium"
			>{$i18n.t('Settings, privacy and diagnostics')}</summary
		>

		<div class="mt-4 grid gap-6 md:grid-cols-2">
			<!-- Settings -->
			<div class="flex flex-col gap-3 text-sm">
				<label class="flex items-center gap-2">
					<input
						type="checkbox"
						bind:checked={settings.enabled}
						on:change={() => save()}
						disabled={running}
					/>
					<span>{$i18n.t('Computer Use (Beta) is switched on')}</span>
				</label>

				<label class="flex flex-col gap-1">
					<span class="font-medium"
						>{$i18n.t('Planner model (plans steps and reads the screen)')}</span
					>
					<select
						class="rounded-lg border border-base-300 bg-transparent p-2 dark:border-base-700 dark:bg-base-900"
						bind:value={settings.planner_model}
					>
						<option value="">{$i18n.t('The model chosen for each task')}</option>
						{#each modelList as m}<option value={m.id}>{m.name ?? m.id}</option>{/each}
					</select>
				</label>
				<label class="flex flex-col gap-1">
					<span class="font-medium">{$i18n.t('Decision model (checks that a step worked)')}</span>
					<select
						class="rounded-lg border border-base-300 bg-transparent p-2 dark:border-base-700 dark:bg-base-900"
						bind:value={settings.decision_model}
					>
						<option value="">{$i18n.t('Same as the planner')}</option>
						{#each modelList as m}<option value={m.id}>{m.name ?? m.id}</option>{/each}
					</select>
					<span class="text-xs text-base-500"
						>{$i18n.t(
							'A smaller, faster model works well here. Models come from your existing connections.'
						)}</span
					>
				</label>

				<div class="rounded-xl border border-base-200 p-3 dark:border-base-800">
					<p class="font-medium">{$i18n.t('If a model runs out of free usage')}</p>
					<p class="mt-1 text-xs text-base-500">
						{$i18n.t(
							'Zea tries the models you tick below, in order, when one is rate limited or its free usage is used up. It never uses a model you did not choose.'
						)}
					</p>
					<label class="mt-2 flex items-center gap-2">
						<input type="checkbox" bind:checked={settings.free_models_only} />
						{$i18n.t('Free models only (refuse any model whose id does not end in :free)')}
					</label>
					<button
						class="mt-2 rounded-lg border border-base-300 px-3 py-1 text-xs dark:border-base-700"
						disabled={!freeModels.length}
						on:click={useFreeModels}
						>{$i18n.t('Use my free OpenRouter models')} ({freeModels.length})</button
					>
					<div class="mt-2 max-h-40 overflow-y-auto text-xs">
						{#each modelList as m}
							<label class="flex items-center gap-2 py-0.5">
								<input
									type="checkbox"
									checked={settings.fallback_models.includes(m.id)}
									disabled={m.id === settings.planner_model}
									on:change={(e) => toggleFallback(m.id, e.currentTarget.checked)}
								/>
								<span>{m.name ?? m.id}</span>
								{#if String(m.id).toLowerCase().endsWith(':free')}
									<span
										class="rounded bg-green-100 px-1 text-green-800 dark:bg-green-900/40 dark:text-green-300"
										>{$i18n.t('free')}</span
									>
								{/if}
							</label>
						{/each}
					</div>
					{#if settings.fallback_models.length}
						<p class="mt-2 text-xs text-base-500">
							{$i18n.t('Order:')}
							{[
								settings.planner_model || $i18n.t('the model chosen for the task'),
								...settings.fallback_models
							].join(' → ')}
						</p>
					{/if}
					<p class="mt-2 text-xs text-base-500">
						{$i18n.t(
							'Free models have their own limits, can be slower and are often weaker at following steps. Models that cannot read images work from the controls and on-screen text.'
						)}
					</p>
				</div>

				<label class="flex items-center gap-2">
					<input type="checkbox" bind:checked={settings.confirm_every} />
					{$i18n.t('Ask me before every step by default')}
				</label>
				<label class="flex items-center gap-2">
					<input type="checkbox" bind:checked={settings.use_ocr} />
					{$i18n.t('Read on-screen text (OCR) when a window has no accessible controls')}
				</label>
				<label class="flex items-center gap-2">
					<input type="checkbox" bind:checked={settings.risk_check} />
					{$i18n.t(
						'Safety check: a model also reads each step and asks me first if it looks risky (one extra model call per step)'
					)}
				</label>
				<label class="flex flex-col gap-1">
					<span class="font-medium"
						>{$i18n.t('Keep history for (days, 0 = until I delete it)')}</span
					>
					<input
						type="number"
						min="0"
						max="365"
						class="w-32 rounded-lg border border-base-300 bg-transparent p-2 dark:border-base-700"
						bind:value={settings.retention_days}
					/>
				</label>
				<label class="flex flex-col gap-1">
					<span class="font-medium"
						>{$i18n.t('Never capture these applications (one window title word per line)')}</span
					>
					<textarea
						class="min-h-20 rounded-lg border border-base-300 bg-transparent p-2 dark:border-base-700"
						placeholder="1Password&#10;Bank"
						bind:value={excludedText}
					></textarea>
					<span class="text-xs text-base-500"
						>{$i18n.t(
							'If one of these windows is in front, the task stops and nothing is captured or sent to a model.'
						)}</span
					>
				</label>
				<div class="flex flex-wrap gap-2">
					<button
						class="rounded-lg bg-base-900 px-3 py-1.5 text-white disabled:opacity-40 dark:bg-white dark:text-base-900"
						disabled={saving}
						on:click={() => save()}>{$i18n.t('Save settings')}</button
					>
					<button
						class="rounded-lg border border-base-300 px-3 py-1.5 dark:border-base-700"
						disabled={saving || running}
						on:click={reset}>{$i18n.t('Reset settings')}</button
					>
					<button
						class="rounded-lg border border-red-300 px-3 py-1.5 text-red-700 dark:border-red-800 dark:text-red-300"
						disabled={busy || running}
						on:click={clearAllData}>{$i18n.t('Clear history and disconnect')}</button
					>
				</div>

				<div class="mt-2 rounded-xl border border-base-200 p-3 dark:border-base-800">
					<p class="font-medium">{$i18n.t('Test a model')}</p>
					<div class="mt-1 flex flex-wrap items-center gap-2">
						<select
							class="min-w-0 flex-1 rounded-lg border border-base-300 bg-transparent p-2 dark:border-base-700 dark:bg-base-900"
							bind:value={healthModel}
						>
							{#each modelList as m}<option value={m.id}>{m.name ?? m.id}</option>{/each}
						</select>
						<button
							class="rounded-lg border border-base-300 px-3 py-1.5 dark:border-base-700"
							disabled={checking || !healthModel}
							on:click={test}>{checking ? $i18n.t('Testing…') : $i18n.t('Test')}</button
						>
					</div>
					{#if health}
						<ul class="mt-2 text-xs">
							<li>
								{health.text_ok ? '✓' : '✗'}
								{$i18n.t('Connection and answers')}{health.text_ms ? ` (${health.text_ms} ms)` : ''}
							</li>
							<li>
								{health.vision_ok ? '✓' : health.vision_ok === null ? '–' : '✗'}
								{$i18n.t('Reads images')}{health.vision_ms ? ` (${health.vision_ms} ms)` : ''}
							</li>
							{#if health.error}<li class="text-red-600">{health.error}</li>{/if}
						</ul>
					{/if}
				</div>
			</div>

			<!-- Diagnostics + MCP -->
			<div class="flex flex-col gap-4 text-sm">
				<div>
					<div class="flex items-center">
						<p class="font-medium">{$i18n.t('Diagnostics (your last tasks)')}</p>
						<button class="ml-auto text-xs underline" on:click={refreshDiagnostics}
							>{$i18n.t('Refresh')}</button
						>
					</div>
					{#if diagnostics}
						<dl class="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
							<dt>{$i18n.t('Tasks')}</dt>
							<dd>{diagnostics.summary.tasks}</dd>
							<dt>{$i18n.t('Success rate')}</dt>
							<dd>{pct(diagnostics.summary.success_rate)}</dd>
							<dt>{$i18n.t('Actions / failed')}</dt>
							<dd>
								{diagnostics.summary.actions} / {diagnostics.summary.failed_actions} ({pct(
									diagnostics.summary.retry_rate
								)})
							</dd>
							<dt>{$i18n.t('Model time per call')}</dt>
							<dd>{ms(diagnostics.summary.avg_model_ms)}</dd>
							<dt>{$i18n.t('Screen capture')}</dt>
							<dd>{ms(diagnostics.summary.avg_observe_ms)}</dd>
							<dt>{$i18n.t('OCR')}</dt>
							<dd>{ms(diagnostics.summary.avg_ocr_ms)}</dd>
							<dt>{$i18n.t('Action time')}</dt>
							<dd>{ms(diagnostics.summary.avg_act_ms)}</dd>
							<dt>{$i18n.t('Model calls')}</dt>
							<dd>{diagnostics.summary.model_calls}</dd>
							<dt>{$i18n.t('Tokens in / out')}</dt>
							<dd>
								{diagnostics.summary.tokens_in.toLocaleString()} / {diagnostics.summary.tokens_out.toLocaleString()}
							</dd>
							<dt>{$i18n.t('Desktop agent')}</dt>
							<dd>
								{diagnostics.agent.connected
									? `${diagnostics.agent.name ?? ''} (${diagnostics.agent.seconds_since_heartbeat}s ago)`
									: $i18n.t('not connected')}
							</dd>
							<dt>{$i18n.t('OCR engine')}</dt>
							<dd>{diagnostics.engines.ocr}</dd>
						</dl>
						<p class="mt-2 text-xs text-base-500">{diagnostics.note}</p>
					{:else}
						<p class="mt-2 text-xs text-base-500">{$i18n.t('No data yet.')}</p>
					{/if}
				</div>

				<div class="rounded-xl border border-base-200 p-3 dark:border-base-800">
					<p class="font-medium">{$i18n.t('Use Computer Use from other AI tools (MCP)')}</p>
					<p class="mt-1 text-xs text-base-500">
						{$i18n.t(
							'Claude Code, Cursor, Codex and other MCP clients can use your connected computer through the same safety rules. Sensitive actions are refused there and need your approval here. Use an API key from Settings > Account as the bearer token.'
						)}
					</p>
					<pre
						class="mt-2 overflow-x-auto rounded-lg bg-base-100 p-2 text-xs dark:bg-base-900">claude mcp add --transport http zea-computer-use {mcpUrl} --header "Authorization: Bearer YOUR_API_KEY"</pre>
				</div>
			</div>
		</div>
	</details>
</section>
