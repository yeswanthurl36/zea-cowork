/**
 * Built-in "how do I…" guide for Command Mode. Pure data and search, no DOM.
 * Every menu and button name here matches the interface; update it when the interface changes.
 */

export type HelpTarget =
	| { page: string; label: string }
	| { settings: string; label: string }
	| { run: 'voice' | 'newChat' | 'search' | 'assistant' | 'map' | 'appearance' };

export type HelpContext = {
	isAdmin: boolean;
	/** Optional features switched on for this person. */
	features: Partial<Record<Feature, boolean>>;
};

export type Feature = 'notes' | 'calendar' | 'automations' | 'channels' | 'workspace' | 'voice';

export type HelpTopic = {
	id: string;
	question: string;
	/** Extra words people might use. */
	keywords: string;
	steps: string[];
	note?: string;
	/** Only an administrator can do this. */
	admin?: boolean;
	feature?: Feature;
	target?: HelpTarget;
};

const settings = 'Open your name menu (bottom of the sidebar) → Settings';
const admin = 'Open Settings → under Admin, choose';

export const HELP: HelpTopic[] = [
	// Models and connections
	{
		id: 'add-model-provider',
		question: 'How do I add models?',
		keywords:
			'new model connect provider api key openai anthropic claude gemini groq openrouter ollama connection endpoint url llm',
		admin: true,
		steps: [
			`${admin} Connections.`,
			'For a hosted provider, turn on OpenAI API, press + (Add Connection) and enter the base URL and API key. Any OpenAI-compatible service works.',
			'For local models, turn on Ollama API and add the Ollama address.',
			'Press Save. The models then appear in the model selector at the top of a chat.'
		],
		note: 'To download a new local model, see “How do I download an Ollama model?”.',
		target: { settings: 'admin:connections', label: 'Open Connections' }
	},
	{
		id: 'download-ollama-model',
		question: 'How do I download an Ollama model?',
		keywords: 'pull install local llama mistral qwen gemma offline',
		admin: true,
		steps: [
			`${admin} Models.`,
			'Press Manage.',
			'Type the model name (for example llama3.2) in the pull box and start the download.',
			'Wait for it to finish; it then appears in the model selector.'
		],
		note: 'Ollama must already be connected under Connections. Large models need a lot of disk space and memory.',
		target: { settings: 'admin:models', label: 'Open Models' }
	},
	{
		id: 'custom-model',
		question: 'How do I create my own assistant with instructions or documents?',
		keywords: 'custom model agent persona system prompt bot gpt knowledge tools preset',
		feature: 'workspace',
		steps: [
			'Open Workspace → Models.',
			'Press Create.',
			'Give it a name, choose a base model and write its instructions.',
			'Optionally attach Knowledge, Tools or Skills, then save.',
			'Pick it in the model selector at the top of a chat.'
		],
		target: { page: '/workspace/models', label: 'Open Workspace models' }
	},
	{
		id: 'manage-models',
		question: 'How do I hide, share or reorder models?',
		keywords:
			'visibility public private disable enable order pin access models list not showing missing',
		admin: true,
		steps: [
			`${admin} Models.`,
			'Use the switch beside a model to enable or disable it.',
			'Use its menu to show or hide it, make it public or private, or pin it. Drag to reorder.'
		],
		note: 'If employees cannot see a model, check that it is public or shared with their group.',
		target: { settings: 'admin:models', label: 'Open Models' }
	},
	{
		id: 'choose-model',
		question: 'How do I switch models or set a default?',
		keywords: 'change select default model selector compare multiple',
		steps: [
			'Open a chat and click the model name at the top.',
			'Choose another model.',
			'Press Set as default to use it for new chats.'
		],
		target: { run: 'newChat' }
	},

	// Chat
	{
		id: 'new-chat',
		question: 'How do I start a new or temporary chat?',
		keywords: 'conversation private incognito not saved history',
		steps: [
			'Press New Chat in the sidebar.',
			'For a chat that is not saved in your history, press the Temporary Chat button at the top of a new chat.'
		],
		target: { run: 'newChat' }
	},
	{
		id: 'attach-files',
		question: 'How do I attach a file, webpage or note to a chat?',
		keywords: 'upload document pdf image excel word screenshot camera knowledge reference paste',
		steps: [
			'Press the + button beside the message box.',
			'Choose Upload Files, Capture, Attach Webpage, Attach Notes, Attach Knowledge or Reference Chats.',
			'Type your question and send.'
		],
		note: 'You can also drag files onto the chat. Some models cannot read images or files.',
		target: { run: 'newChat' }
	},
	{
		id: 'web-search',
		question: 'How do I search the web or generate images in a chat?',
		keywords: 'internet online browse picture draw code interpreter tools toggle',
		steps: [
			'Open the integrations menu beside the message box.',
			'Switch on Web Search, Image or Code Interpreter, or pick a tool.',
			'Send your message.'
		],
		note: 'An administrator has to set these up first. If an option is missing, it is not enabled for you.',
		target: { run: 'newChat' }
	},
	{
		id: 'find-chats',
		question: 'How do I find an old chat?',
		keywords: 'search history previous conversation lost',
		steps: ['Press Search in the sidebar.', 'Type words from the conversation.'],
		note: 'Not there? Check Settings → Archived Chats.',
		target: { run: 'search' }
	},
	{
		id: 'organise-chats',
		question: 'How do I share, pin, archive, export or delete a chat?',
		keywords: 'folder rename remove download link send colleague organise organize',
		steps: [
			'Open the chat’s menu (⋯) in the sidebar.',
			'Choose Share, Pin, Archive, Export or Delete.',
			'To group chats, create a folder in the sidebar and drag chats into it.'
		],
		note: 'Anyone who can open a shared link can read that copy of the chat, so check it first.'
	},
	{
		id: 'chat-data',
		question: 'How do I import, export or clear all my chats?',
		keywords: 'backup data controls delete all archive all shared chats files',
		steps: [
			`${settings} → Data Controls.`,
			'Choose Import Chats, Export Chats, Archive All Chats or Delete All Chats.'
		],
		note: 'Delete All Chats cannot be undone. Export first.',
		target: { settings: 'data_controls', label: 'Open Data Controls' }
	},

	// Voice
	{
		id: 'voice',
		question: 'How do I talk to the assistant by voice?',
		keywords: 'voice conversation call microphone speak hologram talk audio',
		feature: 'voice',
		steps: [
			'Open a chat and press the voice conversation button beside the message box.',
			'Allow the microphone.',
			'Speak; it sends after a short silence. Tap, or press M to mute.'
		],
		target: { run: 'voice' }
	},
	{
		id: 'hand-gestures',
		question: 'What hand gestures can I use in voice mode?',
		keywords: 'camera hand control pinch fist swipe thumbs sphere expand tony stark posture',
		feature: 'voice',
		steps: [
			'In voice mode press ✋ Hand control (top left) and allow the camera.',
			'Pinch with one hand and move to turn the sphere. Pinch with both hands and pull apart to open it, push together to close it.',
			'Swipe an open palm to spin it. Hold a fist to reset.',
			'Hold still: open palm stops the speech, V sign mutes, thumbs up sends now, thumbs down discards.'
		],
		note: 'The button only appears when a camera is available and permitted. The camera needs localhost or HTTPS.',
		target: { run: 'voice' }
	},
	{
		id: 'voice-setup',
		question: 'How do I set up speech-to-text and text-to-speech?',
		keywords: 'tts stt voice engine microphone not working language speaker',
		steps: [
			`For your own voice and playback choices: ${settings} → Audio.`,
			'An administrator chooses the engines under Admin → Audio (Speech-to-Text Engine, Text-to-Speech Engine, TTS Voice).'
		],
		note: 'If the microphone does not work, check the browser’s permission for this site.',
		target: { settings: 'audio', label: 'Open Audio settings' }
	},

	// Cowork
	{
		id: 'tasks',
		question: 'How do I create and track tasks?',
		keywords: 'todo task board assign deadline priority status blocked done excel',
		steps: [
			'Open Cowork Home → Task board.',
			'Press + New task and add a title, priority and due date.',
			'Change the status on the card as work progresses. Export Excel downloads the list.'
		],
		note: 'Administrators can also assign tasks to team members.',
		target: { page: '/home?section=tasks', label: 'Open Tasks' }
	},
	{
		id: 'eod',
		question: 'How do I submit my end-of-day report?',
		keywords: 'eod daily report draft submit email export history',
		steps: [
			'Open Cowork Home → EOD reports.',
			'Press Fill from my tasks, then edit the text.',
			'Press Save draft or Submit report.',
			'To download it, choose a format and press Generate file.'
		],
		target: { page: '/home?section=eod', label: 'Open Reports' }
	},
	{
		id: 'files',
		question: 'How do I create Excel, Word, PowerPoint or PDF files?',
		keywords: 'generate document spreadsheet presentation csv download library',
		steps: [
			'Open Cowork Home → Generated files.',
			'Enter a title, pick a format, add the content and press Generate and save file.',
			'Or press Generate with AI and describe what you need.',
			'Download it from My file library.'
		],
		target: { page: '/home?section=files', label: 'Open Files' }
	},
	{
		id: 'reminders',
		question: 'How do I set reminders?',
		keywords:
			'companion robot water hydration break meeting quiet hours do not disturb snooze briefing notification alarm',
		steps: [
			'Press ⏰ on the robot companion (hover over it).',
			'Switch on the reminders you want and set how often and your working hours.',
			'Set quiet hours or Do not disturb if needed.'
		],
		note: 'Reminders are off until you switch them on, and are private to you. They appear while the app is open.',
		target: { run: 'assistant' }
	},
	{
		id: 'companion',
		question: 'What can the robot companion do, and how do I hide it?',
		keywords: 'bot widget move minimize minimise standard mode command mode theme appearance map',
		steps: [
			'Drag the robot to move it.',
			'Hover over it for commands (⌘), the activity map, voice, reminders and minimise.',
			'To hide it entirely, choose Switch to standard mode in Command Mode.',
			'Command Mode also changes the Zea theme.'
		]
	},
	{
		id: 'notes',
		question: 'How do I write and share notes?',
		keywords: 'note document write meeting minutes',
		feature: 'notes',
		steps: [
			'Open Notes from your name menu.',
			'Press New Note and start writing.',
			'Use the note’s menu to share, pin or download it.'
		],
		target: { page: '/notes', label: 'Open Notes' }
	},
	{
		id: 'calendar',
		question: 'How do I add calendar events?',
		keywords: 'schedule meeting event appointment',
		feature: 'calendar',
		steps: [
			'Open Calendar from your name menu.',
			'Create an event, set the time and save.',
			'Use New calendar to keep separate calendars.'
		],
		target: { page: '/calendar', label: 'Open Calendar' }
	},
	{
		id: 'automations',
		question: 'How do I schedule recurring AI work?',
		keywords: 'automation schedule daily weekly cron repeat job',
		feature: 'automations',
		steps: [
			'Open Automations and press New automation.',
			'Write the instructions, choose a model and set the schedule.',
			'Cowork Home also offers templates that are created paused for you to review.'
		],
		target: { page: '/automations', label: 'Open Automations' }
	},
	{
		id: 'channels',
		question: 'How do I create a channel?',
		keywords: 'team group chat room message colleagues',
		feature: 'channels',
		steps: [
			'In the sidebar, press Create Channel.',
			'Name it, choose who has access and create it.'
		]
	},

	// Workspace content
	{
		id: 'knowledge',
		question: 'How do I add company documents for the AI to use?',
		keywords: 'knowledge base rag upload reference train data policy manual folder',
		feature: 'workspace',
		steps: [
			'Open Workspace → Knowledge and create a knowledge base.',
			'Press Add Content to upload files or a folder, add a webpage or paste text.',
			'In a chat, type # and pick it, or attach it to a custom model.'
		],
		note: 'This does not retrain the model; it looks things up in your documents when answering.',
		target: { page: '/workspace/knowledge', label: 'Open Knowledge' }
	},
	{
		id: 'prompts',
		question: 'How do I save reusable prompts?',
		keywords: 'prompt template slash command shortcut',
		feature: 'workspace',
		steps: [
			'Open Workspace → Prompts and press Create.',
			'Give it a command name and the text.',
			'In a chat, type / followed by the command.'
		],
		target: { page: '/workspace/prompts', label: 'Open Prompts' }
	},
	{
		id: 'tools-skills',
		question: 'How do I add tools or skills?',
		keywords: 'tool skill plugin extension python import',
		feature: 'workspace',
		steps: [
			'Open Workspace → Tools or Skills.',
			'Press Create, or import one.',
			'Enable it for a model, or pick it in a chat.'
		],
		note: 'Tools run code on the server. Only add ones you trust.',
		target: { page: '/workspace/tools', label: 'Open Tools' }
	},

	// Administration
	{
		id: 'add-user',
		question: 'How do I add or manage employees?',
		keywords: 'user account invite create employee role password reset pending approve delete csv',
		admin: true,
		steps: [
			'Open Admin Panel → Users.',
			'Press Add User and enter their details and role (you can also import a CSV).',
			'To approve a pending person or reset a password, edit them in the list.'
		],
		target: { page: '/admin/users', label: 'Open Users' }
	},
	{
		id: 'groups',
		question: 'How do I control what employees can access?',
		keywords: 'group permission role access restrict allow sharing',
		admin: true,
		steps: [
			'Open Admin Panel → Users → Groups.',
			'Press New Group, or edit the default permissions.',
			'Set the permissions and add members.',
			'Share models, knowledge or tools with that group.'
		],
		target: { page: '/admin/users/groups', label: 'Open Groups' }
	},
	{
		id: 'signups',
		question: 'How do I control sign-up and login?',
		keywords: 'register registration signup authentication default role group sso ldap oauth',
		admin: true,
		steps: [
			`${admin} Authentication.`,
			'Set whether new people can sign up, and the Default User Role and Default Group.',
			'Save.'
		],
		target: { settings: 'admin:authentication', label: 'Open Authentication' }
	},
	{
		id: 'features',
		question: 'How do I turn features such as notes, channels or calendar on?',
		keywords: 'enable disable missing feature memories automations webhooks not visible',
		admin: true,
		steps: [`${admin} General.`, 'Switch the features on or off and save.'],
		note: 'Employees may also need the matching permission under Admin Panel → Users → Groups.',
		target: { settings: 'admin:general', label: 'Open General' }
	},
	{
		id: 'integrations',
		question: 'How do I connect MCP or external tool servers?',
		keywords: 'integration mcp openapi tool server connect external app terminal',
		admin: true,
		steps: [
			`${admin} Integrations.`,
			'Under External Tool Servers press Add Connection.',
			'Choose MCP or OpenAPI, enter the address and authentication, then save.'
		],
		note: 'Connect only servers your company has approved.',
		target: { settings: 'admin:integrations', label: 'Open Integrations' }
	},
	{
		id: 'admin-web-search',
		question: 'How do I set up web search?',
		keywords: 'enable internet search engine api key searxng google brave tavily',
		admin: true,
		steps: [
			`${admin} Web Search.`,
			'Switch on Web Search, choose a Web Search Engine, enter its key or address and save.'
		],
		target: { settings: 'admin:web', label: 'Open Web Search' }
	},
	{
		id: 'admin-images',
		question: 'How do I set up image generation?',
		keywords: 'enable images video dall-e comfyui automatic1111 engine',
		admin: true,
		steps: [
			`${admin} Images & Videos.`,
			'Switch on Image Generation, choose the engine, enter its details and save.'
		],
		target: { settings: 'admin:images', label: 'Open Images & Videos' }
	},
	{
		id: 'admin-documents',
		question: 'How do I change how documents are read and searched?',
		keywords: 'rag embedding ocr chunk upload size limit extraction reindex file too large',
		admin: true,
		steps: [
			`${admin} Documents.`,
			'Change extraction, embedding, chunking or upload limits and save.'
		],
		note: 'After changing the embedding model, reindex the knowledge bases. Do not press the reset buttons unless you mean to erase data.',
		target: { settings: 'admin:documents', label: 'Open Documents' }
	},
	{
		id: 'analytics',
		question: 'Where can I see usage and quality?',
		keywords: 'analytics statistics tokens report evaluation feedback leaderboard',
		admin: true,
		steps: [
			`${admin} Analytics for usage.`,
			'Open Admin Panel → Evaluations for feedback and ratings.'
		],
		target: { settings: 'admin:analytics', label: 'Open Analytics' }
	},
	{
		id: 'backup',
		question: 'How do I back up or export the platform data?',
		keywords: 'database backup restore export config users chats migrate',
		admin: true,
		steps: [`${admin} Database.`, 'Export the configuration, database, users or chats you need.'],
		note: 'Keep exports somewhere private; they can contain everyone’s data.',
		target: { settings: 'admin:db', label: 'Open Database' }
	},

	// Personal
	{
		id: 'password',
		question: 'How do I change my password or profile?',
		keywords: 'account name picture avatar email security reset forgot',
		steps: [
			`${settings} → Account.`,
			'Edit your profile, or use Change Password (current password, new password, confirm).'
		],
		note: 'Forgot your password? Ask an administrator to reset it.',
		target: { settings: 'account', label: 'Open Account' }
	},
	{
		id: 'appearance',
		question: 'How do I change the theme, language or layout?',
		keywords: 'dark light mode colour color language interface font notification',
		steps: [
			'Open Command Mode (⌘ on the robot) and choose Appearance.',
			'Pick a theme, Light or Dark mode, an accent colour and how strong the glass effect is.',
			'Turn on Performance mode if the interface feels slow.',
			`For language: ${settings} → General.`
		],
		target: { run: 'appearance', label: 'Open Appearance' }
	},
	{
		id: 'memory',
		question: 'How do I make the assistant remember things about me?',
		keywords: 'memory personalization remember forget preferences',
		steps: [
			`${settings} → Personalization.`,
			'Switch on Memory, and press Manage to view, add or remove memories.'
		],
		note: 'If Personalization is missing, memories are not enabled for you.',
		target: { settings: 'personalization', label: 'Open Personalization' }
	},
	{
		id: 'shortcuts',
		question: 'What keyboard shortcuts are there?',
		keywords: 'keys hotkey keyboard quick',
		steps: [`${settings} → Keyboard to see the list.`],
		target: { settings: 'shortcuts', label: 'Open Keyboard' }
	}
];

