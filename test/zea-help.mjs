// Check Command Mode help matching. Run: node test/zea-help.mjs
import assert from 'node:assert/strict';
import { build } from 'esbuild';

const out = await build({
	entryPoints: ['src/lib/components/layout/zeaHelp.ts'],
	bundle: true,
	write: false,
	format: 'esm'
});
const { HELP, searchHelp, restriction, helpPrompt, looksLikeQuestion } = await import(
	`data:text/javascript,${encodeURIComponent(out.outputFiles[0].text)}`
);

const expected = {
	'where to add models': 'add-model-provider',
	'how do I add a new model?': 'add-model-provider',
	'where do i put my openai api key': 'add-model-provider',
	'how to download llama': 'download-ollama-model',
	'how to create a custom assistant': 'custom-model',
	'change default model': 'choose-model',
	'how can I upload a pdf': 'attach-files',
	'where are my old chats': 'find-chats',
	'how to share a chat': 'organise-chats',
	'how to talk with voice': 'voice',
	'what hand gestures are there': 'hand-gestures',
	'how do I create a task': 'tasks',
	'submit eod report': 'eod',
	'how to make an excel file': 'files',
	'set water reminder': 'reminders',
	'how to add company documents': 'knowledge',
	'how to add a new employee': 'add-user',
	'restrict permissions for a group': 'groups',
	'connect an MCP server': 'integrations',
	'how do I enable web search': 'admin-web-search',
	'change my password': 'password',
	'switch to dark mode': 'appearance',
	'keyboard shortcuts': 'shortcuts',
	'backup the database': 'backup'
};
const wrong = Object.entries(expected)
	.map(([question, id]) => [question, id, searchHelp(question).map((topic) => topic.id)])
	.filter(([, id, found]) => !found.includes(id));
assert.deepEqual(wrong, [], 'every question finds its topic');

assert.deepEqual(searchHelp('what is the weather in paris'), []);
assert.deepEqual(searchHelp(''), []);
assert.ok(looksLikeQuestion('where to add models'));
assert.ok(!looksLikeQuestion('voice'));
assert.equal(new Set(HELP.map((topic) => topic.id)).size, HELP.length, 'ids are unique');

const employee = { isAdmin: false, features: { workspace: false } };
const add = HELP.find((topic) => topic.id === 'add-model-provider');
assert.match(restriction(add, employee), /administrator/);
assert.equal(restriction(add, { isAdmin: true, features: {} }), null);
assert.ok(!helpPrompt(employee).includes(add.steps[1]), 'employees get no admin steps from the AI');
assert.ok(helpPrompt({ isAdmin: true, features: {} }).includes(add.steps[1]));
console.log(`Help checks passed (${HELP.length} topics)`);
