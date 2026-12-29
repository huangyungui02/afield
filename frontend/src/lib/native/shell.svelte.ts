import { iosPluginAvailable } from '#lib/native/platform.js';
import { goto } from '$app/navigation';
import { resolve } from '$app/paths';
import { page } from '$app/state';
import { type PluginListenerHandle } from '@capacitor/core';
import { NativeNavigation, type NativeNavigationTab } from '@capgo/capacitor-native-navigation';
import { createContext, onMount } from 'svelte';
import { MediaQuery } from 'svelte/reactivity';

export type ShellTabId = 'explore' | 'me';

const NATIVE_TABS: NativeNavigationTab[] = [
	{
		id: 'explore',
		title: '探索',
		icon: { ios: { sfSymbol: 'safari' } },
		selectedIcon: { ios: { sfSymbol: 'safari.fill' } }
	},
	{
		id: 'me',
		title: '我的',
		icon: { ios: { sfSymbol: 'person' } },
		selectedIcon: { ios: { sfSymbol: 'person.fill' } }
	}
];

const [getNativeOverlayOpen, setNativeOverlayOpen] = createContext<() => boolean>();
const [getNativeComposerSuppressed, setNativeComposerSuppressed] = createContext<() => boolean>();
export { getNativeOverlayOpen, getNativeComposerSuppressed };

export function createNativeShell(options: {
	enabled: () => boolean;
	title: () => string;
	overlayOpen?: () => boolean;
	composerSuppressed?: () => boolean;
	onBeforeBack?: () => Promise<void> | void;
}) {
	const isDetail = $derived(Boolean(page.state.chatDetail || page.params.itemId));
	const activeTab = $derived<ShellTabId>(
		page.route.id === '/me' ||
			page.route.id === '/settings/preferences' ||
			page.route.id === '/invite'
			? 'me'
			: 'explore'
	);
	const isTabRoot = $derived(!isDetail && (page.route.id === '/' || page.route.id === '/me'));
	const backLabel = $derived(isDetail ? '返回对话' : activeTab === 'me' ? '返回我的' : '返回探索');
	const desktop = new MediaQuery('(min-width: 768px)');
	let nativeReady = $state(false);
	let overlayOpen = $state(false);
	const anyOverlayOpen = () => overlayOpen || Boolean(options.overlayOpen?.());
	setNativeOverlayOpen(anyOverlayOpen);
	setNativeComposerSuppressed(() => Boolean(options.composerSuppressed?.()));
	const nativeActive = $derived(nativeReady && !desktop.current && options.enabled());
	const detailTitle = $derived(
		page.state.chatDetail
			? 'poi' in page.state.chatDetail
				? page.state.chatDetail.poi.name
				: page.state.chatDetail.hotel.name
			: (page.data.poi?.name ?? page.data.hotel?.name ?? '')
	);
	const resolvedTitle = $derived.by(() => {
		if (isDetail) return detailTitle;
		switch (page.route.id) {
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
				return options.title();
		}
	});

	async function navigateBack() {
		if (isDetail) {
			if (page.params.id && !page.state.chatDetail) {
				await goto(resolve('/chat/[id]', { id: page.params.id }));
			}
			return;
		}
		if (!isTabRoot) {
			await options.onBeforeBack?.();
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

	onMount(() => {
		const navigationAvailable = iosPluginAvailable('NativeNavigation');
		if (!navigationAvailable && !iosPluginAvailable('NativeComposer')) return;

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
		if (!navigationAvailable) return () => observer.disconnect();

		let disposed = false;
		const listeners: PluginListenerHandle[] = [];
		async function setup() {
			try {
				await NativeNavigation.configure({ enabled: true, contentInsetMode: 'css' });
				listeners.push(
					await NativeNavigation.addListener('navbarItemTap', ({ id }) => {
						if (id === 'new-journey') void goto(resolve('/new'));
					})
				);
				listeners.push(
					await NativeNavigation.addListener('tabSelect', ({ id }) => {
						if (id === 'explore' || id === 'me') selectTab(id);
					})
				);
				listeners.push(
					await NativeNavigation.addListener('navbarBack', () => {
						navigateBack();
					})
				);
				if (disposed) {
					for (const listener of listeners) void listener.remove();
				} else nativeReady = true;
			} catch (cause) {
				console.warn('原生导航栏初始化失败', cause);
				for (const listener of listeners) void listener.remove();
				void NativeNavigation.configure({ enabled: false }).catch(() => {});
			}
		}
		void setup();
		return () => {
			disposed = true;
			observer.disconnect();
			for (const listener of listeners) void listener.remove();
			void NativeNavigation.configure({ enabled: false }).catch(() => {});
		};
	});

	$effect(() => {
		if (!nativeReady) return;
		const showBack = isDetail || !isTabRoot;
		void NativeNavigation.setNavbar({
			hidden: !nativeActive || anyOverlayOpen(),
			title: resolvedTitle,
			large: isTabRoot,
			transparent: true,
			backButton: showBack
				? { visible: true, title: backLabel, display: 'icon' }
				: { visible: false },
			leftItems: [],
			rightItems:
				!isDetail && page.route.id === '/'
					? [
							{
								id: 'new-journey',
								accessibilityLabel: '开始一段旅行',
								icon: { ios: { sfSymbol: 'square.and.pencil' } }
							}
						]
					: !isDetail && page.route.id === '/chat/[id]'
						? [
								{
									id: 'travel-cart',
									accessibilityLabel: '打开行程清单',
									icon: { ios: { sfSymbol: 'checklist' } }
								}
							]
						: [],
			colors: { tint: '#465d43', foreground: '#303d30' }
		}).catch((cause) => {
			console.warn('原生导航栏更新失败', cause);
			nativeReady = false;
			void NativeNavigation.configure({ enabled: false }).catch(() => {});
		});
	});

	$effect(() => {
		if (!nativeReady) return;
		void NativeNavigation.setTabbar({
			hidden: !nativeActive || !isTabRoot || anyOverlayOpen(),
			animated: true,
			tabs: NATIVE_TABS,
			selectedId: activeTab,
			colors: { tint: '#465d43', foreground: '#303d30' }
		}).catch((cause) => {
			console.warn('原生标签栏更新失败', cause);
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
