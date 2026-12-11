import { IMAGES_API_BASE_URL } from '$lib/constants';
import type { WebsiteAsset } from '$lib/utils/websiteImages';

async function requestAssets<T>(
	token: string,
	chatId: string,
	form?: { slot: string; prompt: string }
): Promise<T> {
	const response = await fetch(
		`${IMAGES_API_BASE_URL}/website-assets/${encodeURIComponent(chatId)}`,
		{
			method: form ? 'POST' : 'GET',
			headers: {
				Authorization: `Bearer ${token}`,
				...(form ? { 'Content-Type': 'application/json' } : {})
			},
			...(form ? { body: JSON.stringify(form) } : {})
		}
	);
	const data = await response.json();
	if (!response.ok)
		throw Error(typeof data.detail === 'string' ? data.detail : 'Website image request failed.');
	return data;
}

export const listWebsiteAssets = (token: string, chatId: string) =>
	requestAssets<WebsiteAsset[]>(token, chatId);
export const generateWebsiteAsset = (token: string, chatId: string, slot: string, prompt: string) =>
	requestAssets<WebsiteAsset>(token, chatId, { slot, prompt });
