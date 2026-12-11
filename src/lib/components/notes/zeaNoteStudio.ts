// Note Studio: per-note look (cover emoji, colour mood) and writing goal, kept on this device.
import { writable } from 'svelte/store';

export type NoteMood =
	| 'none'
	| 'sky'
	| 'mint'
	| 'sunset'
	| 'lavender'
	| 'rose'
	| 'graphite'
	| 'matrix';
export type NoteStyle = { emoji: string; mood: NoteMood; goal: number };

export const MOODS: { id: NoteMood; label: string; gradient: string }[] = [
	{ id: 'none', label: 'None', gradient: 'transparent' },
	{ id: 'sky', label: 'Sky', gradient: 'linear-gradient(120deg, #5ac8fa, #007aff 55%, #5856d6)' },
	{ id: 'mint', label: 'Mint', gradient: 'linear-gradient(120deg, #a8f0c6, #34c759 55%, #0a8f6a)' },
	{
		id: 'sunset',
		label: 'Sunset',
		gradient: 'linear-gradient(120deg, #ffd166, #ff9f0a 45%, #ff375f)'
	},
	{
		id: 'lavender',
		label: 'Lavender',
		gradient: 'linear-gradient(120deg, #e0c3fc, #af52de 55%, #5e5ce6)'
	},
	{ id: 'rose', label: 'Rose', gradient: 'linear-gradient(120deg, #ffc1cc, #ff6482 55%, #c2185b)' },
	{
		id: 'graphite',
		label: 'Graphite',
		gradient: 'linear-gradient(120deg, #8e8e93, #48484a 55%, #1c1c1e)'
	},
	{
		id: 'matrix',
		label: 'Terminal',
		gradient: 'linear-gradient(120deg, #0b141c, #0e3a24 55%, #1f6bff)'
	}
];

export const EMOJIS = [
	'📝',
	'💡',
	'🚀',
	'📌',
	'🎯',
	'📚',
	'🧠',
	'🗓️',
	'✅',
	'🔥',
	'🌱',
	'🎨',
	'🐞',
	'💬',
	'📈',
	'🐉'
];

const KEY = 'zeaNoteStudio';
const DEFAULT: NoteStyle = { emoji: '', mood: 'none', goal: 0 };

function load(): Record<string, NoteStyle> {
	try {
		return JSON.parse(localStorage.getItem(KEY) ?? '{}');
	} catch {
		return {};
	}
}

export const noteStyles = writable<Record<string, NoteStyle>>(
	typeof localStorage === 'undefined' ? {} : load()
);
noteStyles.subscribe((value) => {
	try {
		if (typeof localStorage !== 'undefined') localStorage.setItem(KEY, JSON.stringify(value));
	} catch {}
});

export const styleFor = (
	all: Record<string, NoteStyle>,
	id: string | null | undefined
): NoteStyle => ({
	...DEFAULT,
	...(id ? all[id] : {})
});

export function setNoteStyle(id: string, patch: Partial<NoteStyle>) {
	noteStyles.update((all) => ({ ...all, [id]: { ...styleFor(all, id), ...patch } }));
}

export const gradientFor = (mood: NoteMood) =>
	MOODS.find((m) => m.id === mood)?.gradient ?? 'transparent';

/** Focus mode is on while this holds the note id. */
export const focusNoteId = writable<string | null>(null);

const today = () =>
	new Date().toLocaleDateString(undefined, {
		weekday: 'long',
		year: 'numeric',
		month: 'long',
		day: 'numeric'
	});

