<script lang="ts">
	import { beforeNavigate, goto, preloadData } from '$app/navigation';
	import { page } from '$app/state';
	import Chat from '#lib/features/chat/Chat.svelte';
	import type { LoadedConversation } from '#lib/features/conversations/cache.js';
	import { getNativeShellDetailBridge } from '#lib/native/shell.svelte.js';
	import PoiDetail from './pois/[itemId]/+page.svelte';
	import HotelDetail from './hotels/[itemId]/+page.svelte';

	let { loaded }: { loaded: LoadedConversation } = $props();
	const detailBridge = getNativeShellDetailBridge();
	let opening = false;

	beforeNavigate(({ type, to, cancel }) => {
		if (type !== 'link' || to?.params?.id !== loaded.detail.summary.id) return;

		if (to.route.id === '/chat/[id]' && page.state.chatDetail) {
			cancel();
			window.history.back();
			return;
		}

		if (to.route.id !== '/chat/[id]/pois/[itemId]' && to.route.id !== '/chat/[id]/hotels/[itemId]')
			return;

		cancel();
		void openDetail(to.url);
	});

	async function openDetail(url: URL) {
		if (opening || page.state.chatDetail) return;
		opening = true;
		try {
			const from = page.url.href;
			const result = await preloadData(url.href);
			if (page.url.href !== from) return;

			let options: Parameters<typeof goto>[1];
			let token: string | null = null;
			if (result.type === 'loaded' && result.status === 200) {
				const { conversationId, poi, hotel } = result.data;
				const chatDetail: NonNullable<App.PageState['chatDetail']> = poi
					? { conversationId, poi }
					: { conversationId, hotel };
				const title = poi ? poi.name : hotel.name;
				token = detailBridge.pushDetail(url.pathname, title);
				options = { shallow: true, state: { chatDetail } };
			}
			// The URL is already matched by SvelteKit.
			// eslint-disable-next-line svelte/no-navigation-without-resolve
			await goto(url, options);
			detailBridge.markRendered(token);
		} finally {
			opening = false;
		}
	}
</script>

<div class="relative block h-full w-full overflow-hidden">
	<div
		class="chat-page isolate flex h-full min-h-0 flex-col bg-background"
		inert={Boolean(page.state.chatDetail)}
		aria-hidden={Boolean(page.state.chatDetail)}
	>
		<Chat {loaded} detailOpen={Boolean(page.state.chatDetail)} />
	</div>
	{#if page.state.chatDetail}
		{@const detail = page.state.chatDetail}
		{#key detail}
			<div class="absolute inset-0 isolate flex h-full min-h-0 flex-col bg-background">
				{#if 'poi' in detail}<PoiDetail data={detail} />
				{:else}<HotelDetail data={detail} />{/if}
			</div>
		{/key}
	{/if}
</div>

<style>
	.chat-page {
		/* Keep the scroll container laid out beneath the opaque detail page. */
		position: absolute;
		inset: 0;
	}
</style>
