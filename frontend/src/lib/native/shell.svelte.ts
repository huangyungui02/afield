import { iosPluginAvailable } from '#lib/native/platform.js';
import { afterNavigate, beforeNavigate, goto } from '$app/navigation';
import { resolve } from '$app/paths';
import { page } from '$app/state';
import { registerPlugin, type PluginListenerHandle } from '@capacitor/core';
import { createContext, onMount, tick } from 'svelte';
import { MediaQuery } from 'svelte/reactivity';

export type ShellTabId = 'explore' | 'me';
export type ShellRightItemId = 'new-journey' | 'travel-cart' | null;

export interface NativeShellPlugin {
	setMode(options: { mode: 'standalone' | 'tabs'; initialTab?: ShellTabId }): Promise<void>;
	push(options: {
		path: string;
		title?: string;
		rightItem?: ShellRightItemId;
		token?: string;
	}): Promise<void>;
	replace(options: {
		path: string;
		title?: string;
		rightItem?: ShellRightItemId;
		large?: boolean;
		token?: string;
	}): Promise<void>;
	pop(options: { animated?: boolean; token?: string }): Promise<void>;
	selectTab(options: { id: ShellTabId; token?: string }): Promise<void>;
	updateTopBar(options: {
		path?: string;
		title?: string;
		rightItem?: ShellRightItemId;
		large?: boolean;
		hidden?: boolean;
		interactivePopEnabled?: boolean;
	}): Promise<void>;
	routeRendered(options: { token?: string }): Promise<void>;
	addListener(
		event: 'tabSelect',
		listener: (event: { id: ShellTabId; path: string; token: string }) => void
	): Promise<PluginListenerHandle>;
	addListener(
		event: 'navItemTap',
		listener: (event: { id: string }) => void
	): Promise<PluginListenerHandle>;
	addListener(
		event: 'popCommitted',
		listener: (event: { path: string; tab: ShellTabId; token: string }) => void
	): Promise<PluginListenerHandle>;
}

export const NativeShell = registerPlugin<NativeShellPlugin>('NativeShell');

const [getNativeOverlayOpen, setNativeOverlayOpen] = createContext<() => boolean>();
const [getNativeShellDetailBridge, setNativeShellDetailBridge] = createContext<{
	pushDetail: (path: string, title: string) => string | null;
	markRendered: (token: string | null) => void;
}>();

export { getNativeOverlayOpen, getNativeShellDetailBridge };

function tabForRouteId(routeId: string | null): ShellTabId {
	return routeId === '/me' || routeId === '/settings/preferences' || routeId === '/invite'
		? 'me'
		: 'explore';
}

function depthForRoute(routeId: string | null, hasDetail: boolean): number {
	if (
		hasDetail ||
		routeId === '/chat/[id]/pois/[itemId]' ||
		routeId === '/chat/[id]/hotels/[itemId]'
	)
		return 2;
	if (routeId === '/' || routeId === '/me') return 0;
	return 1;
}

function rightItemForRoute(routeId: string | null, hasDetail: boolean): ShellRightItemId {
	if (hasDetail) return null;
	if (routeId === '/') return 'new-journey';
	if (routeId === '/chat/[id]') return 'travel-cart';
	return null;
}

function titleForRouteId(routeId: string | null, fallbackTitle: string): string {
	switch (routeId) {
		case '/':
			return '探索';
		case '/me':
			return '我的';
		case '/new':
			return '开始一段旅行';
		case '/settings/preferences':
			return '旅行偏好';
		case '/invite':
			return '邀请好友';
		default:
			return fallbackTitle;
	}
}

