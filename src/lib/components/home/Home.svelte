<script lang="ts">
	import ZeaEmptyState from '$lib/components/common/ZeaEmptyState.svelte';
	import ZeaSkeleton from '$lib/components/common/ZeaSkeleton.svelte';
	import { onMount } from 'svelte';
	import { user, config, baseModels, voiceCall } from '$lib/stores';
	import ZeaCore from './ZeaCore.svelte';
	import ZeaWidgets from './ZeaWidgets.svelte';
	import type { HologramModule } from './zeaCoreState';
	import { createAutomation } from '$lib/apis/automations';
	import { getPageContext } from '$lib/utils/page';
	import { toast } from 'svelte-sonner';
	import {
		listTasks,
		listTeam,
		saveTask,
		deleteTask,
		listReports,
		suggestReport,
		saveReport,
		listArtifacts,
		createArtifact,
		exportTasks,
		exportReport,
		deleteArtifact,
		downloadArtifact,
		copyArtifactForEmail,
		type Task,
		type TaskForm,
		type TaskStatus,
		type Report,
		type ReportForm,
		type Artifact,
		type FileFormat,
		type TeamMember
	} from '$lib/apis/cowork';

	const { active, goto, url } = getPageContext();
	let tab: 'overview' | 'tasks' | 'eod' | 'files' = 'overview';
	let appliedSection = '';
	function selectSection(section: 'overview' | 'tasks' | 'eod' | 'files') {
		tab = section;
		const next = new URL($url);
		if (section === 'overview') next.searchParams.delete('section');
		else next.searchParams.set('section', section);
		if (next.href !== $url.href) void goto(next.pathname + next.search + next.hash);
	}
	$: if ($url) {
		const section = $url.searchParams.get('section') ?? 'overview';
		if (section !== appliedSection && ['overview', 'tasks', 'eod', 'files'].includes(section)) {
			appliedSection = section;
			tab = section as typeof tab;
		}
	}
	let tasks: Task[] = [];
	let reports: Report[] = [];
	let artifacts: Artifact[] = [];
	let team: TeamMember[] = [];
	let loading = true;
	let busy = false;
	let motionPaused = false;
	let error = '';
	let showTaskForm = false;
	let editId: string | null = null;
	let taskForm: TaskForm = emptyTask();
	let taskFilter = 'all';
	let taskSearch = '';
	let reportForm: ReportForm = emptyReport(today());
	let selectedTeamReport: Report | null = null;
	let fileTitle = '';
	let fileFormat: FileFormat = 'xlsx';
	let fileContent = '';
	let reportFormat: FileFormat = 'docx';
	let reportInitialized = false;
	let automationModel = '';
	const automationTemplates = [
		{
			name: 'Zea Daily EOD',
			time: 'Weekdays · 5:30 PM',
			rule: 'RRULE:FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;BYHOUR=17;BYMINUTE=30',
			prompt:
				'Use list_cowork_tasks to review my assigned tasks. Prepare a concise EOD report with completed work, in-progress tasks, blockers and tomorrow priorities. Separate confirmed facts from missing information. Save a Word report using create_cowork_artifact. Do not send messages.'
		},
		{
			name: 'Zea Morning Planning',
			time: 'Weekdays · 9:00 AM',
			rule: 'RRULE:FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;BYHOUR=9;BYMINUTE=0',
			prompt:
				'Use list_cowork_tasks to review my assigned work. Identify due dates, urgent priorities and blockers. Create a short plan for today. Do not change any tasks.'
		},
		{
			name: 'Zea Weekly Review',
			time: 'Friday · 5:00 PM',
			rule: 'RRULE:FREQ=WEEKLY;BYDAY=FR;BYHOUR=17;BYMINUTE=0',
			prompt:
				'Use list_cowork_tasks to summarize my assigned work. Report completed items, unresolved tasks and blockers. Create an Excel summary using create_cowork_artifact. Do not invent progress or send messages.'
		}
	];

	const columns: { id: TaskStatus; label: string; color: string }[] = [
		{ id: 'todo', label: 'To do', color: '#94a3b8' },
		{ id: 'in_progress', label: 'In progress', color: '#4285a9' },
		{ id: 'blocked', label: 'Blocked', color: '#bf755b' },
		{ id: 'done', label: 'Completed', color: '#558669' }
	];
	const tabs = [
		{ id: 'overview', label: 'Overview' },
		{ id: 'tasks', label: 'Task board' },
		{ id: 'eod', label: 'EOD reports' },
		{ id: 'files', label: 'Generated files' }
	] as const;
	const quickActions = [
		{
			icon: '✉',
			label: 'Draft email',
			detail: 'Clear, professional communication',
			prompt:
				'Help me draft a professional email. Ask for the recipient, subject, purpose and preferred tone. Prepare a draft for review; do not send it.'
		},
		{
			icon: '▤',
			label: 'Create Excel',
			detail: 'A formatted, downloadable workbook',
			prompt:
				'Create an Excel workbook for my work. Ask what columns and data I need, then use create_cowork_artifact with xlsx format to save the finished workbook in Generated files. If I attach an Excel template, pass its file id as template_file_id so the workbook keeps the template layout, and use the template column names in the first row.'
		},
		{
			icon: '▧',
			label: 'Write a document',
			detail: 'Reports, proposals and notes',
			prompt:
				'Help me prepare a professional Word document. Ask for the topic and requirements, then save a finished docx using create_cowork_artifact.'
		},
		{
			icon: '⌕',
			label: 'Research report',
			detail: 'Researched, sourced, downloadable',
			prompt:
				'Research the topic I give you using web search (search_web, and fetch_url for the best sources). Write a structured report: an executive summary, key findings with figures, comparison tables where useful, risks, recommendations and a numbered Sources list with full links. Use Markdown headings, bullets and tables. Save it with create_cowork_artifact as docx (or pdf if I ask for PDF) and tell me where to download it. Only state what the sources support. Ask me for the topic first.'
		},
		{
			icon: '◫',
			label: 'Build a presentation',
			detail: 'A structured slide deck',
			prompt:
				'Prepare a structured business presentation. Ask for the audience, objective and key points, then save a pptx using create_cowork_artifact.'
		},
		{
			icon: '✓',
			label: 'Plan my work',
			detail: 'Priorities and next steps',
			prompt:
				'Review my assigned tasks using list_cowork_tasks. Summarize priorities, deadlines and blockers and suggest a realistic plan for today.'
		},
		{
			icon: '✦',
			label: 'Meeting summary',
			detail: 'Decisions and action items',
			prompt:
				'Summarize the meeting notes or transcript I provide. Separate decisions, action items, owners, due dates and open questions. Do not invent missing details.'
		},
		{
			icon: '☰',
			label: 'EOD report',
			detail: 'From your tasks, in your template',
			prompt:
				'Prepare my EOD report from what I tell you I did today (I will paste it in the chat), plus list_cowork_tasks and read_cowork_report for today if I saved one. Split my update yourself into one row per task or activity, with status, who assigned it, a next step, and a duration for each task so my working day (10:00 to 19:00 with a lunch break, 8 working hours, unless I say otherwise) is split across them. If I attach an Excel template, call inspect_cowork_template first: date, day, my name, employee ID and team are filled in for me (ask me once for any missing employee detail and remember it with save_cowork_profile), and start and end times are scheduled from the durations. Then save the report with create_cowork_artifact using format xlsx, template_file_id and one row per task. If I do not attach a template, use my saved one: call inspect_cowork_template with no file id and create_cowork_artifact with use_saved_template true. If I have no saved template, ask me to attach it once. Do not invent progress or send messages.'
		},
		{
			icon: '✎',
			label: 'MOM',
			detail: 'Minutes of meeting, in your template',
			prompt:
				'Write the minutes of meeting (MOM) from the notes or transcript I provide: title, date, attendees, agenda, discussion, decisions, and action items with owner and due date. If I attach an Excel template, call inspect_cowork_template, then save it with create_cowork_artifact using format xlsx, template_file_id, fields for its labelled cells and rows for its action-item table. Otherwise save a Word document. Ask for anything missing; do not invent details.'
		},
		{
			icon: '⚑',
			label: 'Testing report',
			detail: 'Test results, in your template',
			prompt:
				'Prepare a testing report from the test details I provide: scope, environment, test cases with expected and actual result and pass/fail status, defects with severity, and a summary. If I attach an Excel template, call inspect_cowork_template, then save it with create_cowork_artifact using format xlsx, template_file_id, fields for its labelled cells and rows for its test-case table. Otherwise save an Excel report. Ask for missing results; never invent a pass or fail.'
		}
	];

	function today() {
		const d = new Date();
		return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
	}
	function emptyTask(): TaskForm {
		return {
			title: '',
			description: '',
			status: 'todo',
			priority: 'normal',
			due_date: null,
			assignee_id: null
		};
	}
	function emptyReport(date: string): ReportForm {
		return {
			report_date: date,
			completed: '',
			in_progress: '',
			blockers: '',
			tomorrow: '',
			status: 'draft'
		};
	}
	function reportForDate(date: string) {
		const existing = reports.find((r) => r.report_date === date && r.owner_id === $user?.id);
		reportForm = existing ? { ...existing } : emptyReport(date);
		selectedTeamReport = null;
	}
	async function refresh() {
		loading = true;
		error = '';
		try {
			[tasks, reports, artifacts, team] = await Promise.all([
				listTasks(),
				listReports(),
				listArtifacts(),
				listTeam()
			]);
			if (!reportInitialized) {
				reportForDate(reportForm.report_date);
				reportInitialized = true;
			}
		} catch (e) {
			error = e instanceof Error ? e.message : 'Unable to load workspace';
		} finally {
			loading = false;
		}
	}
	onMount(() =>
		active.subscribe((value) => {
			if (value) void refresh();
		})
	);
	async function action(fn: () => Promise<void>) {
		if (busy) return;
		busy = true;
		try {
			await fn();
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Action failed');
		} finally {
			busy = false;
		}
	}
	function editTask(task?: Task) {
		editId = task?.id ?? null;
		taskForm = task ? { ...task } : { ...emptyTask(), assignee_id: $user?.id ?? null };
		showTaskForm = true;
		selectSection('tasks');
	}
	async function submitTask() {
		await action(async () => {
			const item = await saveTask(
				{ ...taskForm, due_date: taskForm.due_date || null },
				editId ?? undefined
			);
			tasks = [item, ...tasks.filter((t) => t.id !== item.id)];
			showTaskForm = false;
			editId = null;
			toast.success('Task saved');
		});
	}
	async function changeStatus(task: Task, status: TaskStatus) {
		await action(async () => {
			const saved = await saveTask({ ...task, status }, task.id);
			tasks = tasks.map((t) => (t.id === saved.id ? saved : t));
		});
	}
	async function removeTask(task: Task) {
		if (!window.confirm(`Delete task “${task.title}”?`)) return;
		await action(async () => {
			await deleteTask(task.id);
			tasks = tasks.filter((t) => t.id !== task.id);
			toast.success('Task removed');
		});
	}
	async function fillReport() {
		await action(async () => {
			if (
				[
					reportForm.completed,
					reportForm.in_progress,
					reportForm.blockers,
					reportForm.tomorrow
				].some(Boolean) &&
				!window.confirm('Replace the report fields with task-board updates?')
			)
				return;
			reportForm = { ...reportForm, ...(await suggestReport(reportForm.report_date)) };
			toast.success('Task updates added');
		});
	}
	async function persistReport(status: ReportForm['status']) {
		await action(async () => {
			const saved = await saveReport({ ...reportForm, status });
			reports = [saved, ...reports.filter((r) => r.id !== saved.id)];
			reportForm = { ...saved };
			toast.success(status === 'submitted' ? 'Report submitted for review' : 'Draft saved');
		});
	}
	async function draftEodEmail() {
		await action(async () => {
			const saved = await saveReport(reportForm);
			reports = [saved, ...reports.filter((r) => r.id !== saved.id)];
			await goto(
				chatLink(
					`Use read_cowork_report for ${saved.report_date} to read my saved EOD report, then draft a concise professional email using the actual updates. Do not invent information or send the email.`
				)
			);
		});
	}
	const chatLink = (prompt: string) => `/?q=${encodeURIComponent(prompt)}`;
	function addFile(item: Artifact) {
		artifacts = [item, ...artifacts];
		selectSection('files');
		toast.success('File saved to Generated files');
	}
	async function generateFile() {
		await action(async () => {
			addFile(await createArtifact(fileTitle, fileFormat, fileContent));
			fileTitle = '';
			fileContent = '';
		});
	}
	async function exportCurrentReport() {
		await action(async () => {
			let id = selectedTeamReport?.id;
			if (!id) {
				const saved = await saveReport(reportForm);
				reports = [saved, ...reports.filter((r) => r.id !== saved.id)];
				id = saved.id;
			}
			addFile(await exportReport(id, reportFormat));
		});
	}
	async function removeFile(item: Artifact) {
		if (!window.confirm(`Delete ${item.filename} from Generated files?`)) return;
		await action(async () => {
			await deleteArtifact(item.id);
			artifacts = artifacts.filter((f) => f.id !== item.id);
			toast.success('File removed');
		});
	}
	async function addAutomation(template: (typeof automationTemplates)[number]) {
		await action(async () => {
			if (!automationModel) throw new Error('Select a chat model first.');
			const created = await createAutomation(localStorage.token, {
				name: template.name,
				is_active: false,
				data: {
					prompt: template.prompt,
					model_id: automationModel,
					rrule: template.rule,
					target: { type: 'chat', new_chat: true }
				}
			});
			if (!created?.id) throw new Error('Unable to create automation.');
			toast.success('Paused template created. Review and activate it in Automations.');
		});
	}
	const formatBytes = (size: number) =>
		size >= 1024 * 1024
			? `${(size / 1024 / 1024).toFixed(1)} MB`
			: `${Math.max(1, Math.round(size / 1024))} KB`;
	const formatDate = (timestamp: number) => new Date(timestamp * 1000).toLocaleDateString();
	$: myTasks = tasks.filter((t) => t.assignee_id === $user?.id);
	$: coreState = error
		? 'error'
		: loading
			? 'loading'
			: busy
				? 'working'
				: $voiceCall
					? 'voice'
					: 'ready';
	$: completion = myTasks.length
		? Math.round((100 * myTasks.filter((t) => t.status === 'done').length) / myTasks.length)
		: 0;
	$: filteredTasks = tasks.filter(
		(t) =>
			(taskFilter === 'all' || t.assignee_id === $user?.id) &&
			`${t.title} ${t.description}`.toLowerCase().includes(taskSearch.toLowerCase())
	);
	$: visibleReport = selectedTeamReport ?? reportForm;
	$: todayReport = reports.find((r) => r.owner_id === $user?.id && r.report_date === today());
	$: holoModules = [
		{
			label: 'My open tasks',
			value: myTasks.filter((t) => t.status !== 'done').length,
			detail: 'Assigned work in your workspace',
			actionLabel: 'Open tasks',
			action: () => {
				selectSection('tasks');
				taskFilter = 'mine';
			}
		},
		{
			label: 'Completion',
			value: `${completion}%`,
			detail: `${myTasks.filter((t) => t.status === 'done').length} of ${myTasks.length} assigned tasks done`
		},
		{
			label: 'Daily report',
			value:
				todayReport?.status === 'submitted' ? 'Submitted' : todayReport ? 'Draft' : 'Not started',
			detail: 'Today’s EOD report',
			actionLabel: 'Open report',
			action: () => {
				selectSection('eod');
				reportForDate(today());
			}
		},
		{
			label: 'Generated files',
			value: artifacts.length,
			detail: 'Your downloadable documents and files',
			actionLabel: 'Open files',
			action: () => {
				selectSection('files');
			}
		},
		{
			label: 'AI models',
			value: ($baseModels ?? []).length,
			detail: 'Available model connections'
		},
		{
			label: 'AI conversation',
			value: 'New chat',
			detail: 'Start a workspace conversation',
			actionLabel: 'Open chat',
			action: () => {
				void goto('/');
			}
		}
	] satisfies HologramModule[];
	$: employeeName = (id: string) =>
		team.find((member) => member.id === id)?.name ??
		(id === $user?.id ? 'Me' : 'Assigned employee');
