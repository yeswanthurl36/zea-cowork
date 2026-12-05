import { WEBUI_API_BASE_URL } from '$lib/constants';

export type TaskStatus = 'todo' | 'in_progress' | 'blocked' | 'done';
export type Priority = 'low' | 'normal' | 'high' | 'urgent';
export type FileFormat = 'xlsx' | 'docx' | 'pptx' | 'pdf' | 'csv';
export type TaskForm = {
	title: string;
	description: string;
	status: TaskStatus;
	priority: Priority;
	due_date: string | null;
	assignee_id: string | null;
};
export type Task = TaskForm & {
	id: string;
	owner_id: string;
	assignee_id: string;
	completed_at: number | null;
	created_at: number;
	updated_at: number;
};
export type ReportForm = {
	report_date: string;
	completed: string;
	in_progress: string;
	blockers: string;
	tomorrow: string;
	status: 'draft' | 'submitted';
};
export type Report = ReportForm & { id: string; owner_id: string; updated_at: number };
export type Artifact = {
	id: string;
	title: string;
	filename: string;
	format: FileFormat;
	size: number;
	created_at: number;
};
export type TeamMember = { id: string; name: string };

async function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
	const response = await fetch(`${WEBUI_API_BASE_URL}/cowork${path}`, {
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

export const listTasks = () => request<Task[]>('/tasks');
export const listTeam = () => request<TeamMember[]>('/team');
export const saveTask = (task: TaskForm, id?: string) =>
	request<Task>(id ? `/tasks/${id}` : '/tasks', id ? 'PUT' : 'POST', task);
export const deleteTask = (id: string) => request<void>(`/tasks/${id}`, 'DELETE');
export const listReports = () => request<Report[]>('/reports');
export const suggestReport = (date: string) =>
	request<Omit<ReportForm, 'report_date' | 'status'>>(
		`/reports/suggest?report_date=${encodeURIComponent(date)}`
	);
export const saveReport = (report: ReportForm) => request<Report>('/reports', 'PUT', report);
export const listArtifacts = () => request<Artifact[]>('/artifacts');
export const createArtifact = (title: string, format: FileFormat, content: string) =>
	request<Artifact>('/artifacts', 'POST', { title, format, content });
export const exportTasks = (format: FileFormat) =>
	request<Artifact>('/tasks/export', 'POST', { format });
export const exportReport = (id: string, format: FileFormat) =>
	request<Artifact>(`/reports/${id}/export`, 'POST', { format });
export const deleteArtifact = (id: string) => request<void>(`/artifacts/${id}`, 'DELETE');

export async function downloadArtifact(item: Artifact) {
	const response = await fetch(`${WEBUI_API_BASE_URL}/cowork/artifacts/${item.id}/download`, {
		headers: { Authorization: `Bearer ${localStorage.token}` }
	});
	if (!response.ok) throw new Error('Unable to download this file.');
	const url = URL.createObjectURL(await response.blob());
	const link = document.createElement('a');
	link.href = url;
	link.download = item.filename;
	link.click();
	setTimeout(() => URL.revokeObjectURL(url), 1000);
}
