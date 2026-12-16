const channelVisibilityKey = (userId: string) => `channels-revealed:${userId}`;

export const isChannelNavigationVisible = (userId?: string): boolean =>
	typeof sessionStorage !== 'undefined' &&
	!!userId &&
	sessionStorage.getItem(channelVisibilityKey(userId)) === 'true';

export const setChannelNavigationVisible = (userId: string, visible: boolean) =>
	sessionStorage.setItem(channelVisibilityKey(userId), String(visible));

export const shouldNotifyChannelMessage = (
	isMuted: boolean,
	content: string,
	userId: string
): boolean =>
	!isMuted ||
	Array.from(content.matchAll(/<@U:([^|>]+)(?:\|[^>]+)?>/g)).some((match) => match[1] === userId);
