<script lang="ts">
	import { onMount, untrack } from 'svelte';
	import { invalidate } from '$app/navigation';
	import { page } from '$app/state';
	import { isToolUIPart } from 'ai';
	import { Conversation } from './conversation.svelte.js';
	import type { LoadedConversation } from '#lib/features/conversations/cache.js';
	import { api } from '#lib/api.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Alert from '#lib/components/ui/alert/index.js';
	import Message from './Message.svelte';
	import ChatViewport from './ChatViewport.svelte';
	import Composer from '#lib/features/chat/composer/Composer.svelte';
	import Cart from '#lib/features/itinerary/Cart.svelte';
	import { RecommendationSelections } from '#lib/features/recommendations/selections.svelte.js';
	import { questionCard } from './questions.js';
	let { loaded, detailOpen }: { loaded: LoadedConversation; detailOpen: boolean } = $props();
	const selections = new RecommendationSelections(
		untrack(() => loaded.detail.summary.id),
		untrack(() => loaded.detail.recommendations ?? {})
	);
	const conversation = new Conversation(
		untrack(() => loaded),
		() => {
			void invalidate('app:conversations', Boolean(page.state.chatDetail));
		}
	);
	$effect(() => {
		const snapshot = conversation.detail.recommendations;
		if (snapshot) untrack(() => selections.applySnapshot(snapshot, true));
	});
	let actionError = $state('');
	let viewport: ChatViewport;
	let running = $derived(
		(conversation.recovering && conversation.chat.status !== 'error') ||
			['submitted', 'streaming'].includes(conversation.chat.status) ||
			['queued', 'running'].includes(conversation.detail.summary.outcome)
	);
	let thinking = $derived(
		conversation.chat.status === 'streaming' &&
			conversation.messages
				.at(-1)
				?.parts.some((part) => part.type === 'reasoning' && part.state === 'streaming')
	);
	let messages = $derived.by(() => {
		const result: typeof conversation.messages = [];
		for (const message of conversation.messages) {
			const previous = result.at(-1);
			if (previous?.role === 'assistant' && message.role === 'assistant')
				result[result.length - 1] = { ...previous, parts: [...previous.parts, ...message.parts] };
			else result.push(message);
		}
		return result;
	});
	let pendingQuestion = $derived.by(() => {
		const latest = messages.at(-1);
		return latest?.role === 'assistant'
			? latest.parts.map(questionCard).findLast(Boolean)
			: undefined;
	});
	const recommendationTools = new Set([
		'display_trains',
		'display_flights',
		'display_hotels',
		'display_products'
	]);
	let recommendationVersion = $derived.by(() =>
		JSON.stringify(
			conversation.messages.flatMap(({ parts }) =>
				parts.flatMap((part) => {
					if (!isToolUIPart(part) || part.state !== 'output-available') return [];
					const name = part.type === 'dynamic-tool' ? part.toolName : part.type.slice(5);
					return recommendationTools.has(name) ? [part.toolCallId] : [];
				})
			)
		)
	);
	onMount(() => {
		const prompt = page.state.prompt;
		if (prompt && !loaded.detail.messages.length)
			void conversation.chat.sendMessage({ text: prompt });
		return conversation.mount();
	});
	async function stop() {
		try {
			await api(`/conversations/${conversation.chat.id}/chat/stop`, { method: 'POST' });
			await conversation.synchronize();
		} catch (cause) {
			actionError = String(cause);
		}
	}
	async function send(text: string) {
		actionError = '';
		viewport.latest();
		await conversation.chat.sendMessage({ text });
	}
</script>

<svelte:window
	ononline={() => {
		if (document.visibilityState === 'visible') void conversation.synchronize();
	}}
	onpagehide={() => conversation.save()}
/>
<svelte:document onvisibilitychange={() => conversation.reconnect()} />
<div class="relative flex min-h-0 min-w-0 flex-1 flex-col">
	{#if !detailOpen}
		<Cart conversationId={conversation.chat.id} {recommendationVersion} {selections} />
	{/if}
	<ChatViewport bind:this={viewport}>
		{#each messages as message, i (message.id)}<Message
				{message}
				detail={conversation.detail}
				{selections}
				busy={running}
				thinking={i === messages.length - 1 && thinking}
				pendingQuestion={i === messages.length - 1 ? pendingQuestion : undefined}
				onanswer={send}
			/>{/each}
		{#if conversation.chat.error || actionError}
			<Alert.Root variant="destructive"
				><Alert.Description
					>{actionError ||
						conversation.chat.error?.message}。已保存的记录可重新打开查看，或继续发送消息。<Button
						variant="link"
						onclick={() => conversation.synchronize()}>重新同步</Button
					></Alert.Description
				></Alert.Root
			>
		{/if}
		{#if ['cancelled', 'failed'].includes(conversation.detail.summary.outcome) && !running && !conversation.chat.error}<Alert.Root
				><Alert.Description>上次回复未完成，已保留可恢复的记录，可以继续咨询。</Alert.Description
				></Alert.Root
			>{/if}
	</ChatViewport>
	<Composer
		class={detailOpen ? 'invisible' : undefined}
		visible={!detailOpen}
		busy={running}
		onstop={stop}
		onsend={send}
	/>
</div>
