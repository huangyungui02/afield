<script lang="ts">
	import { isToolUIPart, type UIMessage } from 'ai';
	import type { Detail, SavedDayItinerary } from '#lib/api.js';
	import ToolActivity from './ToolActivity.svelte';
	import Markdown from './Markdown.svelte';
	import DayItineraryCard from './DayItineraryCard.svelte';
	import PoiCard, { type PoiRecommendation } from './PoiCard.svelte';
	import ProductCard, { type Product } from './ProductCard.svelte';
	import QuestionCard from './QuestionCard.svelte';
	import TransportCards, { type TransportCards as TransportOptions } from './TransportCards.svelte';
	import type { questionCard } from './questions.js';
	let {
		message,
		detail,
		busy,
		thinking = false,
		pendingQuestion,
		onanswer
	}: {
		message: UIMessage;
		detail: Detail;
		busy: boolean;
		thinking?: boolean;
		pendingQuestion?: ReturnType<typeof questionCard>;
		onanswer: (text: string) => void;
	} = $props();
	type Tool = Extract<UIMessage['parts'][number], { toolCallId: string }>;
	type TransportTool = 'display_trains' | 'display_flights';
	type Hotel = Omit<Product, 'purchase_url'> & {
		hotel_id: string;
		purchase_url: string | null;
		address: string | null;
	};
	type Group =
		| { key: string; type: 'text'; text: string }
		| { key: string; type: 'products'; products: Product[] }
		| { key: string; type: 'hotels'; hotels: Hotel[] }
		| { key: string; type: 'poi'; poi: PoiRecommendation }
		| { key: string; type: 'pois'; pois: PoiRecommendation[] }
		| { key: string; type: 'transport'; name: TransportTool; transport: TransportOptions }
		| { key: string; type: 'itinerary'; itinerary: SavedDayItinerary }
		| { key: string; type: 'tools'; tools: Tool[] };
	let groups = $derived.by(() => {
		const result: Group[] = [];
		for (const [i, part] of message.parts.entries()) {
			if (part.type === 'text') result.push({ key: `text-${i}`, type: 'text', text: part.text });
			else if (isToolUIPart(part)) {
				const name = part.type === 'dynamic-tool' ? part.toolName : part.type.slice(5);
				if (name === 'ask_question') continue;
				if (name === 'save_day_itinerary' && part.state === 'output-available') {
					result.push({
						key: part.toolCallId,
						type: 'itinerary',
						itinerary: part.output as SavedDayItinerary
					});
				} else if (name === 'present_products' && part.state === 'output-available') {
					result.push({
						key: part.toolCallId,
						type: 'products',
						products: part.output as Product[]
					});
				} else if (name === 'display_hotels' && part.state === 'output-available') {
					result.push({
						key: part.toolCallId,
						type: 'hotels',
						hotels: part.output as Hotel[]
					});
				} else if (name === 'display_poi' && part.state === 'output-available') {
					result.push({
						key: part.toolCallId,
						type: 'poi',
						poi: part.output as PoiRecommendation
					});
				} else if (
					(name === 'display_pois' || name === 'display_places') &&
					part.state === 'output-available'
				) {
					result.push({
						key: part.toolCallId,
						type: 'pois',
						pois: part.output as PoiRecommendation[]
					});
				} else if (
					part.state === 'output-available' &&
					(name === 'display_trains' || name === 'display_flights')
				) {
					result.push({
						key: part.toolCallId,
						type: 'transport',
						name,
						transport: part.output as TransportOptions
					});
				} else if (name !== 'present_products' || part.state === 'output-error') {
					const previous = result.at(-1);
					if (previous?.type === 'tools') previous.tools.push(part);
					else result.push({ key: part.toolCallId, type: 'tools', tools: [part] });
				}
			}
		}
		return result;
	});
</script>

<article
	class={message.role === 'user' ? 'flex justify-end' : ''}
	hidden={message.role !== 'user' && !groups.length && !pendingQuestion && !thinking}
>
	{#if message.role === 'user'}
		<div class="max-w-[92%] sm:max-w-[78%]">
			{#each message.parts as part, i (`${message.id}-${i}`)}
				{#if part.type === 'text'}
					<p
						class="rounded-2xl rounded-br-sm border border-primary/10 bg-accent px-4 py-2.5 text-sm break-words whitespace-pre-wrap text-accent-foreground selection:bg-primary selection:text-primary-foreground"
					>
						{part.text}
					</p>
				{/if}
			{/each}
		</div>
	{:else}
		<div class="flex min-w-0 flex-col gap-2">
			{#each groups as group (group.key)}
				{#if group.type === 'text'}<Markdown text={group.text} />
				{:else if group.type === 'itinerary'}
					<DayItineraryCard
						itinerary={group.itinerary}
						replaced={!busy &&
							Boolean(
								detail.itineraries?.some(
									(day) => day.date === group.itinerary.date && day.id !== group.itinerary.id
								)
							)}
					/>
				{:else if group.type === 'products'}
					<section aria-label="推荐商品">
						{#each group.products as product, i (i)}
							<ProductCard {product} />
						{/each}
					</section>
				{:else if group.type === 'hotels'}
					<section aria-label="推荐住宿">
						{#each group.hotels as hotel (hotel)}
							<ProductCard product={hotel} />
						{/each}
					</section>
				{:else if group.type === 'poi'}
					<section aria-label="推荐景点" class="my-2 min-w-0">
						<PoiCard poi={group.poi} conversationId={detail.summary.id} horizontal />
					</section>
				{:else if group.type === 'pois'}
					<section aria-label="推荐景点" class="my-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
						{#each group.pois as poi (poi.poi_id ?? poi)}
							<PoiCard {poi} conversationId={detail.summary.id} />
						{/each}
					</section>
				{:else if group.type === 'transport'}
					<TransportCards name={group.name} transport={group.transport} />
				{:else}
					<ToolActivity tools={group.tools} thinking={thinking && group === groups.at(-1)} />
				{/if}
			{/each}
			{#if thinking && groups.at(-1)?.type !== 'tools'}
				<ToolActivity thinking />
			{/if}
			{#if pendingQuestion}
				{@const { id, questions } = pendingQuestion}
				{#key id}
					<QuestionCard {questions} {busy} {onanswer} />
				{/key}
			{/if}
		</div>
	{/if}
</article>