export function createNativeShell(options: {
	enabled: () => boolean;
	title: () => string;
	overlayOpen?: () => boolean;
}) {
	const isDetail = $derived(Boolean(page.state.chatDetail || page.params.itemId));
	const activeTab = $derived<ShellTabId>(tabForRouteId(page.route.id));
	const isTabRoot = $derived(!isDetail && (page.route.id === '/' || page.route.id === '/me'));
	const backLabel = $derived(isDetail ? '返回对话' : activeTab === 'me' ? '返回我的' : '返回探索');
	const desktop = new MediaQuery('(min-width: 768px)');
	let nativeReady = $state(false);
	let overlayOpen = $state(false);
	const anyOverlayOpen = () => overlayOpen || Boolean(options.overlayOpen?.());
	setNativeOverlayOpen(anyOverlayOpen);

	const nativeActive = $derived(nativeReady && !desktop.current && options.enabled());
	const detailTitle = $derived(
		page.state.chatDetail
			? 'poi' in page.state.chatDetail
				? page.state.chatDetail.poi.name
				: page.state.chatDetail.hotel.name
			: (page.data.poi?.name ?? page.data.hotel?.name ?? '')
	);
	const resolvedTitle = $derived(
		isDetail ? detailTitle : titleForRouteId(page.route.id, options.title())
	);

	let tokenCounter = 0;
	let isNativeDriven = false;
	let pendingRenderToken: string | null = null;
	let lastMode: 'standalone' | 'tabs' | null = null;

	function nextToken() {
		tokenCounter += 1;
		return `route-${tokenCounter}`;
	}

	function scheduleRouteRendered(token: string | null) {
		if (!nativeReady || !token) return;
		void tick().then(() => {
			requestAnimationFrame(() => {
				requestAnimationFrame(() => {
					void NativeShell.routeRendered({ token }).catch(() => {});
				});
			});
		});
	}

	setNativeShellDetailBridge({
		pushDetail(path: string, title: string) {
			if (!nativeActive) return null;
			const token = nextToken();
			void NativeShell.push({ path, title, rightItem: null, token }).catch(() => {});
			return token;
		},
		markRendered(token: string | null) {
			scheduleRouteRendered(token);
		}
	});

	async function navigateBack() {
		if (isDetail) {
			if (page.state.chatDetail) {
				window.history.back();
			} else if (page.params.id) {
				await goto(resolve('/chat/[id]', { id: page.params.id }));
			}
			return;
		}
		if (!isTabRoot) {
			await goto(activeTab === 'me' ? resolve('/me') : resolve('/'));
		}
	}

	function selectTab(id: ShellTabId) {
		if (id === 'me') {
			if (page.route.id !== '/me') void goto(resolve('/me'));
			return;
		}
		if (page.route.id !== '/') void goto(resolve('/'));
	}

	beforeNavigate(({ type, from, to, willUnload }) => {
		if (!nativeActive || isNativeDriven || willUnload || !to?.route.id) return;

		const fromRouteId = from?.route.id ?? page.route.id;
		const toRouteId = to.route.id;

		// ChatStack intercepts chat <-> detail links for shallow routing and calls pushDetail directly.
		if (
			type === 'link' &&
			fromRouteId === '/chat/[id]' &&
			to.params?.id === from?.params?.id &&
			(toRouteId === '/chat/[id]/pois/[itemId]' ||
				toRouteId === '/chat/[id]/hotels/[itemId]' ||
				(toRouteId === '/chat/[id]' && Boolean(page.state.chatDetail)))
		) {
			return;
		}

		const toPath = to.url.pathname;
		const fromTab = tabForRouteId(fromRouteId);
		const toTab = tabForRouteId(toRouteId);
		const fromDepth = depthForRoute(fromRouteId, isDetail);
		const toDepth = depthForRoute(toRouteId, false);
		const token = nextToken();
		pendingRenderToken = token;

		if (toTab !== fromTab) {
			void NativeShell.selectTab({ id: toTab, token }).catch(() => {});
			return;
		}

		const nextTitle = titleForRouteId(toRouteId, options.title());
		const nextRightItem = rightItemForRoute(toRouteId, false);

		if (toDepth > fromDepth) {
			void NativeShell.push({
				path: toPath,
				title: nextTitle,
				rightItem: nextRightItem,
				token
			}).catch(() => {});
		} else if (toDepth < fromDepth) {
			void NativeShell.pop({ animated: true, token }).catch(() => {});
		} else {
			void NativeShell.replace({
				path: toPath,
				title: nextTitle,
				rightItem: nextRightItem,
				large: toDepth === 0,
				token
			}).catch(() => {});
		}
	});

	afterNavigate(() => {
		if (!pendingRenderToken) return;
		const token = pendingRenderToken;
		pendingRenderToken = null;
		scheduleRouteRendered(token);
	});

	onMount(() => {
		const shellAvailable = iosPluginAvailable('NativeShell');
		if (!shellAvailable && !iosPluginAvailable('NativeComposer')) return;

		// Bits UI portals mount beneath body, above the application content.
		const overlaySelector =
			'[data-slot="sheet-content"], [data-slot="dialog-content"], [data-slot="alert-dialog-content"], [data-slot="popover-content"]';
		const updateOverlays = () => {
			overlayOpen = Boolean(document.querySelector(overlaySelector));
		};
		const observer = new MutationObserver((records) => {
			if (
				records.some(({ addedNodes, removedNodes }) =>
					[...addedNodes, ...removedNodes].some(
						(node) =>
							node instanceof Element &&
							(node.matches(overlaySelector) || node.querySelector(overlaySelector))
					)
				)
			)
				updateOverlays();
		});
		observer.observe(document.body, { childList: true, subtree: true });
		updateOverlays();
		if (!shellAvailable) return () => observer.disconnect();

		let disposed = false;
		const listeners: PluginListenerHandle[] = [];

		async function handleNativeNavigate(path: string, token: string, preferHistoryBack = false) {
			isNativeDriven = true;
			try {
				if (preferHistoryBack && page.state.chatDetail) {
					await new Promise<void>((resolveBack) => {
						let settled = false;
						const finish = () => {
							if (settled) return;
							settled = true;
							window.removeEventListener('popstate', finish);
							resolveBack();
						};
						window.addEventListener('popstate', finish, { once: true });
						setTimeout(finish, 150);
						window.history.back();
					});
				} else if (page.url.pathname !== path) {
					// Native stack path is already a valid app route.
					// eslint-disable-next-line svelte/no-navigation-without-resolve
					await goto(path, { replaceState: true });
				}
			} finally {
				scheduleRouteRendered(token);
				isNativeDriven = false;
			}
		}

		async function setup() {
			try {
				listeners.push(
					await NativeShell.addListener('navItemTap', ({ id }) => {
						if (id === 'new-journey') void goto(resolve('/new'));
					})
				);
				listeners.push(
					await NativeShell.addListener('tabSelect', ({ path, token }) => {
						void handleNativeNavigate(path, token, false);
					})
				);
				listeners.push(
					await NativeShell.addListener('popCommitted', ({ path, token }) => {
						void handleNativeNavigate(path, token, true);
					})
				);
				if (disposed) {
					for (const listener of listeners) void listener.remove();
				} else {
					nativeReady = true;
				}
			} catch (cause) {
				console.warn('原生导航壳初始化失败', cause);
				for (const listener of listeners) void listener.remove();
			}
		}
		void setup();

		return () => {
			disposed = true;
			observer.disconnect();
			for (const listener of listeners) void listener.remove();
			void NativeShell.setMode({ mode: 'standalone' }).catch(() => {});
		};
	});

	$effect(() => {
		if (!nativeReady) return;
		const nextMode: 'standalone' | 'tabs' = nativeActive ? 'tabs' : 'standalone';
		if (nextMode === lastMode) return;
		lastMode = nextMode;
		void NativeShell.setMode({ mode: nextMode, initialTab: activeTab }).catch((cause) => {
			console.warn('原生导航模式切换失败', cause);
		});
	});

	$effect(() => {
		if (!nativeActive) return;
		const overlay = anyOverlayOpen();
		void NativeShell.updateTopBar({
			path: page.url.pathname,
			title: resolvedTitle,
			rightItem: rightItemForRoute(page.route.id, isDetail),
			large: isTabRoot,
			hidden: overlay,
			interactivePopEnabled: !overlay
		}).catch((cause) => {
			console.warn('原生导航栏更新失败', cause);
		});
	});

	return {
		get active() {
			return nativeActive;
		},
		get isDetail() {
			return isDetail;
		},
		get activeTab() {
			return activeTab;
		},
		get isTabRoot() {
			return isTabRoot;
		},
		get title() {
			return resolvedTitle;
		},
		get backLabel() {
			return backLabel;
		},
		navigateBack,
		selectTab
	};
}
