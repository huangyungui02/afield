<script lang="ts">
	import { isToolUIPart, type UIMessage } from 'ai';
	import type { Detail, TravelArrangements, SavedDayItinerary } from '#lib/api.js';
	import ToolActivity from './ToolActivity.svelte';
	import Markdown from './Markdown.svelte';
	import DayItineraryCard from './DayItineraryCard.svelte';
	import ArrangementsCard from './ArrangementsCard.svelte';
	import ProductCard, { type Product } from './ProductCard.svelte';
	import QuestionCard from './QuestionCard.svelte';
	import type { questionCard } from './questions.js';
	let {
		message,
		detail,
		busy,
		pendingQuestion,
		onconfirm,
		onanswer
	}: {
		message: UIMessage;
		detail: Detail;
		busy: boolean;
		pendingQuestion?: ReturnType<typeof questionCard>;
		onconfirm: (id: string) => void;
		onanswer: (text: string) => void;
	} = $props();
	type Tool = Extract<UIMessage['parts'][number], { toolCallId: string }>;
	type Group =
		| { key: string; type: 'text'; text: string }
		| { key: string; type: 'proposal'; arrangements: TravelArrangements; id: string }
		| { key: string; type: 'products'; products: Product[] }
		| { key: string; type: 'itinerary'; itinerary: SavedDayItinerary }
		| { key: string; type: 'tools'; tools: Tool[] };
	let groups = $derived.by(() => {
		const result: Group[] = [];
		for (const [i, part] of message.parts.entries()) {
			if (part.type === 'text') result.push({ key: `text-${i}`, type: 'text', text: part.text });
			else if (isToolUIPart(part)) {
				const name = part.type === 'dynamic-tool' ? part.toolName : part.type.slice(5);
				if (name === 'ask_question') continue;
				if (name === 'present_arrangements' && part.state === 'output-available') {
					const input = part.input as TravelArrangements | { arrangements: TravelArrangements };
					result.push({
						key: part.toolCallId,
						type: 'proposal',
						id: part.toolCallId,
						arrangements: 'arrangements' in input ? input.arrangements : input
					});
				} else if (name === 'save_day_itinerary' && part.state === 'output-available') {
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
	hidden={message.role !== 'user' && !groups.length && !pendingQuestion}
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
				{:else if group.type === 'proposal'}
					<section aria-label="交通与住宿方案" class="rounded-xl bg-card/70 p-4 shadow-xs">
						<ArrangementsCard
							arrangements={group.arrangements}
							status={detail.pending_id === group.id
								? 'pending'
								: detail.confirmed_id === group.id
									? 'confirmed'
									: 'outdated'}
							disabled={busy}
							onconfirm={() => onconfirm(group.id)}
						/>
					</section>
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
				{:else}
					<ToolActivity tools={group.tools} />
				{/if}
			{/each}
			{#if pendingQuestion}
				{@const { id, questions } = pendingQuestion}
				{#key id}
					<QuestionCard {questions} {busy} {onanswer} />
				{/key}
			{/if}
		</div>
	{/if}
</article>
