<script lang="ts">
	import { untrack } from 'svelte';
	import { goto, preloadData } from '$app/navigation';
	import { page } from '$app/state';
	import type { CapRouterOutlet } from '@capgo/capacitor-transitions';
	import Chat from '#lib/chat/Chat.svelte';
	import type { LoadedConversation } from '#lib/chat/cache.js';
	import PoiDetail from './pois/[poiId]/+page.svelte';
	import HotelDetail from './hotels/[snapshotId]/+page.svelte';

	let { loaded }: { loaded: LoadedConversation } = $props();
	const transitions = import('@capgo/capacitor-transitions');
	const motion = !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
	let outlet: CapRouterOutlet | undefined;
	let chatPage: HTMLElement;
	let displayedDetail = $state.raw<App.PageState['chatDetail']>();
	let opening = false;
	let animateBack = false;

	$effect(() => {
		const destination = page.state.chatDetail;
		if (destination) {
			outlet?.setNavigation('forward', motion ? 'forward' : 'none');
			displayedDetail = destination;
		} else if (untrack(() => displayedDetail)) {
			// Keep the outgoing detail mounted until the outlet has popped it.
			// A committed edge swipe has already played the return animation.
			const animations = chatPage.getAnimations();
			const duration = animateBack && motion ? undefined : 0;
			animateBack = false;
			void outlet?.pop({ duration }).then(() => {
				for (const animation of animations) animation.cancel();
				if (!page.state.chatDetail) displayedDetail = undefined;
			});
		}
	});

	async function navigateDetail(event: MouseEvent) {
		if (
			event.defaultPrevented ||
			event.button !== 0 ||
			event.metaKey ||
			event.ctrlKey ||
			event.shiftKey ||
			event.altKey ||
			!(event.target instanceof Element)
		)
			return;
		const link = event.target.closest<HTMLAnchorElement>('a[data-chat-detail], a[data-chat-back]');
		if (!link) return;
		if (link.hasAttribute('data-chat-back')) {
			if (!page.state.chatDetail) return;
			event.preventDefault();
			animateBack = true;
			window.history.back();
			return;
		}

		event.preventDefault();
		if (opening || displayedDetail) return;
		opening = true;
		try {
			const from = page.url.href;
			const [result] = await Promise.all([preloadData(link.href), transitions]);
			if (!outlet || page.url.href !== from) return;
			let options: Parameters<typeof goto>[1];
			if (result.type === 'loaded' && result.status === 200) {
				const { conversationId, poi, hotel } = result.data;
				const chatDetail = (
					poi ? { conversationId, poi } : { conversationId, hotel }
				) as App.PageState['chatDetail'];
				options = { shallow: true, state: { chatDetail } };
			}
			// The marked card links already use resolve() to build their URLs.
			// eslint-disable-next-line svelte/no-navigation-without-resolve
			await goto(link.href, options);
		} finally {
			opening = false;
		}
	}
</script>

<cap-router-outlet
	{@attach (node: CapRouterOutlet) => {
		outlet = node;
		node.addEventListener('click', navigateDetail);
		return () => {
			node.removeEventListener('click', navigateDetail);
			outlet = undefined;
		};
	}}
	class="relative block h-full w-full overflow-hidden"
	platform="ios"
	swipe-gesture={motion ? 'auto' : 'false'}
>
	<div
		class="chat-page flex h-full min-h-0 flex-col bg-background"
		inert={Boolean(displayedDetail)}
		aria-hidden={Boolean(displayedDetail)}
		{@attach (node) => {
			chatPage = node;
		}}
	>
		<Chat {loaded} />
	</div>
	{#if displayedDetail}
		{#key displayedDetail}
			<div class="flex h-full min-h-0 flex-col bg-background">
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
