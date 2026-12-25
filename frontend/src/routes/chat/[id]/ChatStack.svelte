<script lang="ts">
	import { Capacitor } from '@capacitor/core';
	import { onMount, untrack } from 'svelte';
	import { NativeNavigation } from '@capgo/capacitor-native-navigation';
	import { beforeNavigate, goto, preloadData } from '$app/navigation';
	import { page } from '$app/state';
	// Register the custom element before Svelte creates the outlet in WebKit.
	import '@capgo/capacitor-transitions';
	import type { CapRouterOutlet } from '@capgo/capacitor-transitions';
	import Chat from '#lib/chat/Chat.svelte';
	import type { LoadedConversation } from '#lib/chat/cache.js';
	import PoiDetail from './pois/[itemId]/+page.svelte';
	import HotelDetail from './hotels/[itemId]/+page.svelte';

	let { loaded }: { loaded: LoadedConversation } = $props();
	const motion =
		Capacitor.isNativePlatform() && !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
	const swipeGesture = motion && Capacitor.getPlatform() === 'ios' ? 'auto' : 'false';
	let outlet: CapRouterOutlet | undefined;
	let chatPage: HTMLElement;
	let displayedDetail = $state.raw<App.PageState['chatDetail']>();
	let opening = false;
	let animateBack = false;

	function backFromDetail() {
		if (animateBack || !page.state.chatDetail) return;
		animateBack = true;
		window.history.back();
	}

	onMount(() => {
		if (Capacitor.getPlatform() !== 'ios' || !Capacitor.isPluginAvailable('NativeNavigation'))
			return;
		const listener = NativeNavigation.addListener('navbarBack', backFromDetail);
		void listener.catch((cause) => console.warn('原生返回按钮初始化失败', cause));
		return () => {
			void listener.then(
				(handle) => handle.remove(),
				() => {}
			);
		};
	});

	$effect(() => {
		const destination = page.state.chatDetail;
		if (destination) {
			outlet?.setNavigation('forward', motion ? 'forward' : 'none');
			displayedDetail = destination;
		} else if (untrack(() => displayedDetail)) {
			// Keep the outgoing detail mounted until the outlet has popped it.
			// A committed edge swipe has already played the return animation.
			const animations = chatPage.getAnimations();
			const duration = motion && (animateBack || swipeGesture === 'false') ? undefined : 0;
			animateBack = false;
			void outlet?.pop({ duration }).then(() => {
				for (const animation of animations) animation.cancel();
				if (!page.state.chatDetail) displayedDetail = undefined;
			});
		}
	});

	beforeNavigate(({ type, to, cancel }) => {
		if (type !== 'link' || to?.params?.id !== loaded.detail.summary.id) return;

		if (to.route.id === '/chat/[id]' && page.state.chatDetail) {
			cancel();
			backFromDetail();
			return;
		}

		if (to.route.id !== '/chat/[id]/pois/[itemId]' && to.route.id !== '/chat/[id]/hotels/[itemId]')
			return;

		cancel();
		void openDetail(to.url);
	});

	async function openDetail(url: URL) {
		if (opening || displayedDetail) return;
		opening = true;
		try {
			const from = page.url.href;
			const result = await preloadData(url.href);
			if (!outlet || page.url.href !== from) return;

			let options: Parameters<typeof goto>[1];
			if (result.type === 'loaded' && result.status === 200) {
				const { conversationId, poi, hotel } = result.data;
				const chatDetail: NonNullable<App.PageState['chatDetail']> = poi
					? { conversationId, poi }
					: { conversationId, hotel };
				options = { shallow: true, state: { chatDetail } };
			}
			// The URL is already matched by SvelteKit.
			// eslint-disable-next-line svelte/no-navigation-without-resolve
			await goto(url, options);
		} finally {
			opening = false;
		}
	}
</script>

<cap-router-outlet
	{@attach (node: CapRouterOutlet) => {
		outlet = node;
		return () => {
			outlet = undefined;
		};
	}}
	class="relative block h-full w-full overflow-hidden"
	platform="auto"
	swipe-gesture={swipeGesture}
>
	<div
		class="chat-page isolate flex h-full min-h-0 flex-col bg-background"
		inert={Boolean(displayedDetail)}
		aria-hidden={Boolean(displayedDetail)}
		{@attach (node) => {
			chatPage = node;
		}}
	>
		<Chat {loaded} detailOpen={Boolean(page.state.chatDetail)} />
	</div>
	{#if displayedDetail}
		{#key displayedDetail}
			<div class="absolute inset-0 isolate flex h-full min-h-0 flex-col bg-background">
				{#if 'poi' in displayedDetail}<PoiDetail data={displayedDetail} />
				{:else}<HotelDetail data={displayedDetail} />{/if}
			</div>
		{/key}
	{/if}
</cap-router-outlet>

<style>
	.chat-page {
		/* Keep the scroll container laid out beneath the opaque detail page. */
		position: absolute !important;
		inset: 0;
		display: flex !important;
	}

	cap-router-outlet[swipe-gesture='auto'] :global([data-detail-scroll]) {
		touch-action: pan-y pinch-zoom;
	}
</style>
