import { WEBUI_API_BASE_URL } from '$lib/constants';

export type Repeat = 'none' | 'daily' | 'weekdays' | 'weekly';
export type Preferences = {
	work_start: string;
	work_end: string;
	working_days: number[];
	quiet_enabled: boolean;
	quiet_start: string;
	quiet_end: string;
	dnd_until: number;
	voice_enabled: boolean;
	snooze_minutes: number;
	access_tasks: boolean;
	access_notes: boolean;
	access_calendar: boolean;
	hydration_enabled: boolean;
	hydration_minutes: number;
	break_enabled: boolean;
	break_minutes: number;
	tasks_enabled: boolean;
	notes_enabled: boolean;
	meetings_enabled: boolean;
	meeting_lead_minutes: number;
	eod_enabled: boolean;
	eod_time: string;
	briefing_enabled: boolean;
	briefing_time: string;
	summary_enabled: boolean;
	summary_time: string;
};
export type Reminder = {
	id: string;
	title: string;
	repeat: Repeat;
	timezone: string;
	next_at: number;
};
export type ReminderEvent = {
	id: string;
	kind: string;
	title: string;
	detail: string;
	source_id: string | null;
	status: 'pending' | 'snoozed' | 'done' | 'dismissed' | 'expired';
	snoozed_until: number | null;
	created_at: number;
	updated_at: number;
};
export type ReminderAction = 'done' | 'snooze' | 'dismiss';

export const browserTimezone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';

export const reminderIcons: Record<string, string> = {
	hydration: '💧',
	break: '🧘',
	task: '📋',
	note: '📝',
	meeting: '📅',
	eod: '🧾',
	briefing: '🌅',
	summary: '🌙',
	custom: '⏰'
};

async function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
	const response = await fetch(`${WEBUI_API_BASE_URL}/companion${path}`, {
		method,
		headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${localStorage.token}` },
		...(body === undefined ? {} : { body: JSON.stringify(body) })
	});
	if (!response.ok) {
		const error = await response.json().catch(() => ({}));
		const detail = Array.isArray(error.detail) ? error.detail[0]?.msg : error.detail;
		throw new Error(typeof detail === 'string' ? detail : 'Could not complete this request.');
	}
	return response.status === 204 ? (undefined as T) : await response.json();
}

export const getPreferences = () => request<Preferences>('/preferences');
export const savePreferences = (preferences: Preferences) =>
	request<Preferences>('/preferences', 'PUT', preferences);
export const listReminders = () => request<Reminder[]>('/reminders');
export const createReminder = (title: string, dueAt: number, repeat: Repeat) =>
	request<Reminder>('/reminders', 'POST', {
		title,
		due_at: dueAt,
		repeat,
		timezone: browserTimezone()
	});
export const deleteReminder = (id: string) => request<void>(`/reminders/${id}`, 'DELETE');
export const listDue = () =>
	request<ReminderEvent[]>(`/due?tz=${encodeURIComponent(browserTimezone())}`);
export const actOnEvent = (id: string, action: ReminderAction) =>
	request<ReminderEvent>(`/events/${id}/action`, 'POST', { action });
export const listHistory = () => request<ReminderEvent[]>('/history');
