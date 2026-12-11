import { toolCallLabel } from './Messages/builtinToolLabels';
export type ActivityState = 'done' | 'running' | 'waiting' | 'failed' | 'stopped';
export type ActivityEvent = {
	id: string;
	title: string;
	state: ActivityState;
	kind: string;
	detail?: string;
};

const readable = (value: unknown) =>
	String(value ?? '')
		.replace(/^builtin:/, '')
		.replace(/[_-]+/g, ' ')
		.replace(/^./, (c) => c.toUpperCase())
		.slice(0, 140);
const callTypes = new Set([
	'function_call',
	'web_search_call',
	'file_search_call',
	'computer_call',
	'open_webui:code_interpreter'
]);
const doneStates = new Set(['completed', 'done', 'success']);
const failedStates = new Set(['failed', 'error']);
const waitingStates = new Set(['pending', 'queued', 'requires_approval', 'awaiting_approval']);
const stoppedStates = new Set(['rejected', 'cancelled', 'canceled', 'incomplete', 'interrupted']);
const stateFor = (status: string, finished: boolean, hasResult: boolean): ActivityState => {
	if (failedStates.has(status)) return 'failed';
	if (stoppedStates.has(status)) return 'stopped';
	if (waitingStates.has(status)) return 'waiting';
	if (doneStates.has(status) || hasResult) return 'done';
	return finished ? 'stopped' : 'running';
};
const isFailure = (result: any) => {
	if (failedStates.has(String(result?.status ?? ''))) return true;
	// Interpret structured error flags, not arbitrary result text; never display raw tool data here.
	const parts = Array.isArray(result?.output) ? result.output : [];
	for (const part of parts) {
		if (typeof part?.text !== 'string' || part.text.length > 100000) continue;
		if (/^(error:|exception:|traceback|http error!)/i.test(part.text.trim())) return true;
		try {
			const object = JSON.parse(part.text);
			if (
				object &&
				typeof object === 'object' &&
				!Array.isArray(object) &&
				(object.error ||
					object.success === false ||
					object.ok === false ||
					failedStates.has(String(object.status)))
			)
				return true;
		} catch {}
	}
	return false;
};
export function buildActivity(message: any, hasRequest: boolean, busy: boolean): ActivityEvent[] {
	const events: ActivityEvent[] = [];
	if (hasRequest)
		events.push({ id: 'request', title: 'Request received', state: 'done', kind: 'Conversation' });
	const output = Array.isArray(message?.output) ? message.output : [];
	const finished = message?.done === true;
	const results = new Map<string, any>();
	for (const item of output)
		if (item?.type === 'function_call_output' && !item.hidden && item.call_id)
			results.set(String(item.call_id), item);
	const calls = output.filter((item: any) => !item?.hidden && callTypes.has(item?.type));
	for (const [idx, item] of calls.entries()) {
		const name = String(
			item.name ??
				(item.type === 'web_search_call'
					? 'search_web'
					: item.type === 'file_search_call'
						? 'file_search'
						: item.type === 'open_webui:code_interpreter'
							? 'execute_code'
							: item.type)
		);
		const result = results.get(String(item.call_id ?? item.id ?? ''));
		const state = isFailure(result)
			? 'failed'
			: stateFor(String(item.status ?? ''), finished, !!result);
		const title =
			toolCallLabel(
				{
					name,
					tool_id: item.tool_id,
					display_label: item.display_labels?.completed ?? item.display_label,
					running_label: item.display_labels?.running
				},
				state === 'done',
				state === 'failed',
				(x) => x
			) || readable(name);
		events.push({
			id: 'call-' + String(item.call_id ?? item.id ?? idx) + '-' + idx,
			title: String(title).slice(0, 140),
			state,
			kind:
				item.tool_type === 'mcp'
					? 'MCP tool'
					: item.type === 'web_search_call'
						? 'Web search'
						: item.type === 'file_search_call'
							? 'File search'
							: item.type === 'open_webui:code_interpreter'
								? 'Code execution'
								: 'Tool',
			detail:
				state === 'waiting'
					? 'Approval or execution pending'
					: state === 'failed'
						? 'See the original tool result for details'
						: state === 'done'
							? 'Result recorded in the conversation'
							: state === 'stopped'
								? 'Execution ended without a confirmed result'
								: 'Waiting for the result'
		});
	}
	// Legacy messages and provider status events remain represented without duplicating all tool calls.
	const statuses = Array.isArray(message?.statusHistory)
		? message.statusHistory
		: message?.status
			? [message.status]
			: [];
	const visible = statuses.filter((s: any) => s && !s.hidden && (s.description || s.action));
	const selected = calls.length
		? visible.filter((s: any) =>
				['image_generation', 'video_generation', 'web_search', 'knowledge_search'].includes(
					s.action
				)
			)
		: visible;
	const byAction = new Map<string, ActivityEvent>();
	for (const [idx, s] of selected.entries()) {
		const key = String(s.action ?? s.description ?? idx);
		const failed = !!s.error || /^(failed|an error occurred)/i.test(String(s.description ?? ''));
		byAction.set(key, {
			id: 'status-' + key + '-' + idx,
			title: String(s.description ?? readable(s.action)).slice(0, 140),
			state: failed ? 'failed' : s.done ? 'done' : finished ? 'stopped' : 'running',
			kind: 'Service status'
		});
	}
	events.push(...byAction.values());
	if (message?.error)
		events.push({
			id: 'response',
			title: 'Response failed',
			state: 'failed',
			kind: 'Conversation'
		});
	else if (message?.role === 'assistant' && finished)
		events.push({
			id: 'response',
			title: 'Response finished',
			state: 'done',
			kind: 'Conversation'
		});
	else if (busy)
		events.push({
			id: 'response',
			title:
				message?.content || output.some((i: any) => i.type === 'message')
					? 'Receiving assistant response'
					: 'Waiting for assistant output',
			state: 'running',
			kind: 'Conversation'
		});
	return events;
}
export function resultFiles(message: any) {
	const files = Array.isArray(message?.files) ? message.files : [];
	return files
		.filter((f: any) => f && ['file', 'image', 'video'].includes(f.type))
		.map((f: any, i: number) => ({
			id: String(f.id ?? i),
			name: String(
				f.name ??
					f.filename ??
					(f.type === 'image'
						? 'Generated image'
						: f.type === 'video'
							? 'Generated video'
							: 'Generated file')
			).slice(0, 120),
			type: String(f.type)
		}));
}