const STOP = new Set(
	'a an and are at be bot can could do does for from get have how i in is it me my of on or please should the there to use want we what where which who why will with would you your platform zea cowork'.split(
		' '
	)
);

const SAME: Record<string, string> = { make: 'create', remove: 'delete', modify: 'change' };

/** Lower-cased words with simple plural and -ing endings removed. */
export function words(text: string): string[] {
	return (text.toLowerCase().match(/[a-z0-9]+/g) ?? [])
		.filter((word) => !STOP.has(word))
		.map((word) => {
			const stem = word.length > 5 ? word.replace(/ing$/, '') : word;
			const single = stem.length > 3 ? stem.replace(/(?<!s)s$/, '') : stem;
			return SAME[single] ?? single;
		});
}

/** Whether the text reads like a question rather than the name of a command. */
export const looksLikeQuestion = (text: string) =>
	/\?|^\s*(how|where|what|why|when|which|who|can|could|do|does|is|are|i want|i need|help)\b/i.test(
		text
	);

export function available(topic: HelpTopic, context: HelpContext): boolean {
	if (context.isAdmin) return true;
	return !topic.admin && (!topic.feature || !!context.features[topic.feature]);
}

/** Best matching topics for a question, strongest first. */
export function searchHelp(query: string, limit = 3): HelpTopic[] {
	const asked = [...new Set(words(query))];
	if (!asked.length) return [];
	const scored = HELP.map((topic) => {
		const title = new Set(words(topic.question));
		const extra = new Set(words(topic.keywords));
		let score = 0;
		let matched = 0;
		for (const word of asked) {
			const points = title.has(word) ? 3 : extra.has(word) ? 2 : 0;
			score += points;
			if (points) matched++;
		}
		// Require a fair share of the question to be understood.
		return { topic, score: matched / asked.length >= 0.4 ? score : 0 };
	})
		.filter((item) => item.score >= 2)
		.sort((a, b) => b.score - a.score);
	return scored
		.filter((item) => item.score >= scored[0].score * 0.5)
		.slice(0, limit)
		.map((item) => item.topic);
}

