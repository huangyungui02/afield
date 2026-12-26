<script lang="ts">
	import { isToolUIPart, type UIMessage } from 'ai';
	import type { DayItinerary, Detail, SavedDayItinerary } from '#lib/api.js';
	import ToolActivity from './ToolActivity.svelte';
	import Markdown from '#lib/components/Markdown.svelte';
	import DayItineraryCard from '#lib/features/itinerary/DayItineraryCard.svelte';
	import PoiCard, {
		type PoiCard as PoiCardData
	} from '#lib/features/recommendations/PoiCard.svelte';
	import ProductCard, {
		type ProductCard as ProductCardData
	} from '#lib/features/recommendations/ProductCard.svelte';
	import QuestionCard from './QuestionCard.svelte';
	import TransportCards, {
		type TransportCards as TransportOptions
	} from '#lib/features/recommendations/TransportCards.svelte';
	import HotelCards, { type HotelCard } from '#lib/features/recommendations/HotelCards.svelte';
	import type { RecommendationSelections } from '#lib/features/recommendations/selections.svelte.js';
	import type { questionCard } from './questions.js';
	let {
		message,
		detail,
		selections,
		busy,
		thinking = false,
		pendingQuestion,
		onanswer
	}: {
		message: UIMessage;
		detail: Detail;
		selections: RecommendationSelections;
		busy: boolean;
		thinking?: boolean;
		pendingQuestion?: ReturnType<typeof questionCard>;
		onanswer: (text: string) => void;
	} = $props();
	type Tool = Extract<UIMessage['parts'][number], { toolCallId: string }>;
	type TransportTool = 'display_trains' | 'display_flights';
	type Group =
		| { key: string; type: 'text'; text: string }
		| { key: string; type: 'hotels'; hotels: HotelCard }
		| { key: string; type: 'poi'; poi: PoiCardData }
		| { key: string; type: 'products'; products: ProductCardData }
		| { key: string; type: 'transport'; name: TransportTool; transport: TransportOptions }
		| { key: string; type: 'itinerary'; itinerary: SavedDayItinerary }
		| { key: string; type: 'packing'; items: string[] }
		| { key: string; type: 'tools'; tools: Tool[] };
	let groups = $derived.by(() => {
		const result: Group[] = [];
		for (const [i, part] of message.parts.entries()) {
			if (part.type === 'text') result.push({ key: `text-${i}`, type: 'text', text: part.text });
			else if (isToolUIPart(part)) {
				const name = part.type === 'dynamic-tool' ? part.toolName : part.type.slice(5);
				if (name === 'ask_question') continue;
				if (name === 'display_itinerary' && part.state === 'output-available') {
					const output = part.output as { id?: string } | undefined;
					const itinerary = part.input as DayItinerary | undefined;
					if (!output?.id || !itinerary?.items) continue;
					result.push({
						key: part.toolCallId,
						type: 'itinerary',
						itinerary: { ...itinerary, id: output.id }
					});
				} else if (name === 'display_packing_list' && part.state === 'output-available') {
					result.push({ key: part.toolCallId, type: 'packing', items: part.output as string[] });
				} else if (name === 'display_hotels' && part.state === 'output-available') {
					result.push({
						key: part.toolCallId,
						type: 'hotels',
						hotels: part.output as HotelCard
					});
				} else if (name === 'display_poi' && part.state === 'output-available') {
					result.push({
						key: part.toolCallId,
						type: 'poi',
						poi: part.output as PoiCardData
					});
				} else if (name === 'display_products' && part.state === 'output-available') {
					result.push({
						key: part.toolCallId,
						type: 'products',
						products: part.output as ProductCardData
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
				} else {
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
				{#if group.type === 'text'}<Markdown text={group.text} class="max-md:text-base/7" />
				{:else if group.type === 'itinerary'}
					<DayItineraryCard
						itinerary={group.itinerary}
						conversationId={detail.summary.id}
						replaced={!busy &&
							Boolean(
								detail.itineraries?.some(
									(day) => day.date === group.itinerary.date && day.id !== group.itinerary.id
								)
							)}
					/>
				{:else if group.type === 'packing'}
					<section aria-label="行李清单" class="min-w-0 rounded-xl bg-card/70 p-4 shadow-xs">
						<h3 class="font-medium">行李清单</h3>
						<ul class="mt-2 list-disc space-y-1 pl-5 text-sm leading-6 break-words">
							{#each group.items as item (item)}
								<li>{item}</li>
							{/each}
						</ul>
					</section>
				{:else if group.type === 'hotels'}
					<HotelCards
						hotels={group.hotels}
						conversationId={detail.summary.id}
						toolCallId={group.key}
						{selections}
					/>
				{:else if group.type === 'poi'}
					<section aria-label="推荐景点" class="my-2 min-w-0">
						<PoiCard poi={group.poi} conversationId={detail.summary.id} />
					</section>
				{:else if group.type === 'products'}
					<ProductCard products={group.products} />
				{:else if group.type === 'transport'}
					<TransportCards
						name={group.name}
						transport={group.transport}
						toolCallId={group.key}
						{selections}
					/>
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
