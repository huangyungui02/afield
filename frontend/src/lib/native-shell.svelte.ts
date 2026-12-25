import { goto } from '$app/navigation';
import { resolve } from '$app/paths';
import { page } from '$app/state';
import { Capacitor, type PluginListenerHandle } from '@capacitor/core';
import { NativeNavigation } from '@capgo/capacitor-native-navigation';
import { createContext, onMount } from 'svelte';
import { MediaQuery } from 'svelte/reactivity';

const [getNativeOverlayOpen, setNativeOverlayOpen] = createContext<() => boolean>();
export { getNativeOverlayOpen };

export function createNativeShell(options: {
	enabled: () => boolean;
	title: () => string;
	overlayOpen: () => boolean;
	onOpenTravelList: () => void;
}) {
	const isDetail = $derived(Boolean(page.state.chatDetail || page.params.itemId));
	const desktop = new MediaQuery('(min-width: 768px)');
	let nativeReady = $state(false);
	let overlayOpen = $state(false);
	const anyOverlayOpen = () => overlayOpen || options.overlayOpen();
	setNativeOverlayOpen(anyOverlayOpen);
	const nativeActive = $derived(nativeReady && !desktop.current && options.enabled());
	const detailTitle = $derived(
		page.state.chatDetail
			? 'poi' in page.state.chatDetail
				? page.state.chatDetail.poi.name
				: page.state.chatDetail.hotel.name
			: (page.data.poi?.name ?? page.data.hotel?.name ?? '')
	);

	onMount(() => {
		if (Capacitor.getPlatform() !== 'ios') return;
		const navigationAvailable = Capacitor.isPluginAvailable('NativeNavigation');
		if (!navigationAvailable && !Capacitor.isPluginAvailable('NativeComposer')) return;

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
						if (id === 'travel-list') options.onOpenTravelList();
					})
				);
				listeners.push(
					await NativeNavigation.addListener('navbarBack', () => {
						if (page.params.id && isDetail && !page.state.chatDetail)
							void goto(resolve('/chat/[id]', { id: page.params.id }));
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
		void NativeNavigation.setNavbar({
			hidden: !nativeActive || anyOverlayOpen(),
			title: isDetail ? detailTitle : options.title(),
			transparent: true,
			backButton: { visible: isDetail, title: '返回对话', display: 'icon' },
			leftItems: isDetail
				? []
				: [
						{
							id: 'travel-list',
							accessibilityLabel: '打开旅行列表',
							icon: { ios: { sfSymbol: 'line.3.horizontal' } }
						}
					],
			rightItems:
				!isDetail && page.route.id === '/chat/[id]'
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
	return {
		get active() {
			return nativeActive;
		},
		get isDetail() {
			return isDetail;
		}
	};
}
