import { WEBUI_API_BASE_URL } from '$lib/constants';

export type Mode = 'dry_run' | 'guide' | 'drive' | 'background';
export type TaskState =
	| 'queued'
	| 'running'
	| 'paused'
	| 'waiting_confirmation'
	| 'completed'
	| 'failed'
	| 'stopped'
	| 'needs_input';

export type AgentStatus = {
	connected: boolean;
	name?: string;
	os?: string;
	screen?: { width: number; height: number } | null;
	since?: number;
};
export type Status = {
	modes: Mode[];
	unsupported_modes: Record<string, string>;
	agent: AgentStatus;
	active_task_id: string | null;
	agent_download_url?: string;
};
export type Device = {
	id: string;
	name: string;
	created_at: number;
	last_seen: number;
	connected: boolean;
};
export type TaskSummary = {
	id: string;
	goal: string;
	mode: Mode;
	model_id: string;
	status: TaskState;
	summary: string;
	created_at: number;
	finished_at: number | null;
};
export type TaskAction = {
	id: string;
	seq: number;
	kind: string;
	description: string;
	status: 'planned' | 'done' | 'failed';
	risk: string | null;
	error: string | null;
};
export type GuideStep = {
	seq: number;
	instruction: string;
	target: string;
	point: { x: number; y: number } | null;
	image_size: { width: number; height: number };
};
export type TaskDetail = TaskSummary & {
	actions: TaskAction[];
	live?: {
		preview: { image_b64: string; width: number; height: number; active_window: string } | null;
		confirmation: { id: string; description: string; reason: string } | null;
		guide: GuideStep[];
		notes: string[];
		paused: boolean;
	};
};
export type TaskForm = {
	goal: string;
	mode: Mode;
	model_id: string;
	confirm_every: boolean;
	target_app?: string;
};

async function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
	const response = await fetch(`${WEBUI_API_BASE_URL}/computer-use${path}`, {
		method,
		headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${localStorage.token}` },
		...(body === undefined ? {} : { body: JSON.stringify(body) })
	});
	if (!response.ok) {
		const error = await response.json().catch(() => ({}));
		throw new Error(
			typeof error.detail === 'string' ? error.detail : 'Could not complete this request.'
		);
	}
	return response.status === 204 ? (undefined as T) : await response.json();
}

export type Settings = {
	enabled: boolean;
	planner_model: string;
	decision_model: string;
	fallback_models: string[];
	free_models_only: boolean;
	confirm_every: boolean;
	use_ocr: boolean;
	risk_check: boolean;
	retention_days: number;
	excluded_apps: string[];
};
export type ModelHealth = {
	model_id: string;
	text_ok: boolean;
	text_ms?: number;
	vision_ok: boolean | null;
	vision_ms?: number;
	error: string | null;
};
export type Diagnostics = {
	summary: {
		tasks: number;
		by_status: Record<string, number>;
		success_rate: number | null;
		actions: number;
		failed_actions: number;
		retry_rate: number | null;
		avg_model_ms: number | null;
		avg_observe_ms: number | null;
		avg_act_ms: number | null;
		avg_ocr_ms: number | null;
		model_calls: number;
		tokens_in: number;
		tokens_out: number;
		estimated_cost: number | null;
	};
	agent: { connected: boolean; seconds_since_heartbeat: number | null; name: string | null };
	engines: Record<string, string>;
	note: string;
};

export type LiveFrame = {
	live: boolean;
	waiting?: boolean;
	unchanged?: boolean;
	blocked?: string | null;
	seq?: number;
	image_b64?: string;
	width?: number;
	height?: number;
	active_window?: string;
	age?: number;
};
export type LiveReply = {
	say: string;
	point: { x: number; y: number; label: string } | null;
	task: { goal: string; mode: Mode; target_app: string | null } | null;
};
export const liveStart = () => request<{ ok: boolean }>('/live/start', 'POST');
export const liveStop = () => request<{ ok: boolean }>('/live/stop', 'POST');
export const getLiveFrame = (after: number) => request<LiveFrame>(`/live/frame?after=${after}`);
export const askLive = (
	question: string,
	model_id: string,
	history: { role: string; text: string }[]
) => request<LiveReply>('/live/ask', 'POST', { question, model_id, history });

export const getSettings = () => request<Settings>('/settings');
export const saveSettings = (settings: Settings) => request<Settings>('/settings', 'PUT', settings);
export const checkModel = (model_id: string) =>
	request<ModelHealth>('/health', 'POST', { model_id });
export const getDiagnostics = () => request<Diagnostics>('/diagnostics');

export const getStatus = () => request<Status>('/status');
export const listDevices = () => request<Device[]>('/devices');
export const forgetDevice = (id: string) => request<void>(`/devices/${id}`, 'DELETE');
export const createPairingCode = () =>
	request<{ code: string; expires_in: number }>('/pair', 'POST');
export const disconnectAgent = () => request<{ ok: boolean }>('/agent/disconnect', 'POST');
export const startTask = (form: TaskForm) =>
	request<{ id: string; status: TaskState }>('/tasks', 'POST', form);
export const listTasks = () => request<TaskSummary[]>('/tasks');
export const getTask = (id: string) => request<TaskDetail>(`/tasks/${id}`);
export const pauseTask = (id: string) => request<{ ok: boolean }>(`/tasks/${id}/pause`, 'POST');
export const resumeTask = (id: string) => request<{ ok: boolean }>(`/tasks/${id}/resume`, 'POST');
export const stopTask = (id: string) => request<{ ok: boolean }>(`/tasks/${id}/stop`, 'POST');
export const stopAll = () => request<{ ok: boolean }>('/stop-all', 'POST');
export const confirmAction = (id: string, actionId: string, approve: boolean) =>
	request<{ ok: boolean }>(`/tasks/${id}/confirm`, 'POST', { action_id: actionId, approve });
export const deleteTask = (id: string) => request<void>(`/tasks/${id}`, 'DELETE');
export const clearHistory = () => request<void>('/tasks', 'DELETE');