/** Why this person cannot follow a topic, if they cannot. */
export function restriction(topic: HelpTopic, context: HelpContext): string | null {
	if (available(topic, context)) return null;
	return topic.admin
		? 'Only an administrator can do this. Please ask your administrator.'
		: 'This feature is not enabled for your account. Please ask your administrator.';
}

/** Instructions for the AI fallback, so that it answers from this guide and does not invent menus. */
export function helpPrompt(context: HelpContext): string {
	const guide = HELP.map((topic) => {
		const blocked = restriction(topic, context);
		return [
			`## ${topic.question}`,
			blocked ?? topic.steps.map((step, i) => `${i + 1}. ${step}`).join('\n'),
			blocked ? '' : (topic.note ?? '')
		]
			.filter(Boolean)
			.join('\n');
	}).join('\n\n');
	return `You are the built-in help assistant of Zea Cowork, a company AI workspace based on Open WebUI.
Answer the person's question about using this platform. Be brief: a short answer, then numbered steps if needed.
The person is ${context.isAdmin ? 'an administrator' : 'an employee without administrator rights'}.
Use the guide below. Never invent menus, buttons or settings. If the guide does not cover the question, say you are not certain and suggest asking an administrator or searching Settings.
Never ask for or repeat passwords or API keys. Write plain text without Markdown.

${guide}`;
}