</script>

<div class="cowork">
	<div class="cowork-top">
		<div>
			<div class="kicker">ZEA COWORK / WORKSPACE</div>
			<h1>Workspace command center</h1>
			<p>Your tasks, reports, generated files, and AI workflows in one place.</p>
		</div>
		<button class="secondary" on:click={refresh} disabled={loading || busy}>↻ Refresh</button>
	</div>
	<nav class="workspace-tabs" aria-label="Productivity workspace">
		{#each tabs as item}<button
				class:active={tab === item.id}
				aria-current={tab === item.id ? 'page' : undefined}
				on:click={() => selectSection(item.id)}>{item.label}</button
			>{/each}
	</nav>
	{#if error}<div class="error" role="alert">
			{error} <button class="secondary" on:click={refresh}>Retry</button>
		</div>{/if}
	{#if loading}<ZeaSkeleton rows={4} label="Loading workspace" />
	{:else if tab === 'overview'}
		<section class="command-center" aria-label="Zea Cowork command center">
			<div class="command-header">
				<span><span class="signal-dot"></span> ZEA WORKSPACE</span>
				<span class="command-tag"
					>{coreState === 'error'
						? 'CHECK CONNECTION'
						: coreState === 'working'
							? 'WORKING'
							: coreState === 'voice'
								? 'VOICE ACTIVE'
								: 'READY'}</span
				>
			</div>
			<ZeaWidgets />
			<div class="command-grid">
				<section class="metrics" aria-label="Workspace summary">
					<div class="panel-label">WORKSPACE METRICS</div>
					<button
						class="metric"
						on:click={() => {
							selectSection('tasks');
							taskFilter = 'mine';
						}}
						><span>My open tasks</span><strong
							>{myTasks.filter((t) => t.status !== 'done').length}</strong
						><small>To do, in progress and blocked</small></button
					>
					<button
						class="metric"
						on:click={() => {
							selectSection('tasks');
							taskFilter = 'mine';
						}}
						><span>Completed tasks</span><strong
							>{myTasks.filter((t) => t.status === 'done').length}</strong
						><small>Work completed</small></button
					>
					<button
						class="metric"
						on:click={() => {
							selectSection('eod');
							reportForDate(today());
						}}
						><span>Today's report</span><strong class="metric-text"
							>{reports.find((r) => r.owner_id === $user?.id && r.report_date === today())
								?.status === 'submitted'
								? 'Submitted'
								: reports.find((r) => r.owner_id === $user?.id && r.report_date === today())
									? 'Draft'
									: 'Not started'}</strong
						><small>Daily EOD status</small></button
					>
					<button class="metric" on:click={() => selectSection('files')}
						><span>Generated files</span><strong>{artifacts.length}</strong><small
							>Your downloadable work</small
						></button
					>
					<div class="completion-card">
						<div class="completion-label">
							<span>Task completion</span><strong>{completion}%</strong>
						</div>
						<div
							class="completion-track"
							role="progressbar"
							aria-label="My task completion"
							aria-valuemin="0"
							aria-valuemax="100"
							aria-valuenow={completion}
						>
							<div style:width={`${completion}%`}></div>
						</div>
						<small
							>{myTasks.filter((t) => t.status === 'done').length} of {myTasks.length} assigned tasks
							complete</small
						>
					</div>
				</section>
				<div class="command-core">
					<ZeaCore
						state={coreState}
						active={$active && tab === 'overview'}
						paused={motionPaused}
						cinematic
						showRenderer
						expandable
						hologramModules={holoModules}
					/>
					<div class="core-caption">
						<div class="core-title">Zea Cowork</div>
						<p>
							{coreState === 'working'
								? 'Updating your workspace'
								: coreState === 'voice'
									? 'Voice session active'
									: coreState === 'error'
										? 'Workspace needs attention'
										: 'Ready to collaborate'}
						</p>
						<div class="core-actions">
							<a href="/" class="core-primary"
								>Start a conversation <span aria-hidden="true">↗</span></a
							>
							<button
								class="motion-toggle"
								aria-pressed={motionPaused}
								on:click={() => (motionPaused = !motionPaused)}
								>{motionPaused ? 'Resume motion' : 'Pause motion'}</button
							>
						</div>
					</div>
				</div>
				<div class="command-shortcuts">
					<div class="panel-label">QUICK ACTIONS</div>
					{#each quickActions as item}
						<a href={chatLink(item.prompt)} class="command-action">
							<span class="command-icon">{item.icon}</span>
							<div><strong>{item.label}</strong><small>{item.detail}</small></div>
							<span aria-hidden="true">↗</span>
						</a>
					{/each}
				</div>
			</div>
			<div class="command-footer">
				<span><span class="signal-dot"></span> Workspace online</span><span
					>DATA FROM YOUR WORKSPACE</span
				>
			</div>
		</section>
		<section class="section">
			<div class="section-header">
				<div>
					<h2>Workspace tools</h2>
					<p>Connect your daily work with existing Zea Cowork features.</p>
				</div>
			</div>
			<div class="quick-grid">
				<button class="quick-card" on:click={() => editTask()}
					><span class="quick-icon">+</span>
					<div><strong>Create task</strong><small>Add a priority and deadline</small></div>
					<span class="arrow">→</span></button
				>
				<button
					class="quick-card"
					on:click={() => {
						selectSection('eod');
						reportForDate(today());
					}}
					><span class="quick-icon">▤</span>
					<div><strong>Daily EOD</strong><small>Record and submit updates</small></div>
					<span class="arrow">→</span></button
				>
				{#if $config?.features?.enable_automations && ($user?.role === 'admin' || $user?.permissions?.features?.automations)}<a
						class="quick-card"
						href="/automations"
						><span class="quick-icon">◴</span>
						<div><strong>Automations</strong><small>Schedule recurring AI work</small></div>
						<span class="arrow">↗</span></a
					>{/if}
				{#if $config?.features?.enable_notes}<a class="quick-card" href="/notes"
						><span class="quick-icon">▧</span>
						<div><strong>Notes</strong><small>Capture ideas and meetings</small></div>
						<span class="arrow">↗</span></a
					>{/if}
				{#if $user?.role === 'admin'}<a class="quick-card" href="/workspace/knowledge"
						><span class="quick-icon">◇</span>
						<div><strong>Knowledge</strong><small>Manage company reference material</small></div>
						<span class="arrow">↗</span></a
					><a class="quick-card" href="/admin/settings/integrations"
						><span class="quick-icon">⚙</span>
						<div><strong>Integrations</strong><small>Connect approved MCP tools</small></div>
						<span class="arrow">↗</span></a
					>{/if}
			</div>
		</section>
		{#if $config?.features?.enable_automations && ($user?.role === 'admin' || $user?.permissions?.features?.automations)}
			<section class="section">
				<div class="section-header">
					<div>
						<h2>Recurring work templates</h2>
						<p>
							Templates are created paused, so you can review their instructions and activate them
							yourself.
						</p>
					</div>
					<a class="secondary" href="/automations">Manage automations ↗</a>
				</div>
				<label class="automation-model"
					>AI model<select bind:value={automationModel}
						><option value="">Select a model</option>{#each $baseModels ?? [] as model}<option
								value={model.id}>{model.name ?? model.id}</option
							>{/each}</select
					></label
				>
				<div class="quick-grid">
					{#each automationTemplates as template}<article class="template-card">
							<h3>{template.name}</h3>
							<p class="muted">{template.time} · your timezone</p>
							<button
								class="secondary"
								disabled={!automationModel || busy}
								on:click={() => addAutomation(template)}>Create paused template</button
							>
						</article>{/each}
				</div>
			</section>
		{/if}
	{:else if tab === 'tasks'}
		<section class="section">
			<div class="section-header">
				<div>
					<h2>Task board</h2>
					<p>Organize your work by status and priority.</p>
				</div>
				<div class="actions">
					<button
						class="secondary"
						disabled={busy}
						on:click={() => action(async () => addFile(await exportTasks('xlsx')))}
						>Export Excel</button
					><button class="primary" on:click={() => editTask()}>+ New task</button>
				</div>
			</div>
			{#if showTaskForm}<form class="form-panel" on:submit|preventDefault={submitTask}>
					<h3>{editId ? 'Edit task' : 'Create task'}</h3>
					<label
						>Task title<input
							required
							maxlength="200"
							bind:value={taskForm.title}
							placeholder="What needs to be done?"
						/></label
					><label
						>Description<textarea
							rows="3"
							maxlength="10000"
							bind:value={taskForm.description}
							placeholder="Details, requirements or context"
						></textarea></label
					>
					<div class="field-grid">
						<label
							>Priority<select bind:value={taskForm.priority}
								><option value="low">Low</option><option value="normal">Normal</option><option
									value="high">High</option
								><option value="urgent">Urgent</option></select
							></label
						><label>Due date<input type="date" bind:value={taskForm.due_date} /></label><label
							>Status<select bind:value={taskForm.status}
								>{#each columns as col}<option value={col.id}>{col.label}</option>{/each}</select
							></label
						>{#if $user?.role === 'admin'}<label
								>Assigned to<select bind:value={taskForm.assignee_id}
									>{#each team as member}<option value={member.id}>{member.name}</option
										>{/each}</select
								></label
							>{/if}
					</div>
					<div class="actions">
						<button type="button" class="secondary" on:click={() => (showTaskForm = false)}
							>Cancel</button
						><button type="submit" class="primary" disabled={busy}
							>{editId ? 'Save changes' : 'Create task'}</button
						>
					</div>
				</form>{/if}
			<div class="filters">
				<input
					aria-label="Search tasks"
					placeholder="Search tasks…"
					bind:value={taskSearch}
				/>{#if $user?.role === 'admin'}<select aria-label="Task scope" bind:value={taskFilter}
						><option value="all">All team tasks</option><option value="mine">My tasks</option
						></select
					>{/if}
			</div>
			<div class="board">
				{#each columns as col}<section class="board-column">
						<header>
							<span class="dot" style:background={col.color}></span><strong>{col.label}</strong
							><span class="count">{filteredTasks.filter((t) => t.status === col.id).length}</span>
						</header>
						{#each filteredTasks.filter((t) => t.status === col.id) as task (task.id)}<article
								class="task-card"
							>
								<div class="task-top">
									<strong>{task.title}</strong><span
										class="priority"
										class:urgent={task.priority === 'urgent'}>{task.priority}</span
									>
								</div>
								{#if task.description}<p>{task.description}</p>{/if}
								<div class="task-meta">
									{employeeName(task.assignee_id)}{#if task.due_date}
										· Due {task.due_date}{/if}
								</div>
								<div class="task-actions">
									<select
										aria-label={'Status for ' + task.title}
										value={task.status}
										disabled={busy}
										on:change={(e) => changeStatus(task, e.currentTarget.value as TaskStatus)}
										>{#each columns as option}<option value={option.id}>{option.label}</option
											>{/each}</select
									><button class="small" on:click={() => editTask(task)}>Edit</button
									>{#if $user?.role === 'admin' || task.owner_id === $user?.id}<button
											class="small danger"
											on:click={() => removeTask(task)}
											disabled={busy}>Delete</button
										>{/if}
								</div>
							</article>{:else}<p class="empty">No tasks</p>{/each}
					</section>{/each}
			</div>
		</section>
	{:else if tab === 'eod'}
		<section class="section">
			<div class="section-header">
				<div>
					<h2>Daily EOD reports</h2>
					<p>Prepare structured updates using your task board and your own notes.</p>
				</div>
				<div class="actions">
					<button class="secondary" on:click={() => reportForDate(today())}>Today's report</button>
				</div>
			</div>
			<div class="report-layout">
				<div class="form-panel">
					<div class="section-header">
						<div>
							<h3>
								{selectedTeamReport
									? `${employeeName(selectedTeamReport.owner_id)}'s report`
									: 'My daily report'}
							</h3>
							<span class="muted"
								>{visibleReport.status === 'submitted' ? 'Submitted' : 'Draft'}</span
							>
						</div>
						{#if !selectedTeamReport}<label class="date-label"
								>Report date<input
									type="date"
									value={reportForm.report_date}
									on:change={(e) => {
										if (e.currentTarget.value) reportForDate(e.currentTarget.value);
									}}
								/></label
							>{/if}
					</div>
					{#if selectedTeamReport}<p class="muted">
							{selectedTeamReport.report_date} · Read-only team report
						</p>
						<label
							>Completed<textarea readonly rows="4" value={selectedTeamReport.completed}
							></textarea></label
						><label
							>In progress<textarea readonly rows="4" value={selectedTeamReport.in_progress}
							></textarea></label
						><label
							>Blockers<textarea readonly rows="3" value={selectedTeamReport.blockers}
							></textarea></label
						><label
							>Tomorrow<textarea readonly rows="3" value={selectedTeamReport.tomorrow}
							></textarea></label
						>
					{:else}<button class="secondary" on:click={fillReport} disabled={busy}
							>Fill from my tasks</button
						><label
							>Completed today<textarea
								rows="4"
								maxlength="20000"
								bind:value={reportForm.completed}
								placeholder="What did you finish?"
							></textarea></label
						><label
							>In progress<textarea
								rows="4"
								maxlength="20000"
								bind:value={reportForm.in_progress}
								placeholder="What is still underway?"
							></textarea></label
						><label
							>Blockers<textarea
								rows="3"
								maxlength="20000"
								bind:value={reportForm.blockers}
								placeholder="What needs support?"
							></textarea></label
						><label
							>Tomorrow's priorities<textarea
								rows="3"
								maxlength="20000"
								bind:value={reportForm.tomorrow}
								placeholder="What will you focus on next?"
							></textarea></label
						>
						<div class="actions">
							<button class="secondary" disabled={busy} on:click={() => persistReport('draft')}
								>Save draft</button
							><button class="primary" disabled={busy} on:click={() => persistReport('submitted')}
								>Submit report</button
							><button class="secondary" disabled={busy} on:click={draftEodEmail}
								>Save &amp; draft EOD email with AI ↗</button
							>
						</div>{/if}
					<div class="actions export-row">
						<label
							>Export format<select bind:value={reportFormat}
								><option value="docx">Word (.docx)</option><option value="xlsx"
									>Excel (.xlsx)</option
								><option value="pdf">PDF</option><option value="csv">CSV</option></select
							></label
						><button class="secondary" disabled={busy} on:click={exportCurrentReport}
							>Generate file</button
						>
					</div>
				</div>
				<aside class="history-panel">
					<h3>Report history</h3>
					<p class="muted">
						{$user?.role === 'admin'
							? 'Your reports and submitted team reports'
							: 'Your saved reports'}
					</p>
					{#each reports as report (report.id)}<button
							class="history-item"
							on:click={() => {
								if (report.owner_id === $user?.id) reportForDate(report.report_date);
								else selectedTeamReport = report;
							}}
							><strong>{report.report_date}</strong><span
								>{employeeName(report.owner_id)} · {report.status}</span
							></button
						>{:else}<ZeaEmptyState
							compact
							icon="reports"
							title="No reports yet"
							hint="Saved reports appear here."
						/>{/each}
				</aside>
			</div>
		</section>
	{:else if tab === 'files'}
		<section class="section">
			<div class="section-header">
				<div>
					<h2>Generated files</h2>
					<p>
						Create office documents, or download files produced by your AI assistant and reports.
					</p>
				</div>
				<a
					href={chatLink(
						'Ask me for the content and file type I need. Create a finished file using create_cowork_artifact and tell me where to find it.'
					)}
					class="secondary">Generate with AI ↗</a
				>
			</div>
			<form class="form-panel" on:submit|preventDefault={generateFile}>
				<h3>Create a file</h3>
				<div class="field-grid">
					<label
						>File title<input
							required
							maxlength="200"
							bind:value={fileTitle}
							placeholder="Monthly report"
						/></label
					><label
						>Format<select bind:value={fileFormat}
							><option value="xlsx">Excel (.xlsx)</option><option value="docx">Word (.docx)</option
							><option value="pptx">PowerPoint (.pptx)</option><option value="pdf">PDF</option
							><option value="csv">CSV</option></select
						></label
					>
				</div>
				<label
					>Content<textarea
						required
						rows="6"
						maxlength="160000"
						bind:value={fileContent}
						placeholder={fileFormat === 'xlsx' || fileFormat === 'csv'
							? 'Name,Task,Status\nEmployee,Prepare report,Completed'
							: 'Add content or paste an AI-generated draft. Use headings and bullet lists.'}
					></textarea></label
				>
				<p class="muted">
					For spreadsheets, enter comma-separated rows. For presentations, separate slides with
					blank lines.
				</p>
				<button type="submit" class="primary" disabled={busy}>Generate and save file</button>
			</form>
			<div class="section-header files-header">
				<h3>My file library</h3>
				<span class="muted">{artifacts.length} files</span>
			</div>
			<div class="file-list">
				{#each artifacts as item (item.id)}<article class="file-row">
						<div class="file-icon">{item.format.toUpperCase()}</div>
						<div class="file-detail">
							<strong>{item.title}</strong><span
								>{item.filename} · {formatBytes(item.size)} · {formatDate(item.created_at)}</span
							>
						</div>
						<div class="actions">
							{#if ['xlsx', 'csv', 'docx'].includes(item.format)}<button
									class="secondary"
									disabled={busy}
									title="Copy as a formatted table you can paste into an email"
									on:click={() =>
										action(async () => {
											await copyArtifactForEmail(item);
											toast.success('Copied. Paste it into your email.');
										})}>Copy for email</button
								>{/if}<button
								class="secondary"
								disabled={busy}
								on:click={() => action(() => downloadArtifact(item))}>Download</button
							><button class="small danger" disabled={busy} on:click={() => removeFile(item)}
								>Delete</button
							>
						</div>
					</article>{:else}<ZeaEmptyState
						compact
						icon="files"
						title="No generated files"
						hint="Create your first document above."
					/>{/each}
			</div>
		</section>
	{/if}
</div>

<style>
	.cowork {
		--ink: #203c32;
		--muted: #697b72;
		--line: #e0e7e2;
		--surface: #fff;
		--soft: #f5f8f4;
		--accent: #173e33;
		--on-accent: #fff;
		width: 100%;
		max-width: 1280px;
		min-height: 100%;
		margin: 0 auto;
		padding: clamp(20px, 4vw, 44px);
		color: var(--ink);
		box-sizing: border-box;
	}
	:global(.dark) .cowork {
		--ink: #e5eee8;
		--muted: #a4b4ab;
		--line: #364b40;
		--surface: #202b25;
		--soft: #19241e;
		--accent: #d5e8bb;
		--on-accent: #173e33;
	}
	.cowork-top,
	.section-header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 16px;
	}
	.kicker {
		font-size: 10px;
		font-weight: 750;
		letter-spacing: 0.15em;
		color: var(--muted);
		margin-bottom: 10px;
	}
	h1 {
		font-size: clamp(27px, 3.1vw, 43px);
		font-weight: 650;
		letter-spacing: -0.045em;
		line-height: 1.12;
		margin: 0;
	}
	h2 {
		font-size: 19px;
		font-weight: 650;
		letter-spacing: -0.025em;
	}
	h3 {
		font-size: 15px;
		font-weight: 650;
	}
	.cowork-top p,
	.section-header p,
	.muted {
		font-size: 13px;
		color: var(--muted);
		margin-top: 7px;
		line-height: 1.5;
	}
	.workspace-tabs {
		display: flex;
		gap: 18px;
		border-bottom: 1px solid var(--line);
		margin: 28px 0 24px;
		overflow-x: auto;
	}
	.workspace-tabs button {
		white-space: nowrap;
		color: var(--muted);
		font-size: 13px;
		font-weight: 600;
		padding: 12px 2px;
		border-bottom: 2px solid transparent;
	}
	.workspace-tabs button.active {
		color: var(--ink);
		border-color: var(--accent);
	}
	.metrics {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		gap: 12px;
	}
	.command-center {
		container-type: inline-size;
		border: 1px solid #345043;
		border-radius: 22px;
		background: radial-gradient(ellipse at 50% 44%, #102936 0%, #091720 45%, #080f17 82%);
		color: #e6eee4;
		overflow: hidden;
		box-shadow: 0 18px 60px #0d20171c;
	}
	.command-header,
	.command-footer {
		display: flex;
		justify-content: space-between;
		align-items: center;
		flex-wrap: wrap;
		gap: 10px;
		padding: 14px 20px;
		font:
			600 10px ui-monospace,
			monospace;
		letter-spacing: 0.12em;
		color: #a0b7a6;
	}
	.command-header {
		border-bottom: 1px solid #ffffff0d;
	}
	.command-footer {
		border-top: 1px solid #ffffff0d;
		color: #90a59a;
		font-size: 9px;
	}
	.signal-dot {
		display: inline-block;
		height: 7px;
		width: 7px;
		border-radius: 50%;
		background: #a5e18e;
		box-shadow: 0 0 10px #b1ec8c55;
		margin-right: 5px;
		vertical-align: middle;
	}
	.command-tag {
		border: 1px solid #89c0a139;
		border-radius: 20px;
		padding: 5px 10px;
		color: #c2edbb;
	}
	.command-grid {
		display: grid;
		grid-template-columns: minmax(165px, 0.86fr) minmax(0, 1.55fr) minmax(180px, 1fr);
		gap: 18px;
		align-items: center;
		padding: 22px;
	}
	.command-grid .metrics {
		grid-template-columns: 1fr;
		gap: 7px;
		align-self: stretch;
		align-content: center;
		min-width: 0;
	}
	.panel-label {
		font:
			600 10px ui-monospace,
			monospace;
		letter-spacing: 0.13em;
		color: #9eb5a4;
		margin-bottom: 6px;
	}
	.command-grid .metric {
		background: #ffffff04;
		border: 1px solid #92c8a21c;
		border-radius: 10px;
		padding: 11px 13px;
		gap: 4px;
		color: #e6eee4;
		min-width: 0;
		transition:
			background 0.2s,
			border-color 0.2s,
			transform 0.2s;
	}
	.command-grid .metric:hover {
		background: #8fcd9c12;
		border-color: #9cca9a66;
		transform: translateX(2px);
	}
	.command-grid .metric span,
	.command-grid .metric small {
		color: #a5b9ab;
		font-size: 10px;
	}
	.command-grid .metric strong {
		font:
			600 25px ui-monospace,
			monospace;
		letter-spacing: -0.04em;
		line-height: 1.2;
		color: #e2efd9;
	}
	.command-grid .metric .metric-text {
		font-size: 16px;
		overflow-wrap: anywhere;
	}
	.completion-card {
		padding: 12px 13px;
		border: 1px solid #9ec5a735;
		border-radius: 10px;
		background: #80bb8909;
	}
	.completion-label {
		display: flex;
		justify-content: space-between;
		gap: 8px;
		font-size: 11px;
		color: #bccfbc;
	}
	.completion-label strong {
		color: #caefa9;
		font-family: ui-monospace, monospace;
	}
	.completion-track {
		height: 5px;
		border-radius: 10px;
		background: #ffffff10;
		overflow: hidden;
		margin: 9px 0;
	}
	.completion-track div {
		height: 100%;
		border-radius: 10px;
		background: linear-gradient(90deg, #4c9f70, #b2e78c);
		transition: width 0.5s;
	}
	.completion-card small {
		font-size: 10px;
		color: #a0b5a5;
	}
	.command-core {
		min-width: 0;
		text-align: center;
		align-self: center;
	}
	.core-caption {
		margin-top: -7px;
		padding: 0 0 10px;
	}
	.core-title {
		font-size: clamp(24px, 3vw, 34px);
		letter-spacing: -0.055em;
		font-weight: 650;
		color: #e5f4da;
	}
	.core-caption p {
		font-size: 12px;
		color: #afc4b1;
		margin: 4px 0 17px;
	}
	.core-actions {
		display: flex;
		justify-content: center;
		align-items: center;
		gap: 10px;
		flex-wrap: wrap;
	}
	.core-primary,
	.motion-toggle {
		border-radius: 9px;
		font-size: 12px;
		font-weight: 600;
		padding: 10px 13px;
		transition:
			background 0.2s,
			transform 0.2s;
	}
	.core-primary {
		color: #302315;
		background: #f4c889;
		text-decoration: none;
	}
	.core-primary:hover {
		background: #ffe1a6;
		transform: translateY(-2px);
	}
	.motion-toggle {
		color: #b6cbb6;
		background: transparent;
		border: 1px solid #9fcba339;
	}
	.motion-toggle:hover {
		background: #ffffff0c;
	}
	.command-shortcuts {
		display: flex;
		flex-direction: column;
		gap: 8px;
		align-self: stretch;
		justify-content: center;
		min-width: 0;
	}
	.command-action {
		display: flex;
		align-items: center;
		gap: 10px;
		min-width: 0;
		padding: 12px 10px;
		border: 1px solid #a8c8a91c;
		border-radius: 10px;
		background: #ffffff04;
		text-decoration: none;
		color: #e0edde;
		transition:
			transform 0.2s,
			background 0.2s,
			border-color 0.2s;
	}
	.command-action:hover {
		background: #adf2b110;
		border-color: #b1d8aa65;
		transform: translateY(-2px);
	}
	.command-action strong,
	.command-action small {
		display: block;
		overflow-wrap: anywhere;
	}
	.command-action strong {
		font-size: 12px;
		font-weight: 600;
	}
	.command-action small {
		font-size: 10px;
		color: #a0b5a5;
		line-height: 1.4;
		margin-top: 3px;
	}
	.command-icon {
		width: 29px;
		height: 29px;
		flex-shrink: 0;
		display: grid;
		place-items: center;
		background: #a4e8aa10;
		border-radius: 7px;
		color: #c4e8ad;
		font-size: 17px;
	}
	.command-action > span:last-child {
		margin-left: auto;
		color: #a4c4a9;
		font-size: 13px;
	}
	@container (max-width: 805px) {
		.command-grid {
			grid-template-columns: 1fr 1fr;
			gap: 14px;
			padding: 16px;
		}
		.command-core {
			grid-column: 1/-1;
			grid-row: 1;
		}
		.command-grid .metrics,
		.command-shortcuts {
			align-content: start;
			justify-content: start;
		}
	}
	@container (max-width: 470px) {
		.command-grid {
			grid-template-columns: 1fr;
		}
		.command-core {
			grid-column: auto;
		}
		.command-grid .metrics {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
		.command-grid .panel-label,
		.completion-card {
			grid-column: 1/-1;
		}
		.command-header,
		.command-footer {
			padding: 12px;
		}
	}
	@media (prefers-reduced-motion: reduce) {
		.command-grid .metric,
		.command-action,
		.core-primary,
		.motion-toggle,
		.completion-track div {
			transition: none;
		}
	}
	.metric {
		display: flex;
		flex-direction: column;
		align-items: start;
		text-align: left;
		gap: 9px;
		background: var(--soft);
		border-radius: 15px;
		padding: 18px;
		border: 1px solid var(--line);
	}
	.metric span,
	.metric small {
		color: var(--muted);
		font-size: 11px;
	}
	.metric strong {
		font-size: 31px;
		letter-spacing: -0.05em;
		font-weight: 650;
	}
	.metric .metric-text {
		font-size: 21px;
	}
	.section {
		margin-top: 30px;
	}
	.section-header {
		margin-bottom: 16px;
	}
	.quick-grid {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 12px;
	}
	.quick-card {
		display: flex;
		align-items: center;
		gap: 13px;
		text-align: left;
		border: 1px solid var(--line);
		background: var(--surface);
		border-radius: 13px;
		padding: 17px;
		color: var(--ink);
		text-decoration: none;
		min-width: 0;
	}
	.quick-card:hover,
	.metric:hover,
	.history-item:hover {
		background: var(--soft);
		border-color: var(--muted);
	}
	.quick-icon {
		display: grid;
		place-items: center;
		width: 38px;
		height: 38px;
		flex-shrink: 0;
		border-radius: 10px;
		background: var(--soft);
		color: var(--accent);
		font-size: 22px;
	}
	.quick-card strong,
	.quick-card small {
		display: block;
	}
	.quick-card strong {
		font-size: 13px;
		font-weight: 650;
	}
	.quick-card small {
		color: var(--muted);
		font-size: 11px;
		margin-top: 4px;
	}
	.arrow {
		margin-left: auto;
		color: var(--muted);
	}
	.automation-model {
		max-width: 350px;
		margin-bottom: 14px;
	}
	.template-card {
		background: var(--surface);
		border: 1px solid var(--line);
		border-radius: 13px;
		padding: 16px;
		display: flex;
		flex-direction: column;
		gap: 10px;
		align-items: flex-start;
	}
	.primary,
	.secondary,
	.small {
		border-radius: 8px;
		padding: 9px 14px;
		font-size: 12px;
		font-weight: 600;
		white-space: nowrap;
		text-decoration: none;
	}
	.primary {
		color: var(--on-accent);
		background: var(--accent);
	}
	.secondary {
		color: var(--ink);
		background: var(--surface);
		border: 1px solid var(--line);
	}
	.small {
		padding: 5px 7px;
		color: var(--muted);
	}
	.danger {
		color: #b96b62;
	}
	button:disabled {
		opacity: 0.55;
		cursor: not-allowed;
	}
	button:focus-visible,
	a:focus-visible {
		outline: 2px solid #75a486;
		outline-offset: 3px;
	}
	.actions {
		display: flex;
		align-items: center;
		gap: 8px;
		flex-wrap: wrap;
	}
	.form-panel,
	.history-panel {
		border: 1px solid var(--line);
		border-radius: 14px;
		background: var(--surface);
		padding: 20px;
		margin-bottom: 16px;
		display: flex;
		flex-direction: column;
		gap: 13px;
	}
	label {
		font-size: 12px;
		color: var(--muted);
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	input,
	select,
	textarea {
		color: var(--ink);
		background: var(--soft);
		border: 1px solid var(--line);
		border-radius: 8px;
		padding: 9px 11px;
		font-size: 13px;
		min-width: 0;
		width: 100%;
		outline: none;
	}
	input:focus,
	select:focus,
	textarea:focus {
		border-color: #75a486;
	}
	textarea {
		resize: vertical;
		line-height: 1.55;
	}
	.field-grid {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
		gap: 12px;
	}
	.filters {
		display: flex;
		gap: 9px;
		margin-bottom: 16px;
	}
	.filters input {
		max-width: 340px;
	}
	.filters select {
		width: auto;
	}
	.board {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		gap: 10px;
		overflow-x: auto;
	}
	.board-column {
		min-width: 0;
		min-height: 180px;
		border-radius: 12px;
		border: 1px solid var(--line);
		padding: 11px;
		background: var(--soft);
	}
	.board-column header {
		display: flex;
		gap: 6px;
		align-items: center;
		font-size: 12px;
		padding-bottom: 10px;
	}
	.dot {
		width: 8px;
		height: 8px;
		border-radius: 50%;
		flex-shrink: 0;
	}
	.count {
		margin-left: auto;
		color: var(--muted);
	}
	.task-card {
		background: var(--surface);
		border: 1px solid var(--line);
		border-radius: 9px;
		padding: 11px;
		margin-bottom: 8px;
	}
	.task-top {
		display: flex;
		align-items: start;
		gap: 5px;
		justify-content: space-between;
	}
	.task-top strong {
		font-size: 12px;
		overflow-wrap: anywhere;
	}
	.task-card p {
		font-size: 11px;
		color: var(--muted);
		line-height: 1.55;
		white-space: pre-wrap;
		overflow-wrap: anywhere;
		margin-top: 6px;
	}
	.priority {
		font-size: 9px;
		text-transform: capitalize;
		padding: 2px 6px;
		border-radius: 99px;
		background: var(--soft);
		color: var(--muted);
	}
	.priority.urgent {
		color: #ba7765;
	}
	.task-meta {
		font-size: 10px;
		color: var(--muted);
		margin-top: 9px;
	}
	.task-actions {
		display: flex;
		align-items: center;
		gap: 2px;
		margin-top: 9px;
		flex-wrap: wrap;
	}
	.task-actions select {
		width: 100%;
		font-size: 11px;
		padding: 6px;
	}
	.empty {
		color: var(--muted);
		font-size: 12px;
		padding: 18px 8px;
		text-align: center;
	}
	.report-layout {
		display: grid;
		grid-template-columns: minmax(0, 2fr) minmax(0, 1fr);
		gap: 14px;
	}
	.history-panel {
		align-self: start;
	}
	.history-item {
		display: flex;
		flex-direction: column;
		align-items: start;
		gap: 4px;
		padding: 11px;
		border: 1px solid var(--line);
		border-radius: 8px;
		text-align: left;
	}
	.history-item strong {
		font-size: 12px;
	}
	.history-item span {
		font-size: 11px;
		color: var(--muted);
	}
	.date-label {
		flex-shrink: 0;
	}
	.export-row {
		border-top: 1px solid var(--line);
		padding-top: 14px;
		align-items: end;
	}
	.files-header {
		margin-top: 25px;
	}
	.file-list {
		border: 1px solid var(--line);
		border-radius: 12px;
		overflow: hidden;
	}
	.file-row {
		display: flex;
		align-items: center;
		gap: 13px;
		padding: 13px;
		border-bottom: 1px solid var(--line);
	}
	.file-row:last-child {
		border-bottom: 0;
	}
	.file-icon {
		display: grid;
		place-items: center;
		width: 45px;
		height: 45px;
		flex-shrink: 0;
		background: var(--soft);
		border-radius: 8px;
		font-size: 10px;
		font-weight: 750;
	}
	.file-detail {
		flex: 1;
		min-width: 0;
	}
	.file-detail strong,
	.file-detail span {
		display: block;
		overflow-wrap: anywhere;
	}
	.file-detail strong {
		font-size: 13px;
	}
	.file-detail span {
		color: var(--muted);
		font-size: 11px;
		margin-top: 5px;
	}
	.error {
		padding: 12px;
		color: #b96b62;
		font-size: 13px;
		border: 1px solid var(--line);
		border-radius: 8px;
	}
	@media (max-width: 1050px) {
		.quick-grid {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
		.metrics {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
		.board {
			grid-template-columns: repeat(4, minmax(175px, 1fr));
		}
	}
	@media (max-width: 600px) {
		.quick-grid,
		.report-layout {
			grid-template-columns: 1fr;
		}
		.cowork-top,
		.section-header {
			align-items: flex-start;
			flex-wrap: wrap;
		}
		.metric {
			padding: 12px;
		}
		.file-row {
			flex-wrap: wrap;
		}
	}
</style>
