import { WEBUI_API_BASE_URL } from '$lib/constants';

export type Mode = 'dry_run' | 'guide' | 'drive';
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

export const getStatus = () => request<Status>('/status');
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