export const TEMPLATES: {
	id: string;
	icon: string;
	label: string;
	detail: string;
	mood: NoteMood;
	html: () => string;
}[] = [
	{
		id: 'meeting',
		mood: 'sky',
		icon: '🗣️',
		label: 'Meeting notes',
		detail: 'Agenda, decisions and action items',
		html: () =>
			`<h2>Meeting · ${today()}</h2><p><strong>Attendees:</strong> </p><h3>Agenda</h3><ul><li><p></p></li></ul><h3>Notes</h3><p></p><h3>Decisions</h3><ul><li><p></p></li></ul><h3>Action items</h3><ul data-type="taskList"><li data-type="taskItem" data-checked="false"><p>Owner — task — due date</p></li></ul>`
	},
	{
		id: 'journal',
		mood: 'sunset',
		icon: '🌤️',
		label: 'Daily journal',
		detail: 'Gratitude, focus and reflection',
		html: () =>
			`<h2>${today()}</h2><h3>🙏 Grateful for</h3><ol><li><p></p></li></ol><h3>🎯 Today's top 3</h3><ul data-type="taskList"><li data-type="taskItem" data-checked="false"><p></p></li><li data-type="taskItem" data-checked="false"><p></p></li><li data-type="taskItem" data-checked="false"><p></p></li></ul><h3>🌙 Reflection</h3><p></p>`
	},
	{
		id: 'project',
		mood: 'lavender',
		icon: '🚀',
		label: 'Project plan',
		detail: 'Goal, scope, milestones and risks',
		html: () =>
			`<h2>Project plan</h2><h3>Goal</h3><p></p><h3>Scope</h3><ul><li><p><strong>In:</strong> </p></li><li><p><strong>Out:</strong> </p></li></ul><h3>Milestones</h3><table><tbody><tr><th><p>Milestone</p></th><th><p>Owner</p></th><th><p>Date</p></th></tr><tr><td><p></p></td><td><p></p></td><td><p></p></td></tr></tbody></table><h3>Risks</h3><ul><li><p></p></li></ul>`
	},
	{
		id: 'bug',
		mood: 'rose',
		icon: '🐞',
		label: 'Bug report',
		detail: 'Steps, expected vs actual',
		html: () =>
			`<h2>Bug: </h2><p><strong>Severity:</strong> </p><h3>Steps to reproduce</h3><ol><li><p></p></li></ol><h3>Expected</h3><p></p><h3>Actual</h3><p></p><h3>Environment</h3><pre><code>browser / OS / version</code></pre>`
	},
	{
		id: 'brainstorm',
		mood: 'mint',
		icon: '💡',
		label: 'Brainstorm',
		detail: 'Problem, wild ideas, next step',
		html: () =>
			`<h2>💡 Brainstorm</h2><blockquote><p>How might we … ?</p></blockquote><h3>Wild ideas</h3><ul><li><p></p></li></ul><h3>Best bets</h3><ul data-type="taskList"><li data-type="taskItem" data-checked="false"><p></p></li></ul><h3>Next step</h3><p></p>`
	},
	{
		id: 'weekly',
		mood: 'graphite',
		icon: '📈',
		label: 'Weekly review',
		detail: 'Wins, lessons and next week',
		html: () =>
			`<h2>Weekly review · ${today()}</h2><h3>🏆 Wins</h3><ul><li><p></p></li></ul><h3>📚 Lessons</h3><ul><li><p></p></li></ul><h3>🔜 Next week</h3><ul data-type="taskList"><li data-type="taskItem" data-checked="false"><p></p></li></ul>`
	},
	{
		id: 'cornell',
		mood: 'sky',
		icon: '🎓',
		label: 'Study notes',
		detail: 'Cornell method: cues, notes, summary',
		html: () =>
			`<h2>Topic: </h2><table><tbody><tr><th><p>Cues / questions</p></th><th><p>Notes</p></th></tr><tr><td><p></p></td><td><p></p></td></tr></tbody></table><h3>Summary</h3><p></p>`
	}
];

export const PROMPTS = [
	'What surprised you today?',
	'Describe the problem as if explaining it to a 10-year-old.',
	'What would you do if you knew you could not fail?',
	'List 10 ideas — the last 3 are usually the best.',
	'What is the one thing that would make everything else easier?',
	'Write the headline you want to read about this project in a year.',
	'What did you learn this week that you want to remember?',
	'Which assumption here is most likely wrong?'
];
