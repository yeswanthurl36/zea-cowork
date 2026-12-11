<script lang="ts">
	import { toast } from 'svelte-sonner';
	import { getContext, onDestroy } from 'svelte';
	import { setArtifactRepairContext } from '../../stores/artifactRepair';
	import {
		artifactIdentity,
		mergeImportedArtifacts,
		completedArtifacts,
		websiteRevision
	} from '../../utils/artifactRevisions';
	import { importLocalProject, importInterpreterProject } from '../../utils/projectImport';
	import { createPyodideWorker } from '../../pyodide/createPyodideWorker';
	import type { Readable } from 'svelte/store';
	const i18n: any = getContext('i18n');

	import { config, settings, pyodideWorker, user } from '$lib/stores';
	import { copyToClipboard } from '$lib/utils';
	import { injectCsp } from '$lib/utils/csp';
	import { isSourceFileArtifact, type SourceArtifact } from '$lib/utils/sourceArtifacts';
	import {
		canPreviewReact,
		createReactPreview,
		createWebsitePreview,
		getPreviewDependencyReport,
		validatePreviewProject,
		type PreviewSyntaxIssue
	} from '$lib/utils/reactArtifactPreview';
	import { collectWebsiteProject } from '$lib/utils/websiteProject';
	import type { WebsiteProject } from '$lib/utils/websiteProject';
	import {
		findWebsiteImageSlots,
		websiteSlotId,
		websiteAssetExtension,
		replaceWebsiteImages
	} from '$lib/utils/websiteImages';
	import { listWebsiteAssets, generateWebsiteAsset } from '$lib/apis/images/websiteAssets';
	import { getFileBlobById } from '$lib/apis/files';

	import Icon from './FileNav/Icon.svelte';
	import Tooltip from '../common/Tooltip.svelte';
	import SvgPanZoom from '../common/SVGPanZoom.svelte';

	export let overlay = false;
	export let artifacts: Readable<SourceArtifact[]>;
	/** The code block to show; a new object selects it again. */
	export let selection: { code: string } | null = null;
	export let chatId = '';
	export let onRepair: ((text: string) => Promise<boolean>) | null = null;

	let contents: SourceArtifact[] = [];
	let imported: SourceArtifact[] = [];
	let importBaseline = new Set<string>();
	let importChat = '';
	let importOpen = false,
		importBusy = false,
		importMessage = '',
		folderName = '';
	let folderInput: HTMLInputElement;
	$: if (importChat !== chatId) {
		importChat = chatId;
		imported = [];
		importBaseline = new Set();
		importMessage = '';
		closeWebsite();
		currentWebsiteRoute = '/';
		syntaxIssues = [];
		validationNotice = '';
		dependencyNotice = '';
	}
	async function importFolder(files: FileList | null) {
		if (!files?.length || importBusy) return;
		const id = chatId;
		importBusy = true;
		importMessage = '';
		try {
			const result = await importLocalProject(files);
			if (chatId === id) {
				importBaseline = new Set(($artifacts ?? []).map(artifactIdentity));
				imported = result;
				selectedContentIdx = Math.max(
					0,
					result.findIndex((item) =>
						/^(?:src\/)?app\/page\.(?:tsx|jsx|ts|js)$/.test(item.filename ?? '')
					)
				);
				closeWebsite();
				importMessage =
					'Imported ' + result.length + ' source files. Select Run website for a client preview.';
			}
		} catch (e) {
			if (chatId === id) importMessage = String(e);
		} finally {
			importBusy = false;
			if (folderInput) folderInput.value = '';
		}
	}
	async function importSandbox() {
		if (importBusy) return;
		const id = chatId;
		importBusy = true;
		importMessage = '';
		try {
			if (
				!$config?.features?.enable_code_interpreter ||
				!($user?.role === 'admin' || $user?.permissions?.features?.code_interpreter)
			)
				throw Error('Code interpreter access is not enabled for this account.');
			let worker = $pyodideWorker;
			if (!worker && $config?.features?.enable_pyodide_file_persistence) {
				worker = createPyodideWorker();
				pyodideWorker.set(worker);
			}
			if (!worker)
				throw Error(
					'No active interpreter session. Open the interpreter Files tab or import a local project folder.'
				);
			const result = await importInterpreterProject(worker, folderName);
			if (chatId === id) {
				importBaseline = new Set(($artifacts ?? []).map(artifactIdentity));
				imported = result;
				selectedContentIdx = Math.max(
					0,
					result.findIndex((item) =>
						/^(?:src\/)?app\/page\.(?:tsx|jsx|ts|js)$/.test(item.filename ?? '')
					)
				);
				closeWebsite();
				importMessage = 'Imported ' + result.length + ' actual interpreter files.';
			}
		} catch (e) {
			if (chatId === id) importMessage = String(e);
		} finally {
			importBusy = false;
		}
	}
	let workbench: HTMLDivElement;
	let floating = false,
		position = { x: 120, y: 80 },
		dragOffset: { x: number; y: number } | null = null;
	function toggleFloating() {
		floating = !floating;
		if (floating) {
			position = {
				x: Math.max(8, Math.min(innerWidth - 340, 120)),
				y: Math.max(8, Math.min(innerHeight - 200, 80))
			};
		}
	}
	function startMove(e: PointerEvent) {
		if (!floating || e.button !== 0) return;
		dragOffset = { x: e.clientX - position.x, y: e.clientY - position.y };
		(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
	}
	function movePanel(e: PointerEvent) {
		if (dragOffset)
			position = {
				x: Math.max(0, Math.min(innerWidth - workbench.offsetWidth, e.clientX - dragOffset.x)),
				y: Math.max(0, Math.min(innerHeight - workbench.offsetHeight, e.clientY - dragOffset.y))
			};
	}
	function endMove() {
		dragOffset = null;
	}
	let editorOpen = false,
		compareOpen = false,
		browseOpen = false,
		tableOpen = false;
	let draft = '',
		draftBase: SourceArtifact | undefined;
	const localDrafts = new Map<string, string>();
	const keyFor = (id: string, index: number, item?: SourceArtifact) =>
		JSON.stringify([id, index, item?.filename, item?.content]);
	let draftKey = '';
	let draftIndex = -1;
	let draftNotice = '';
	let compareIndex = -1;
	let rows: string[][] = [];
	let tableError = '';
	let tableRun = 0;
	$: versions = contents
		.map((item, i) => ({ item, i }))
		.filter(
			({ item, i }) =>
				i !== selectedContentIdx && !!item.filename && item.filename === selectedArtifact?.filename
		);
	$: if (keyFor(chatId, selectedContentIdx, selectedArtifact) !== draftKey) {
		if (draftKey && draftBase && draft !== draftBase.content) localDrafts.set(draftKey, draft);
		draftKey = keyFor(chatId, selectedContentIdx, selectedArtifact);
		draftBase = selectedArtifact;
		draftIndex = selectedContentIdx;
		draft = localDrafts.get(draftKey) ?? selectedArtifact?.content ?? '';
		draftNotice = '';
		compareIndex = -1;
		compareOpen = false;
		tableOpen = false;
		tableRun++;
	}
	function websiteWithDrafts(base: WebsiteProject): WebsiteProject {
		const files = { ...base.files };
		for (const [index, item] of contents.entries()) {
			if (
				!item.filename ||
				!Object.prototype.hasOwnProperty.call(files, item.filename) ||
				base.files[item.filename] !== item.content
			)
				continue;
			const key = keyFor(chatId, index, item);
			const value = key === draftKey ? draft : localDrafts.get(key);
			if (value !== undefined) files[item.filename] = value;
		}
		return { ...base, files };
	}
	function openIssue(file: string) {
		const index = contents.findLastIndex((item) => item.filename === file);
		if (index < 0) return;
		selectFile(index);
		editorOpen = true;
	}
	function repairInstructions() {
		const issues = syntaxIssues
			.map((issue) => issue.file + (issue.line ? ':' + issue.line : '') + ' — ' + issue.message)
			.join('\n');
		let text =
			'Fix the existing artifact, not a new website. Return each complete corrected file as a named Markdown code block (filename=relative/path). Preserve all other existing files and functionality. Do not return only a description or terminal commands.\n' +
			issues +
			(dependencyNotice ? '\n' + dependencyNotice : '');
		if (website) {
			const project = websiteWithDrafts(website);
			const names = [...new Set(syntaxIssues.map((issue) => issue.file))];
			let budget = 32000;
			for (const name of names) {
				const code = project.files[name];
				if (!code || code.length > budget) continue;
				const fence = String.fromCharCode(96).repeat(
					Math.max(3, ...Array.from(code.matchAll(/[`]+/g), (m) => m[0].length + 1))
				);
				text +=
					'\n\nCurrent ' +
					name +
					':\n' +
					fence +
					name.split('.').at(-1) +
					' filename=' +
					name +
					'\n' +
					code +
					'\n' +
					fence;
				budget -= code.length;
			}
		}
		return text;
	}
	async function copyRepairInstructions() {
		await copyToClipboard(repairInstructions());
		toast.success('Repair instructions copied.');
	}
	async function askToRepair() {
		if (!onRepair) return;
		const ok = await onRepair(repairInstructions());
		if (!ok) {
			toast.error('The source conversation is unavailable or read-only.');
			return;
		}
		if (website) {
			livePreview = true;
			lastRequestedRevision = websiteRevision(website);
			refreshNotice =
				'Review and send the repair request in chat. The artifact will refresh when corrected files arrive.';
		}
	}
	function selectFile(index: number) {
		closeWebsite();
		selectedContentIdx = index;
		browseOpen = false;
	}
	function downloadDraft() {
		if (!selectedArtifact) return;
		const url = URL.createObjectURL(new Blob([draft], { type: 'text/plain' }));
		const a = document.createElement('a');
		a.href = url;
		a.download = selectedArtifact.filename?.split('/').pop() || 'draft.txt';
		a.click();
		setTimeout(() => URL.revokeObjectURL(url), 1000);
	}
	async function previewDraft() {
		if (!selectedArtifact || !canPreviewReact(selectedArtifact)) return;
		closeWebsite();
		await runReactPreview(draft);
	}
	async function previewTable() {
		const run = ++tableRun;
		tableOpen = true;
		tableError = '';
		rows = [];
		try {
			if (draft.length > 1000000) throw Error('Table preview supports up to 1 MB of text.');
			const XLSX = await import('xlsx');
			const book = XLSX.read(draft, { type: 'string', raw: true });
			const sheet = book.Sheets[book.SheetNames[0]];
			const parsed = XLSX.utils.sheet_to_json<string[]>(sheet, {
				header: 1,
				raw: false,
				defval: ''
			});
			if (run === tableRun) rows = parsed.slice(0, 200).map((row) => row.slice(0, 30).map(String));
		} catch (error) {
			if (run === tableRun) tableError = String(error);
		}
	}
	let selectedContentIdx = 0;
	let appliedSelection: typeof selection = null;
	let previewDocument = '';
	let previewLoading = false;
	let previewError = '';
	let previewGeneration = 0;
	let websiteDocument = '';
	let websiteLoading = false;
	let websiteError = '';
	let dependencyNotice = '';
	let syntaxIssues: PreviewSyntaxIssue[] = [];
	let validationNotice = '';
	let diagnosticsOpen = false;
	$: if (chatId)
		setArtifactRepairContext(
			chatId,
			[
				...syntaxIssues.map(
					(issue) => issue.file + (issue.line ? ':' + issue.line : '') + ' — ' + issue.message
				),
				dependencyNotice,
				websiteError
			]
				.filter(Boolean)
				.join('\n')
		);
	let websiteGeneration = 0;
	let autoRefresh = true,
		livePreview = false,
		lastRequestedRevision = '',
		autoRefreshTimer: ReturnType<typeof setTimeout> | undefined;
	let refreshNotice = '';
	function scheduleRefresh(revision: string) {
		if (autoRefreshTimer) clearTimeout(autoRefreshTimer);
		lastRequestedRevision = revision;
		refreshNotice = 'Updated source received. Refreshing existing artifact…';
		autoRefreshTimer = setTimeout(() => {
			autoRefreshTimer = undefined;
			if (livePreview && autoRefresh && website && websiteRevision(website) === revision)
				void runWebsite();
		}, 120);
	}
	$: if (
		livePreview &&
		autoRefresh &&
		projectRevision &&
		lastRequestedRevision &&
		projectRevision !== lastRequestedRevision
	)
		scheduleRefresh(projectRevision);
	onDestroy(() => {
		if (autoRefreshTimer) clearTimeout(autoRefreshTimer);
		websiteGeneration++;
	});
	let websiteIframe: HTMLIFrameElement;
	let currentWebsiteRoute = '/';
	function receivePreviewRoute(event: MessageEvent) {
		if (event.source !== websiteIframe?.contentWindow || event.data?.type !== 'zea-artifact-route')
			return;
		const route = event.data.route;
		if (
			typeof route === 'string' &&
			route.length <= 300 &&
			route.startsWith('/') &&
			!route.startsWith('//')
		)
			currentWebsiteRoute = route;
	}
	$: website = collectWebsiteProject(completedArtifacts(contents));
	$: projectRevision = websiteRevision(website);
	$: imageSlots = website ? findWebsiteImageSlots(website) : [];
	let generatingImages = false;
	let assetStatus = '';
	let assetError = '';
	let assetExporting = false;
	const readDataURL = (blob: Blob) =>
		new Promise<string>((resolve, reject) => {
			const reader = new FileReader();
			reader.onload = () => resolve(String(reader.result));
			reader.onerror = () => reject(Error('Could not read generated image.'));
			reader.readAsDataURL(blob);
		});
	const getWebsiteImageFiles = async (project: WebsiteProject, id: string) => {
		if (!id) return [];
		const slots = findWebsiteImageSlots(project);
		if (!slots.length) return [];
		const assets = await listWebsiteAssets(localStorage.token, id);
		const result: { source: string; path: string; blob: Blob }[] = [];
		let bytes = 0;
		for (const slot of slots) {
			const hash = await websiteSlotId(slot.source);
			const asset = assets.find((item) => item.slot === hash);
			if (!asset) continue;
			if (
				typeof asset.size === 'number' &&
				(asset.size > 5_000_000 || bytes + asset.size > 24_000_000)
			)
				continue;
			const blob = await getFileBlobById(localStorage.token, asset.id);
			const ext = websiteAssetExtension(blob.type);
			if (!ext || blob.size > 5_000_000 || bytes + blob.size > 24_000_000) continue;
			bytes += blob.size;
			result.push({ source: slot.source, path: `/zea-assets/${hash}.${ext}`, blob });
		}
		return result;
	};
	const generateImages = async () => {
		if (!website || !chatId || generatingImages) return;
		const project = website,
			id = chatId;
		generatingImages = true;
		assetError = '';
		assetStatus = 'Checking saved images…';
		try {
			const saved = await listWebsiteAssets(localStorage.token, id);
			const existing = new Set(saved.map((item) => item.slot));
			const pending: { hash: string; description: string }[] = [];
			for (const slot of findWebsiteImageSlots(project)) {
				const hash = await websiteSlotId(slot.source);
				if (!existing.has(hash)) pending.push({ hash, description: slot.description });
			}
			const batch = pending.slice(0, Math.min(6, Math.max(0, 12 - saved.length)));
			for (const [index, slot] of batch.entries()) {
				assetStatus = `Generating image ${index + 1} of ${batch.length}…`;
				await generateWebsiteAsset(
					localStorage.token,
					id,
					slot.hash,
					`Create an original professional website image of ${slot.description}. Clean composition, high quality, no text or logos.`
				);
			}
			if (chatId === id) {
				assetStatus = batch.length
					? `${batch.length} generated images saved and placed.`
					: 'Existing images will be reused.';
				await runWebsite();
			}
		} catch (error) {
			assetError = error instanceof Error ? error.message : 'Image generation failed.';
			assetStatus = 'Previously generated images remain saved.';
		} finally {
			generatingImages = false;
		}
	};
	const downloadWebsite = async () => {
		if (!website) return;
		assetExporting = true;
		assetError = '';
		try {
			const { default: JSZip } = await import('jszip');
			const zip = new JSZip();
			const exportProject = websiteWithDrafts(website);
			const assets = await getWebsiteImageFiles(exportProject, chatId);
			const replacements = new Map(assets.map((item) => [item.source, item.path]));
			for (const [filename, code] of Object.entries(
				replaceWebsiteImages(exportProject, replacements).files
			))
				zip.file(filename, code);
			for (const item of assets) zip.file('public' + item.path, item.blob);
			const url = URL.createObjectURL(await zip.generateAsync({ type: 'blob' }));
			const a = document.createElement('a');
			a.href = url;
			a.download = 'zea-website.zip';
			a.click();
			setTimeout(() => URL.revokeObjectURL(url), 1000);
		} catch (error) {
			assetError = error instanceof Error ? error.message : 'Website export failed.';
		} finally {
			assetExporting = false;
		}
	};
	const runWebsite = async () => {
		if (!website) return;
		const generation = ++websiteGeneration;
		livePreview = true;
		lastRequestedRevision = websiteRevision(website);
		websiteLoading = true;
		websiteError = '';
		try {
			const project = websiteWithDrafts(website);
			dependencyNotice = '';
			const report = await getPreviewDependencyReport(project);
			if (generation === websiteGeneration) {
				syntaxIssues = [];
				validationNotice = 'Checking project source...';
			}
			try {
				const issues = await validatePreviewProject(project);
				if (generation === websiteGeneration) {
					syntaxIssues = issues;
					validationNotice = issues.length
						? 'Source issues found. Valid routes can still preview.'
						: 'Source syntax check passed; not a full production build.';
					diagnosticsOpen = issues.length > 0;
				}
			} catch (error) {
				if (generation === websiteGeneration)
					validationNotice = 'Syntax check unavailable: ' + String(error);
			}
			if (generation === websiteGeneration && report.unsupported.length)
				dependencyNotice =
					'These packages are not supported by the browser preview: ' +
					report.unsupported.join(', ') +
					'. The source project can still be exported.';
			let files: Awaited<ReturnType<typeof getWebsiteImageFiles>> = [];
			try {
				files = await getWebsiteImageFiles(project, chatId);
			} catch (error) {
				assetError = error instanceof Error ? error.message : 'Could not load saved images.';
			}
			const images = Object.fromEntries(
				await Promise.all(files.map(async (item) => [item.source, await readDataURL(item.blob)]))
			);
			const html = await createWebsitePreview(project, images, undefined, currentWebsiteRoute);
			if (generation === websiteGeneration) {
				websiteDocument = html;
				if (refreshNotice) refreshNotice = 'Artifact refreshed from latest source.';
			}
		} catch (error) {
			if (generation === websiteGeneration)
				websiteError = error instanceof Error ? error.message : 'Website preview failed.';
		} finally {
			if (generation === websiteGeneration) websiteLoading = false;
		}
	};
	const closeWebsite = () => {
		livePreview = false;
		if (autoRefreshTimer) clearTimeout(autoRefreshTimer);
		autoRefreshTimer = undefined;
		refreshNotice = '';
		websiteGeneration++;
		websiteDocument = '';
		websiteLoading = false;
	};
	let previousArtifact: SourceArtifact | undefined;
	$: selectedArtifact = contents[selectedContentIdx];
	$: if (
		selectedArtifact?.content !== previousArtifact?.content ||
		selectedArtifact?.type !== previousArtifact?.type
	) {
		previousArtifact = selectedArtifact;
		previewGeneration++;
		previewDocument = '';
		previewLoading = false;
		previewError = '';
	}
	const runHtmlPreview = (source: string) => {
		previewGeneration++;
		previewError = '';
		previewDocument = injectCsp(
			source,
			"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'; object-src 'none'; frame-src 'none'"
		);
	};
	const runReactPreview = async (override?: string) => {
		const artifact = selectedArtifact && {
			...selectedArtifact,
			content: override ?? selectedArtifact.content
		};
		if (!artifact || !canPreviewReact(artifact)) return;
		const generation = ++previewGeneration;
		previewLoading = true;
		previewError = '';
		try {
			// A component in a multi-file project must use the same local module
			// resolver as the website preview, including @/ and relative imports.
			const project = collectWebsiteProject(contents, true);
			const entry = artifact.filename;
			let html: string;
			if (project && entry && Object.prototype.hasOwnProperty.call(project.files, entry)) {
				project.files[entry] = artifact.content;
				let files: Awaited<ReturnType<typeof getWebsiteImageFiles>> = [];
				try {
					files = await getWebsiteImageFiles(project, chatId);
				} catch (error) {
					assetError = error instanceof Error ? error.message : 'Could not load saved images.';
				}
				const images = Object.fromEntries(
					await Promise.all(files.map(async (item) => [item.source, await readDataURL(item.blob)]))
				);
				html = await createWebsitePreview(project, images, entry);
			} else {
				html = await createReactPreview(artifact.content);
			}
			if (generation === previewGeneration) previewDocument = html;
		} catch (error) {
			if (generation === previewGeneration)
				previewError = error instanceof Error ? error.message : 'Preview failed.';
		} finally {
			if (generation === previewGeneration) previewLoading = false;
		}
	};

	const updateContents = (next: SourceArtifact[]) => {
		if (next.length === 0) selectedContentIdx = 0;
		else if (next.length > contents.length) {
			const currentFile = contents[selectedContentIdx]?.filename;
			const revised =
				livePreview && currentFile
					? next.findLastIndex((item) => item.filename === currentFile && item.complete !== false)
					: -1;
			const project = collectWebsiteProject(completedArtifacts(next));
			const pageIndex = project
				? next.findLastIndex(
						(item) => item.filename === (project.routes['/'] || Object.values(project.routes)[0])
					)
				: -1;
			selectedContentIdx = revised >= 0 ? revised : pageIndex >= 0 ? pageIndex : next.length - 1;
		} else if (selectedContentIdx > next.length - 1) selectedContentIdx = next.length - 1;
		return next;
	};
	$: contents = updateContents(mergeImportedArtifacts(imported, $artifacts ?? [], importBaseline));
	$: if (selection && selection !== appliedSelection && contents.length > 0) {
		appliedSelection = selection;
		closeWebsite();
		const previewIdx = contents.findIndex(
			(content) => content.type !== 'source' && content.content.includes(selection.code.trim())
		);
		const codeIdx =
			previewIdx !== -1
				? previewIdx
				: contents.findIndex((content) => content.content.trim() === selection.code.trim());
		if (codeIdx !== -1) selectedContentIdx = codeIdx;
	}

	let copied = false;
	let iframeElement: HTMLIFrameElement;

	function navigateContent(direction: 'prev' | 'next') {
		selectedContentIdx =
			direction === 'prev'
				? Math.max(selectedContentIdx - 1, 0)
				: Math.min(selectedContentIdx + 1, contents.length - 1);
	}

	const iframeLoadHandler = () => {
		iframeElement.contentWindow.addEventListener(
			'click',
			function (e) {
				const target = e.target.closest('a');
				if (target && target.href) {
					e.preventDefault();
					const url = new URL(target.href, iframeElement.baseURI);
					if (url.origin === window.location.origin) {
						iframeElement.contentWindow.history.pushState(
							null,
							'',
							url.pathname + url.search + url.hash
						);
					} else {
						console.info('External navigation blocked:', url.href);
					}
				}
			},
			true
		);

		// Cancel drag when hovering over iframe
		iframeElement.contentWindow.addEventListener('mouseenter', function (e) {
			e.preventDefault();
			iframeElement.contentWindow.addEventListener('dragstart', (event) => {
				event.preventDefault();
			});
		});
	};

	const showFullScreen = () => {
		if (iframeElement.requestFullscreen) {
			iframeElement.requestFullscreen();
		} else if (iframeElement.webkitRequestFullscreen) {
			iframeElement.webkitRequestFullscreen();
		} else if (iframeElement.msRequestFullscreen) {
			iframeElement.msRequestFullscreen();
		}
	};

	const downloadArtifact = () => {
		const artifact = contents[selectedContentIdx];
		const blob = new Blob([artifact.content], {
			type:
				artifact.type === 'source'
					? 'text/plain'
					: artifact.type === 'svg'
						? 'image/svg+xml'
						: 'text/html'
		});
		const url = URL.createObjectURL(blob);
		const a = document.createElement('a');
		a.href = url;
		a.download =
			artifact.filename?.split('/').pop() ||
			`artifact-${chatId}-${selectedContentIdx}.${artifact.type === 'svg' ? 'svg' : 'html'}`;
		document.body.appendChild(a);
		a.click();
		document.body.removeChild(a);
		URL.revokeObjectURL(url);
	};

	let exporting = false;
	const downloadSources = async () => {
		if (!contents.some(isSourceFileArtifact)) {
			toast.error('No actual source files were returned. Regenerate using Source mode.');
			return;
		}
		exporting = true;
		try {
			const { default: JSZip } = await import('jszip');
			const zip = new JSZip();
			const used = new Set<string>();
			for (const [i, artifact] of contents.entries()) {
				if (!isSourceFileArtifact(artifact)) continue;
				let name = artifact.filename || `source-${i + 1}.txt`;
				while (used.has(name.toLowerCase())) name = `version-${i + 1}/${name}`;
				used.add(name.toLowerCase());
				zip.file(name, artifact.content);
			}
			const url = URL.createObjectURL(await zip.generateAsync({ type: 'blob' }));
			const a = document.createElement('a');
			a.href = url;
			a.download = 'zea-source-project.zip';
			a.click();
			setTimeout(() => URL.revokeObjectURL(url), 1000);
		} catch {
			toast.error('Unable to export source files.');
		} finally {
			exporting = false;
		}
	};
</script>

<svelte:window on:message={receivePreviewRoute} />
<div
	class="zea-artifact-surface w-full h-full relative flex flex-col"
	bind:this={workbench}
	class:floating
	style:left={floating ? position.x + 'px' : undefined}
	style:top={floating ? position.y + 'px' : undefined}
>
	<div class="zea-artifact-header">
		<span><i></i> ARTIFACT WORKBENCH</span><span
			data-zea-artifact-busy={websiteLoading ||
				previewLoading ||
				generatingImages ||
				assetExporting ||
				exporting}
			>{websiteLoading
				? 'COMPILING WEBSITE'
				: previewLoading
					? 'PREPARING PREVIEW'
					: generatingImages
						? 'GENERATING ASSETS'
						: assetExporting || exporting
							? 'PACKAGING FILES'
							: website
								? 'WEBSITE PROJECT'
								: 'SOURCE / PREVIEW'}</span
		>
	</div>
	{#if contents.length > 0 && !contents.some(isSourceFileArtifact) && !website}<div
			class="project-import"
			role="status"
		>
			No project source files returned in this view. Terminal commands are not a website. Use Source
			mode or import actual project files.
		</div>{/if}
	<div class="workbench-tools">
		<button aria-expanded={importOpen} on:click={() => (importOpen = !importOpen)}
			>Import project</button
		>{#if floating}<button
				aria-label="Move floating workbench"
				on:pointerdown={startMove}
				on:pointermove={movePanel}
				on:pointerup={endMove}
				on:pointercancel={endMove}
				on:keydown={(e) => {
					if (e.key.startsWith('Arrow')) {
						e.preventDefault();
						position = {
							x: Math.max(
								0,
								Math.min(
									innerWidth - workbench.offsetWidth,
									position.x + (e.key === 'ArrowRight' ? 20 : e.key === 'ArrowLeft' ? -20 : 0)
								)
							),
							y: Math.max(
								0,
								Math.min(
									innerHeight - workbench.offsetHeight,
									position.y + (e.key === 'ArrowDown' ? 20 : e.key === 'ArrowUp' ? -20 : 0)
								)
							)
						};
					}
				}}>Drag panel</button
			>{/if}<button on:click={toggleFloating}>{floating ? 'Dock panel' : 'Float panel'}</button>
		<button aria-expanded={browseOpen} on:click={() => (browseOpen = !browseOpen)}
			>Files ({contents.length})</button
		>
		<button
			aria-pressed={editorOpen}
			disabled={!selectedArtifact || selectedArtifact.type !== 'source'}
			on:click={() => (editorOpen = !editorOpen)}>Source editor</button
		>
		<button
			disabled={!versions.length}
			aria-pressed={compareOpen}
			on:click={() => {
				compareOpen = !compareOpen;
				compareIndex = versions.at(-1)?.i ?? -1;
				editorOpen = true;
			}}>Compare versions</button
		>
		{#if selectedArtifact?.language === 'csv' || selectedArtifact?.language === 'tsv'}<button
				on:click={previewTable}>Table preview</button
			>{/if}
		<button
			on:click={() =>
				document.fullscreenElement === workbench
					? document.exitFullscreen()
					: workbench.requestFullscreen()}>Expand / dock</button
		>
	</div>
	{#if importOpen}<section class="project-import">
			<strong>Import actual project files</strong>
			<p>
				Choose a local project folder or enter one folder directly under the existing interpreter's
				/mnt/uploads. Files are read into this workbench, never executed on the Zea server.
			</p>
			<div>
				<input
					type="file"
					webkitdirectory
					multiple
					bind:this={folderInput}
					aria-label="Choose local project folder"
					on:change={() => importFolder(folderInput.files)}
					disabled={importBusy}
				/><input
					bind:value={folderName}
					placeholder="/mnt/uploads/bakery-nextjs"
					aria-label="Interpreter project folder"
				/><button disabled={importBusy || !folderName.trim()} on:click={importSandbox}
					>{importBusy ? 'Reading…' : 'Import interpreter folder'}</button
				>{#if imported.length}<button
						on:click={() => {
							imported = [];
							closeWebsite();
							importMessage = 'Imported view cleared; original files are unchanged.';
						}}>Clear imported view</button
					>{/if}
			</div>
			{#if importMessage}<p role="status">{importMessage}</p>{/if}
		</section>{/if}
	{#if imported.length}<div class="project-import" role="status">
			Viewing {imported.length} imported source files. Download the ZIP to retain a copy. Original chat
			is unchanged.
		</div>{/if}{#if browseOpen}<div class="file-browser">
			{#each contents as item, i}<button
					class:active-file={selectedContentIdx === i}
					on:click={() => selectFile(i)}
					>{item.filename || item.type} <small>#{i + 1}</small></button
				>{/each}
		</div>{/if}
	<div class="workbench-body">
		{#if editorOpen && selectedArtifact?.type === 'source'}
			<section class="draft-panel">
				<header>
					<strong>{selectedArtifact.filename || 'Source draft'}</strong><small
						>Local draft · Run website applies the edits; original chat unchanged</small
					>
				</header>
				<div class="draft-actions">
					<button
						on:click={() => {
							draft = selectedArtifact.content;
							localDrafts.delete(draftKey);
							draftNotice = 'Original restored';
						}}>Reset draft</button
					><button on:click={downloadDraft}>Download draft</button
					>{#if selectedArtifact?.language === 'html'}<button
							on:click={() => {
								closeWebsite();
								runHtmlPreview(draft);
							}}>Preview HTML draft</button
						>{:else if canPreviewReact(selectedArtifact)}<button
							on:click={previewDraft}
							disabled={previewLoading}>Preview draft</button
						>{/if}
				</div>
				<textarea aria-label="Local source draft" bind:value={draft} spellcheck="false"></textarea>
				{#if draftNotice}<small>{draftNotice}</small>{/if}
				{#if compareOpen}<div class="compare-panel">
						<label
							>Compare against <select bind:value={compareIndex}
								>{#each versions as version}<option value={version.i}
										>Revision {version.i + 1}</option
									>{/each}</select
							></label
						>
						<pre>{contents[compareIndex]?.content ?? ''}</pre>
					</div>{/if}
			</section>
		{/if}
		<div class="w-full min-h-0 flex flex-col flex-1 relative">
			{#if website}
				<div
					class="shrink-0 flex items-center flex-wrap gap-2 border-b border-base-200 dark:border-base-700 px-3 py-2"
				>
					<label class="flex items-center gap-1 text-xs"
						><input type="checkbox" bind:checked={autoRefresh} /> Auto-update from chat</label
					>{#if refreshNotice}<p role="status" class="w-full text-xs text-base-500">
							{refreshNotice}
						</p>{/if}<span class="text-xs font-semibold"
						>Client website preview · {Object.keys(website.routes).length} pages · {Object.keys(
							website.files
						).length} files</span
					>
					<button
						class="rounded-lg bg-base-900 text-white dark:bg-base-100 dark:text-base-900 px-3 py-1.5 text-xs"
						on:click={runWebsite}
						disabled={websiteLoading}
						>{websiteLoading
							? 'Preparing website…'
							: websiteDocument
								? 'Restart website'
								: 'Run website'}</button
					>
					{#if imageSlots.length}
						<button
							class="rounded-lg border border-base-300 dark:border-base-700 px-3 py-1.5 text-xs"
							on:click={generateImages}
							disabled={generatingImages ||
								websiteLoading ||
								!chatId ||
								!$config?.features?.enable_image_generation}
							>{generatingImages
								? 'Generating images…'
								: `Generate images (${imageSlots.length})`}</button
						>
						{#if !$config?.features?.enable_image_generation}<span class="text-xs text-base-500"
								>Enable image generation in Admin Settings → Images.</span
							>{/if}
					{/if}
					<button
						class="rounded-lg border border-base-300 dark:border-base-700 px-3 py-1.5 text-xs"
						on:click={downloadWebsite}
						disabled={assetExporting}
						>{assetExporting ? 'Exporting…' : 'Download website ZIP'}</button
					>
					{#if assetStatus}<p class="w-full text-xs text-base-500">{assetStatus}</p>{/if}
					{#if assetError}<p class="w-full text-xs text-red-500">{assetError}</p>{/if}
					<p class="w-full text-xs text-base-500">
						Browser preview only. A production framework build has not been run. If a preview fails,
						inspect the module error and edit the source or export the project.
					</p>
					{#if website.warnings?.length}
						<div class="w-full text-xs text-base-500">{website.warnings.join(' ')}</div>
					{/if}
					{#if websiteDocument}
						<button
							class="rounded-lg px-3 py-1.5 border border-base-300 dark:border-base-700 text-xs"
							on:click={closeWebsite}>View files</button
						>
						<button
							class="rounded-lg px-3 py-1.5 border border-base-300 dark:border-base-700 text-xs"
							on:click={() => websiteIframe?.requestFullscreen()}>Full screen</button
						>
					{/if}
					{#if validationNotice}<div class="w-full text-xs text-base-500">
							<button class="underline" on:click={() => (diagnosticsOpen = !diagnosticsOpen)}
								>{syntaxIssues.length
									? syntaxIssues.length + ' source issues'
									: 'Validation'}</button
							>
							· {validationNotice}
						</div>{/if}
					{#if diagnosticsOpen && syntaxIssues.length}<div
							class="w-full max-h-36 overflow-auto border rounded-md p-2 text-xs"
						>
							{#if onRepair}<button
									class="rounded px-2 py-1 border border-base-400 mr-2 mb-1"
									on:click={askToRepair}>Ask AI to fix</button
								>{/if}<button class="underline" on:click={copyRepairInstructions}
								>Copy repair instructions</button
							>{#each syntaxIssues as issue}<button
									type="button"
									class="text-left block w-full text-red-500 py-1"
									on:click={() => openIssue(issue.file)}
									>{issue.file}{issue.line ? ':' + issue.line : ''} — {issue.message}</button
								>{/each}
						</div>{/if}
					{#if dependencyNotice}<p
							class="w-full text-xs text-amber-600 dark:text-amber-300"
							role="status"
						>
							{dependencyNotice}
							{#if onRepair}<button class="underline" on:click={askToRepair}>Ask AI to fix</button
								>{/if}
						</p>{/if}{#if websiteError}<p class="w-full text-xs text-red-500">
							{websiteError}
						</p>{/if}
				</div>
			{/if}
			{#if websiteDocument}
				<iframe
					bind:this={websiteIframe}
					title="Isolated website preview"
					srcdoc={websiteDocument}
					sandbox="allow-scripts"
					referrerpolicy="no-referrer"
					class="flex-1 w-full min-h-0 border-0"
				></iframe>
			{:else}
				{#if contents.length > 0}
					<div
						class="pointer-events-auto z-20 shrink-0 flex items-center justify-between gap-2 px-2 pb-1.5"
					>
						<div class="flex min-w-0 items-center gap-0.5" dir="ltr">
							<button
								aria-label={$i18n.t('Previous version')}
								class="flex h-5 w-5 shrink-0 items-center justify-center rounded text-base-400 transition-colors duration-100 hover:text-base-600 disabled:text-base-200 dark:text-base-500 dark:hover:text-base-300 dark:disabled:text-base-700"
								on:click={() => navigateContent('prev')}
								disabled={selectedContentIdx === 0}
								><Icon name="chevron-left" size={11} strokeWidth={1.5} /></button
							>
							<span class="truncate text-xs text-base-500 dark:text-base-400">
								{$i18n.t('Version {{selectedVersion}} of {{totalVersions}}', {
									selectedVersion: selectedContentIdx + 1,
									totalVersions: contents.length
								})}
							</span>
							<button
								aria-label={$i18n.t('Next version')}
								class="flex h-5 w-5 shrink-0 items-center justify-center rounded text-base-400 transition-colors duration-100 hover:text-base-600 disabled:text-base-200 dark:text-base-500 dark:hover:text-base-300 dark:disabled:text-base-700"
								on:click={() => navigateContent('next')}
								disabled={selectedContentIdx === contents.length - 1}
								><Icon name="chevron-right" size={11} strokeWidth={1.5} /></button
							>
						</div>
						<div class="flex shrink-0 items-center gap-0.5">
							{#if contents.some(isSourceFileArtifact)}
								<button
									class="rounded px-2 py-1 text-xs hover:bg-base-100 dark:hover:bg-base-800"
									on:click={downloadSources}
									disabled={exporting}>Download source ZIP</button
								>
							{/if}
							<Tooltip content={copied ? $i18n.t('Copied') : $i18n.t('Copy')}>
								<button
									aria-label={copied ? $i18n.t('Copied') : $i18n.t('Copy')}
									class="flex h-5 w-5 items-center justify-center rounded text-base-400 transition-colors duration-100 hover:text-base-600 dark:text-base-500 dark:hover:text-base-300"
									on:click={() => {
										copyToClipboard(contents[selectedContentIdx].content);
										copied = true;
										setTimeout(() => {
											copied = false;
										}, 2000);
									}}><Icon name={copied ? 'check' : 'copy'} size={11} strokeWidth={1.4} /></button
								>
							</Tooltip>
							<Tooltip content={$i18n.t('Download')}>
								<button
									aria-label={$i18n.t('Download')}
									class="flex h-5 w-5 items-center justify-center rounded text-base-400 transition-colors duration-100 hover:text-base-600 dark:text-base-500 dark:hover:text-base-300"
									on:click={downloadArtifact}
									><Icon name="download" size={11} strokeWidth={1.4} /></button
								>
							</Tooltip>
							{#if contents[selectedContentIdx].type === 'iframe'}
								<Tooltip content={$i18n.t('Open in full screen')}>
									<button
										aria-label={$i18n.t('Open in full screen')}
										class="flex h-5 w-5 items-center justify-center rounded text-base-400 transition-colors duration-100 hover:text-base-600 dark:text-base-500 dark:hover:text-base-300"
										on:click={showFullScreen}
										><Icon name="expand" size={11} strokeWidth={1.4} /></button
									>
								</Tooltip>
							{/if}
						</div>
					</div>
				{/if}

				{#if overlay}
					<div class=" absolute top-0 left-0 right-0 bottom-0 z-10"></div>
				{/if}

				<div class="flex-1 w-full min-h-0 bg-base-0 dark:bg-base-850">
					<div class=" h-full flex flex-col">
						{#if contents.length > 0}
							<div class="max-w-full w-full h-full">
								{#if contents[selectedContentIdx].type === 'iframe'}
									<iframe
										bind:this={iframeElement}
										title={$i18n.t('Content')}
										srcdoc={injectCsp(
											contents[selectedContentIdx].content,
											$config?.ui?.iframe_csp ?? ''
										)}
										class="w-full border-0 h-full rounded-none"
										sandbox="{($settings?.iframeSandboxAllowScripts ?? true)
											? 'allow-scripts'
											: ''}{($settings?.iframeSandboxAllowDownloads ?? true)
											? ' allow-downloads'
											: ''}{($settings?.iframeSandboxAllowForms ?? true)
											? ' allow-forms'
											: ''}{($settings?.iframeSandboxAllowSameOrigin ?? false)
											? ' allow-same-origin'
											: ''}"
										on:load={iframeLoadHandler}
									></iframe>
								{:else if contents[selectedContentIdx].type === 'source'}
									<div class="flex h-full min-h-0 flex-col">
										<div class="border-b border-base-200 dark:border-base-700 p-3 text-xs">
											<div class="font-semibold">
												{contents[selectedContentIdx].filename} · {contents[selectedContentIdx]
													.language}
											</div>
											{#if selectedArtifact?.language === 'html'}<p class="mt-1 text-base-500">
													Isolated HTML preview; external resources are disabled.
												</p>
												<div class="mt-2 flex gap-2">
													<button
														class="rounded-lg px-3 py-1.5 border border-base-300"
														on:click={() => runHtmlPreview(selectedArtifact.content)}
														>Run HTML preview</button
													>{#if previewDocument}<button
															class="rounded-lg px-3 py-1.5 border border-base-300"
															on:click={() => {
																previewDocument = '';
																previewGeneration++;
															}}>View source</button
														>{/if}
												</div>{:else if canPreviewReact(selectedArtifact)}
												<p class="mt-1 text-base-500">
													Isolated client-component preview. External resources and server-side
													Next.js features are unavailable.
												</p>
												<div class="mt-2 flex gap-2">
													<button
														class="rounded-lg px-3 py-1.5 bg-base-900 text-white dark:bg-base-100 dark:text-base-900"
														disabled={previewLoading}
														on:click={() => runReactPreview()}
														>{previewLoading ? 'Preparing preview…' : 'Run preview'}</button
													>
													{#if previewDocument}
														<button
															class="rounded-lg px-3 py-1.5 border border-base-300 dark:border-base-700"
															on:click={() => {
																previewDocument = '';
																previewGeneration++;
															}}>View source</button
														>
													{/if}
												</div>
											{:else}
												<p class="mt-1 text-base-500">
													Source artifact available: edit, copy, or download this file. Executable
													preview requires a compatible runtime; arbitrary server-side code is not
													run by the workbench.
												</p>
											{/if}
											{#if previewError}<p class="mt-2 text-red-500">{previewError}</p>{/if}
										</div>
										{#if previewDocument}
											<iframe
												title="Isolated React preview"
												srcdoc={previewDocument}
												sandbox="allow-scripts"
												referrerpolicy="no-referrer"
												class="flex-1 w-full min-h-0 border-0"
											></iframe>
										{:else}
											<pre class="flex-1 overflow-auto p-4 text-xs leading-relaxed"><code
													>{contents[selectedContentIdx].content}</code
												></pre>
										{/if}
									</div>
								{:else if contents[selectedContentIdx].type === 'svg'}
									<SvgPanZoom
										className=" w-full h-full max-h-full overflow-hidden"
										svg={contents[selectedContentIdx].content}
									/>
								{/if}
							</div>
						{:else}
							<div
								class="m-auto p-6 text-center font-normal text-xs text-base-900 dark:text-base-0"
							>
								No complete code artifacts found. Use Import project to read actual files, or ask
								the model to return complete named code blocks.
							</div>
						{/if}
					</div>
				</div>
			{/if}
		</div>
		{#if tableOpen}<section class="table-panel">
				<header>
					Spreadsheet text preview (first 200 rows / 30 columns) <button
						on:click={() => {
							tableOpen = false;
							tableRun++;
						}}>Close</button
					>
				</header>
				{#if tableError}<p>{tableError}</p>{:else}<div class="table-scroll">
						<table>
							<tbody
								>{#each rows as row}<tr
										>{#each row as cell}<td>{cell}</td>{/each}</tr
									>{/each}</tbody
							>
						</table>
					</div>{/if}
			</section>{/if}
	</div>
</div>

<style>
	.workbench-tools,
	.draft-actions {
		display: flex;
		flex-wrap: wrap;
		gap: 5px;
		padding: 8px;
		background: var(--zea-chrome);
		border-bottom: 1px solid var(--zea-line);
	}
	.workbench-tools button,
	.draft-actions button,
	.file-browser button,
	.table-panel button {
		border: 1px solid var(--zea-line);
		border-radius: 5px;
		padding: 5px 8px;
		font-size: 11px;
		color: var(--zea-accent);
		background: var(--zea-panel);
	}
	button:disabled {
		opacity: 0.45;
	}
	button[aria-pressed='true'],
	.active-file {
		border-color: var(--zea-accent) !important;
		background: var(--zea-glow) !important;
	}
	.file-browser {
		display: flex;
		max-height: 140px;
		overflow: auto;
		flex-wrap: wrap;
		gap: 5px;
		padding: 8px;
		background: var(--zea-panel);
	}
	.file-browser small {
		opacity: 0.7;
	}
	.workbench-body {
		display: flex;
		flex: 1;
		min-height: 0;
		min-width: 0;
		overflow: hidden;
	}
	.draft-panel {
		width: 40%;
		min-width: 180px;
		max-width: 65%;
		resize: horizontal;
		overflow: auto;
		display: flex;
		flex-direction: column;
		border-right: 1px solid var(--zea-line);
		background: var(--zea-panel);
		color: var(--app-fg);
	}
	.draft-panel header,
	.table-panel header {
		padding: 10px;
		display: flex;
		gap: 4px;
		flex-direction: column;
		font-size: 12px;
		border-bottom: 1px solid var(--zea-line);
	}
	.draft-panel small {
		font-size: 10px;
		color: var(--zea-accent);
	}
	textarea,
	.compare-panel pre {
		font:
			12px/1.6 ui-monospace,
			monospace;
		background: var(--app-bg);
		color: var(--app-fg);
		padding: 12px;
		min-height: 100px;
		flex: 1;
		resize: none;
		border: 0;
		white-space: pre;
		overflow: auto;
	}
	.compare-panel {
		flex: 1;
		min-height: 130px;
		display: flex;
		flex-direction: column;
		overflow: hidden;
		border-top: 1px solid var(--zea-line);
	}
	.compare-panel label {
		font-size: 11px;
		padding: 8px;
	}
	.compare-panel select {
		background: var(--zea-chrome);
		color: var(--app-fg);
	}
	.table-panel {
		width: 50%;
		min-width: 180px;
		display: flex;
		flex-direction: column;
		background: var(--zea-panel);
		color: var(--app-fg);
		border-left: 1px solid var(--zea-line);
	}
	.table-scroll {
		overflow: auto;
		flex: 1;
	}
	td {
		padding: 7px;
		border: 1px solid var(--zea-line);
		font-size: 12px;
		white-space: nowrap;
	}
	.zea-artifact-surface:fullscreen {
		background: var(--app-bg);
	}
	@media (max-width: 650px) {
		.workbench-body {
			flex-direction: column;
		}
		.draft-panel,
		.table-panel {
			width: 100%;
			max-width: 100%;
			height: 42%;
			resize: vertical;
			flex-shrink: 0;
		}
	}
	.zea-artifact-surface.floating {
		position: fixed !important;
		z-index: 75;
		width: min(900px, 90vw);
		height: min(680px, 82dvh);
		min-width: 300px;
		min-height: 200px;
		max-width: 100vw;
		max-height: 100dvh;
		resize: both;
		overflow: hidden;
		border: 1px solid var(--zea-accent);
		border-radius: 12px;
		box-shadow: 0 20px 60px #0009;
		background: var(--zea-panel);
	}
	.floating button[aria-label='Move floating workbench'] {
		cursor: move;
		touch-action: none;
	}
	@media (max-width: 650px) {
		.zea-artifact-surface.floating {
			width: calc(100vw - 16px);
			min-width: 0;
			left: 8px !important;
			top: 8px !important;
			height: calc(100dvh - 16px);
		}
	}
	.project-import {
		padding: 12px;
		border-bottom: 1px solid var(--zea-line);
		background: var(--zea-panel);
		color: var(--app-fg);
		font-size: 12px;
	}
	.project-import p {
		margin: 6px 0;
	}
	.project-import div {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
	}
	.project-import input,
	.project-import button {
		max-width: 100%;
		padding: 6px;
		border: 1px solid var(--zea-line);
		border-radius: 5px;
		background: var(--zea-chrome);
		color: var(--app-fg);
	}
</style>
