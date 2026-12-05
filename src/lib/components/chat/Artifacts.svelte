<script lang="ts">
	import { toast } from 'svelte-sonner';
	import { getContext } from 'svelte';
	import type { Readable } from 'svelte/store';
	const i18n: any = getContext('i18n');

	import { config, settings } from '$lib/stores';
	import { copyToClipboard } from '$lib/utils';
	import { injectCsp } from '$lib/utils/csp';
	import type { SourceArtifact } from '$lib/utils/sourceArtifacts';
	import { canPreviewReact, createReactPreview, createWebsitePreview } from '$lib/utils/reactArtifactPreview';
	import { collectWebsiteProject } from '$lib/utils/websiteProject';
	import type { WebsiteProject } from '$lib/utils/websiteProject';
	import { findWebsiteImageSlots, websiteSlotId, websiteAssetExtension, replaceWebsiteImages } from '$lib/utils/websiteImages';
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

	let contents: SourceArtifact[] = [];
	let selectedContentIdx = 0;
	let appliedSelection: typeof selection = null;
	let previewDocument = '';
	let previewLoading = false;
	let previewError = '';
	let previewGeneration = 0;
	let websiteDocument = '';
	let websiteLoading = false;
	let websiteError = '';
	let websiteGeneration = 0;
	let websiteIframe: HTMLIFrameElement;
	$: website = collectWebsiteProject(contents);
	$: imageSlots = website ? findWebsiteImageSlots(website) : [];
	let generatingImages = false;
	let assetStatus = '';
	let assetError = '';
	let assetExporting = false;
	const readDataURL = (blob: Blob) => new Promise<string>((resolve, reject) => {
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
			const asset = assets.find(item => item.slot === hash);
			if (!asset) continue;
			if (typeof asset.size === 'number' && (asset.size > 5_000_000 || bytes + asset.size > 24_000_000)) continue;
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
		const project = website, id = chatId;
		generatingImages = true;
		assetError = '';
		assetStatus = 'Checking saved images…';
		try {
			const saved = await listWebsiteAssets(localStorage.token, id);
			const existing = new Set(saved.map(item => item.slot));
			const pending: { hash: string; description: string }[] = [];
			for (const slot of findWebsiteImageSlots(project)) {
				const hash = await websiteSlotId(slot.source);
				if (!existing.has(hash)) pending.push({ hash, description: slot.description });
			}
			const batch = pending.slice(0, Math.min(6, Math.max(0, 12 - saved.length)));
			for (const [index, slot] of batch.entries()) {
				assetStatus = `Generating image ${index + 1} of ${batch.length}…`;
				await generateWebsiteAsset(localStorage.token, id, slot.hash,
					`Create an original professional website image of ${slot.description}. Clean composition, high quality, no text or logos.`);
			}
			if (chatId === id) {
				assetStatus = batch.length ? `${batch.length} generated images saved and placed.` : 'Existing images will be reused.';
				await runWebsite();
			}
		} catch (error) {
			assetError = error instanceof Error ? error.message : 'Image generation failed.';
			assetStatus = 'Previously generated images remain saved.';
		} finally { generatingImages = false; }
	};
	const downloadWebsite = async () => {
		if (!website) return;
		assetExporting = true;
		assetError = '';
		try {
			const { default: JSZip } = await import('jszip');
			const zip = new JSZip();
			const assets = await getWebsiteImageFiles(website, chatId);
			const replacements = new Map(assets.map(item => [item.source, item.path]));
			for (const [filename, code] of Object.entries(replaceWebsiteImages(website, replacements).files)) zip.file(filename, code);
			for (const item of assets) zip.file('public' + item.path, item.blob);
			const url = URL.createObjectURL(await zip.generateAsync({ type: 'blob' }));
			const a = document.createElement('a');
			a.href = url; a.download = 'zea-website.zip'; a.click();
			setTimeout(() => URL.revokeObjectURL(url), 1000);
		} catch (error) { assetError = error instanceof Error ? error.message : 'Website export failed.'; }
		finally { assetExporting = false; }
	};
	const runWebsite = async () => {
		if (!website) return;
		const generation = ++websiteGeneration;
		websiteLoading = true;
		websiteError = '';
		try {
			const project = website;
			let files: Awaited<ReturnType<typeof getWebsiteImageFiles>> = [];
			try { files = await getWebsiteImageFiles(project, chatId); }
			catch (error) { assetError = error instanceof Error ? error.message : 'Could not load saved images.'; }
			const images = Object.fromEntries(await Promise.all(files.map(async item => [item.source, await readDataURL(item.blob)])));
			const html = await createWebsitePreview(project, images);
			if (generation === websiteGeneration) websiteDocument = html;
		} catch (error) {
			if (generation === websiteGeneration) websiteError = error instanceof Error ? error.message : 'Website preview failed.';
		} finally {
			if (generation === websiteGeneration) websiteLoading = false;
		}
	};
	const closeWebsite = () => {
		websiteGeneration++;
		websiteDocument = '';
		websiteLoading = false;
	};
	let previousArtifact: SourceArtifact | undefined;
	$: selectedArtifact = contents[selectedContentIdx];
	$: if (selectedArtifact?.content !== previousArtifact?.content || selectedArtifact?.type !== previousArtifact?.type) {
		previousArtifact = selectedArtifact;
		previewGeneration++;
		previewDocument = '';
		previewLoading = false;
		previewError = '';
	}
	const runReactPreview = async () => {
		const artifact = selectedArtifact;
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
				try { files = await getWebsiteImageFiles(project, chatId); }
				catch (error) { assetError = error instanceof Error ? error.message : 'Could not load saved images.'; }
				const images = Object.fromEntries(await Promise.all(files.map(async item => [item.source, await readDataURL(item.blob)])));
				html = await createWebsitePreview(project, images, entry);
			} else {
				html = await createReactPreview(artifact.content);
			}
			if (generation === previewGeneration) previewDocument = html;
		} catch (error) {
			if (generation === previewGeneration) previewError = error instanceof Error ? error.message : 'Preview failed.';
		} finally {
			if (generation === previewGeneration) previewLoading = false;
		}
	};

	const updateContents = (next: SourceArtifact[]) => {
		if (next.length === 0) selectedContentIdx = 0;
		else if (next.length > contents.length) {
			const project = collectWebsiteProject(next);
			const pageIndex = project ? next.findLastIndex(item => item.filename === (project.routes['/'] || Object.values(project.routes)[0])) : -1;
			selectedContentIdx = pageIndex >= 0 ? pageIndex : next.length - 1;
		}
		else if (selectedContentIdx > next.length - 1) selectedContentIdx = next.length - 1;
		return next;
	};
	$: contents = updateContents($artifacts ?? []);
	$: if (selection && selection !== appliedSelection && contents.length > 0) {
		appliedSelection = selection;
		closeWebsite();
		const previewIdx = contents.findIndex((content) => content.type !== 'source' && content.content.includes(selection.code.trim()));
		const codeIdx = previewIdx !== -1 ? previewIdx : contents.findIndex((content) => content.content.trim() === selection.code.trim());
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
		const blob = new Blob([artifact.content], { type: artifact.type === 'source' ? 'text/plain' : artifact.type === 'svg' ? 'image/svg+xml' : 'text/html' });
		const url = URL.createObjectURL(blob);
		const a = document.createElement('a');
		a.href = url;
		a.download = artifact.filename?.split('/').pop() || `artifact-${chatId}-${selectedContentIdx}.${artifact.type === 'svg' ? 'svg' : 'html'}`;
		document.body.appendChild(a);
		a.click();
		document.body.removeChild(a);
		URL.revokeObjectURL(url);
	};

	let exporting = false;
	const downloadSources = async () => {
		exporting = true;
		try {
			const { default: JSZip } = await import('jszip');
			const zip = new JSZip();
			const used = new Set<string>();
			for (const [i, artifact] of contents.entries()) {
				if (artifact.type !== 'source') continue;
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

<div class="w-full h-full relative flex flex-col">
	<div class="w-full min-h-0 flex flex-col flex-1 relative">
		{#if website}
			<div class="shrink-0 flex items-center flex-wrap gap-2 border-b border-base-200 dark:border-base-700 px-3 py-2">
				<span class="text-xs font-semibold">Website project · {Object.keys(website.routes).length} pages</span>
				<button class="rounded-lg bg-base-900 text-white dark:bg-base-100 dark:text-base-900 px-3 py-1.5 text-xs" on:click={runWebsite} disabled={websiteLoading}>{websiteLoading ? 'Preparing website…' : websiteDocument ? 'Restart website' : 'Run website'}</button>
				{#if imageSlots.length}
					<button class="rounded-lg border border-base-300 dark:border-base-700 px-3 py-1.5 text-xs" on:click={generateImages} disabled={generatingImages || websiteLoading || !chatId || !$config?.features?.enable_image_generation}>{generatingImages ? 'Generating images…' : `Generate images (${imageSlots.length})`}</button>
					{#if !$config?.features?.enable_image_generation}<span class="text-xs text-base-500">Enable image generation in Admin Settings → Images.</span>{/if}
				{/if}
				<button class="rounded-lg border border-base-300 dark:border-base-700 px-3 py-1.5 text-xs" on:click={downloadWebsite} disabled={assetExporting}>{assetExporting ? 'Exporting…' : 'Download website ZIP'}</button>
				{#if assetStatus}<p class="w-full text-xs text-base-500">{assetStatus}</p>{/if}
				{#if assetError}<p class="w-full text-xs text-red-500">{assetError}</p>{/if}
				{#if website.warnings?.length}
					<div class="w-full text-xs text-base-500">{website.warnings.join(' ')}</div>
				{/if}
				{#if websiteDocument}
					<button class="rounded-lg px-3 py-1.5 border border-base-300 dark:border-base-700 text-xs" on:click={closeWebsite}>View files</button>
					<button class="rounded-lg px-3 py-1.5 border border-base-300 dark:border-base-700 text-xs" on:click={() => websiteIframe?.requestFullscreen()}>Full screen</button>
				{/if}
				{#if websiteError}<p class="w-full text-xs text-red-500">{websiteError}</p>{/if}
			</div>
		{/if}
		{#if websiteDocument}
			<iframe bind:this={websiteIframe} title="Isolated website preview" srcdoc={websiteDocument} sandbox="allow-scripts" referrerpolicy="no-referrer" class="flex-1 w-full min-h-0 border-0"></iframe>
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
				{#if contents.some((item) => item.type === 'source')}
					<button class="rounded px-2 py-1 text-xs hover:bg-base-100 dark:hover:bg-base-800" on:click={downloadSources} disabled={exporting}>Download source ZIP</button>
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
								on:click={showFullScreen}><Icon name="expand" size={11} strokeWidth={1.4} /></button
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
									<div class="font-semibold">{contents[selectedContentIdx].filename} · {contents[selectedContentIdx].language}</div>
									{#if canPreviewReact(selectedArtifact)}
										<p class="mt-1 text-base-500">Isolated client-component preview. External resources and server-side Next.js features are unavailable.</p>
										<div class="mt-2 flex gap-2">
											<button class="rounded-lg px-3 py-1.5 bg-base-900 text-white dark:bg-base-100 dark:text-base-900" disabled={previewLoading} on:click={runReactPreview}>{previewLoading ? 'Preparing preview…' : 'Run preview'}</button>
											{#if previewDocument}
												<button class="rounded-lg px-3 py-1.5 border border-base-300 dark:border-base-700" on:click={() => { previewDocument = ''; previewGeneration++; }}>View source</button>
											{/if}
										</div>
									{:else}
										<p class="mt-1 text-base-500">Source code only. Download to edit or run in an appropriate development environment.</p>
									{/if}
									{#if previewError}<p class="mt-2 text-red-500">{previewError}</p>{/if}
								</div>
								{#if previewDocument}
									<iframe title="Isolated React preview" srcdoc={previewDocument} sandbox="allow-scripts" referrerpolicy="no-referrer" class="flex-1 w-full min-h-0 border-0"></iframe>
								{:else}
									<pre class="flex-1 overflow-auto p-4 text-xs leading-relaxed"><code>{contents[selectedContentIdx].content}</code></pre>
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
					<div class="m-auto p-6 text-center font-normal text-xs text-base-900 dark:text-base-0">
						No complete code artifacts found.
					</div>
				{/if}
			</div>
		</div>
		{/if}
	</div>
</div>
