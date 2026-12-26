<script lang="ts" module>
	type Segment = {
		number: string;
		carrier?: string | null;
		seat_class?: string | null;
		departure_station: string;
		departure_terminal?: string | null;
		departure_at: string;
		arrival_station: string;
		arrival_terminal?: string | null;
		arrival_at: string;
	};
	type TransportItem = {
		item_id: string;
		price: string | null;
		purchase_url: string | null;
		journeys: { segments: Segment[] }[];
	};
	export type TransportCards = {
		departure_city: string;
		arrival_city: string;
		departure_date: string;
		recommendations: TransportItem[];
	};
</script>

<script lang="ts">
	import { ArrowRight, Plane, TrainFront } from '@lucide/svelte';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Card from '#lib/components/ui/card/index.js';
	import RecommendationFooter from './RecommendationFooter.svelte';
	import type { RecommendationSelections } from './selections.svelte.js';

	const modes = {
		display_trains: {
			title: '火车',
			Icon: TrainFront,
			departure: '出发',
			arrival: '到达',
			stationColumns: 'gap-1 grid-cols-[minmax(0,1fr)_minmax(max-content,0.7fr)_minmax(0,1fr)]',
			columns: 'grid-cols-[3.25rem_minmax(0,2.65fr)_minmax(3.25rem,0.8fr)]'
		},
		display_flights: {
			title: '航班',
			Icon: Plane,
			departure: '起飞',
			arrival: '抵达',
			stationColumns: 'gap-0.5 grid-cols-[minmax(0,1fr)_minmax(max-content,0.45fr)_minmax(0,1fr)]',
			columns: 'grid-cols-[3.25rem_minmax(0,1fr)_3.25rem]'
		}
	};
	const fareFormat = new Intl.NumberFormat('zh-CN', {
		style: 'currency',
		currency: 'CNY',
		minimumFractionDigits: 0,
		maximumFractionDigits: 2
	});

	let {
		name,
		transport,
		toolCallId,
		selections
	}: {
		name: keyof typeof modes;
		transport: TransportCards;
		toolCallId?: string;
		selections?: RecommendationSelections;
	} = $props();
	let mode = $derived(modes[name]);
	let interactive = $derived(Boolean(toolCallId && selections));
	let lockedItemId = $derived(
		toolCallId && selections ? selections.activeItemId(toolCallId) : undefined
	);
	let focusedItemId = $state<string | undefined>(undefined);
	let targetItemId = $derived.by(() => {
		const candidate = lockedItemId ?? focusedItemId;
		return candidate && transport.recommendations.some((item) => item.item_id === candidate)
			? candidate
			: undefined;
	});
	let targetSelected = $derived(
		Boolean(
			toolCallId && selections && targetItemId && selections.isSelected(toolCallId, targetItemId)
		)
	);
	let targetItem = $derived(
		transport.recommendations.find((entry) => entry.item_id === targetItemId)
	);
	let targetPurchaseUrl = $derived(
		targetItem?.purchase_url?.startsWith('https://') ||
			targetItem?.purchase_url?.startsWith('http://')
			? targetItem.purchase_url
			: undefined
	);
	let busy = $derived(Boolean(toolCallId && selections?.isPending(toolCallId)));
	let error = $derived(toolCallId && selections ? selections.errorOf(toolCallId) : undefined);

	function itemLabel(item: TransportItem) {
		return (
			item.journeys
				.flatMap((journey) => journey.segments.map((segment) => segment.number))
				.join('、') || mode.title
		);
	}

	function toggleItem(itemId: string) {
		if (!interactive || lockedItemId) return;
		focusedItemId = focusedItemId === itemId ? undefined : itemId;
	}

	async function applySelection(next: boolean) {
		if (!toolCallId || !selections || !targetItemId) return;
		const ok = await selections.setAdopted(toolCallId, targetItemId, next);
		if (ok && !next) focusedItemId = undefined;
	}

	function formatFare(price: string) {
		const amount = price.trim().match(/^[¥￥]?\s*(\d+(?:,\d{3})*(?:\.\d+)?)\s*(起)?$/);
		if (!amount) return price;
		const formatted = fareFormat.format(Number(amount[1].replaceAll(',', '')));
		return amount[2] ? formatted + ' 起' : formatted;
	}

	function beijingTimestamp(value: string) {
		const timestamp = value.replace(' ', 'T');
		return Date.parse(/(?:Z|[+-]\d{2}:\d{2})$/.test(timestamp) ? timestamp : `${timestamp}+08:00`);
	}

	function formatDuration(departure: string, arrival: string) {
		const elapsed = beijingTimestamp(arrival) - beijingTimestamp(departure);
		if (!Number.isFinite(elapsed)) return '';
		const minutes = Math.round(elapsed / 60_000);
		const hours = Math.floor(minutes / 60);
		const remainder = minutes % 60;
		if (hours === 0) return `${remainder}m`;
		return remainder ? `${hours}h${remainder}m` : `${hours}h`;
	}
</script>

{#snippet stop(
	label: string,
	place: string,
	when: string,
	terminal?: string | null,
	nextDay = false
)}
	{@const timestamp = when.replace(' ', 'T')}
	{@const [date, clock] = timestamp.split('T')}
	<div class="flex min-w-0 flex-col items-center gap-0.5 text-center">
		<span class="sr-only">{label}</span>
		<time
			datetime={timestamp}
			class="flex flex-wrap items-baseline justify-center gap-x-1 tabular-nums"
		>
			<span class="text-sm leading-4 font-semibold whitespace-nowrap">
				{clock.slice(0, 5)}{#if nextDay}<span
						class="text-[9px] font-normal tracking-tighter text-muted-foreground">（次日）</span
					>{/if}
			</span>
			{#if !nextDay && date !== transport.departure_date}
				<span class="text-xs leading-tight text-muted-foreground">{date}</span>
			{/if}
		</time>
		<p
			class={[
				'leading-tight break-words text-muted-foreground',
				name === 'display_flights' ? 'text-[11px] @lg:text-xs' : 'text-xs'
			]}
		>
			{place}
		</p>
		{#if terminal}<p class="text-xs text-muted-foreground">{terminal}</p>{/if}
	</div>
{/snippet}

{#snippet schedule(
	departure: string,
	departureAt: string,
	arrival: string,
	arrivalAt: string,
	departureTerminal?: string | null,
	arrivalTerminal?: string | null,
	transferStations: string[] = []
)}
	{@const duration = formatDuration(departureAt, arrivalAt)}
	{@const nextDay =
		name === 'display_flights' &&
		Date.parse(arrivalAt.slice(0, 10)) - Date.parse(departureAt.slice(0, 10)) === 86_400_000}
	<div
		class={[
			'grid min-w-0 items-start @lg:gap-2',
			transferStations.length
				? 'grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)_minmax(0,1fr)] gap-1'
				: mode.stationColumns
		]}
	>
		{@render stop(mode.departure, departure, departureAt, departureTerminal)}
		<div
			class="flex min-w-0 flex-col items-center gap-0.5 self-center text-[11px] leading-tight text-muted-foreground tabular-nums"
		>
			{#if duration}<span class="whitespace-nowrap"
					><span class="sr-only">耗时</span>{duration}</span
				>{/if}
			<span aria-hidden={transferStations.length ? undefined : 'true'} class="duration-arrow">
				{#if transferStations.length}
					<span class="min-w-0 px-0.5 text-center text-[10px] [overflow-wrap:anywhere]">
						<span class="sr-only">换乘站</span>{transferStations.join('、')}
					</span>
				{/if}
				<span aria-hidden="true" class="arrow-tip"></span>
			</span>
		</div>
		{@render stop(mode.arrival, arrival, arrivalAt, arrivalTerminal, nextDay)}
	</div>
{/snippet}

{#snippet quote(item: TransportItem)}
	{@const { price, purchase_url } = item}
	{@const purchaseUrl =
		purchase_url?.startsWith('https://') || purchase_url?.startsWith('http://')
			? purchase_url
			: undefined}
	{#if price != null || purchaseUrl}
		<div class="flex min-w-0 flex-col items-end gap-0.5 text-right">
			{#if price != null}
				<p class="text-sm leading-tight font-medium break-words text-primary tabular-nums">
					{formatFare(price)}
				</p>
			{/if}
			{#if purchaseUrl}
				<Button
					href={purchaseUrl}
					target="_blank"
					rel="noopener noreferrer"
					variant="link"
					size="sm"
					class="h-auto px-0 py-0.5 text-[11px] text-muted-foreground underline decoration-border underline-offset-2 hover:text-primary hover:decoration-primary"
					onclick={(event) => event.stopPropagation()}
				>
					点击购票
				</Button>
			{/if}
		</div>
	{/if}
{/snippet}

<section
	aria-label={`${mode.title} ${transport.departure_city} 到 ${transport.arrival_city}`}
	class="@container my-2 min-w-0"
>
	<Card.Root size="sm" class="gap-0 py-0">
		<Card.Header
			class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-border/70 bg-muted/20 px-3 pt-(--card-spacing) [--card-spacing:--spacing(3)] @lg:px-4"
		>
			<h3 class="flex min-w-0 items-center gap-2 text-sm font-semibold">
				<mode.Icon aria-hidden="true" class="size-4 shrink-0 text-primary" />
				<span>{transport.departure_city}</span>
				<ArrowRight aria-hidden="true" class="size-3.5 shrink-0 text-muted-foreground" />
				<span class="sr-only">到</span>
				<span>{transport.arrival_city}</span>
			</h3>
			<time
				datetime={transport.departure_date}
				class="shrink-0 text-[13px] font-medium text-muted-foreground tabular-nums"
			>
				{transport.departure_date}
			</time>
		</Card.Header>
		<Card.Content class="px-0">
			<ul role="list" class="divide-y divide-border/70">
				{#each transport.recommendations as item (item.item_id)}
					{@const { journeys } = item}
					{@const direct = journeys.length === 1 && journeys[0].segments.length === 1}
					{@const isTarget = interactive && targetItemId === item.item_id}
					{@const isLockedOut = Boolean(
						interactive && lockedItemId && lockedItemId !== item.item_id
					)}
					{@const label = itemLabel(item)}
					<li class={['transition-opacity', isLockedOut && 'opacity-70']}>
						{#snippet row()}
							<div
								class={[
									'grid min-w-0 flex-1 items-center gap-x-1.5 gap-y-2 @lg:grid-cols-[minmax(4rem,1fr)_minmax(0,4fr)_minmax(4rem,1fr)] @lg:gap-x-4',
									mode.columns
								]}
							>
								{#each journeys as journey, index (journey)}
									{@const { segments } = journey}
									{@const first = segments[0]}
									{@const last = segments[segments.length - 1]}
									{@const transferStations = segments.slice(1).map((segment, index) => {
										const previousStation = segments[index].arrival_station;
										return previousStation === segment.departure_station
											? previousStation
											: `${previousStation} / ${segment.departure_station}`;
									})}
									<div class="col-start-1 flex min-w-0 flex-col gap-0.5 wrap-anywhere">
										{#if journeys.length > 1}
											<p class="text-xs font-medium text-muted-foreground">第 {index + 1} 程</p>
										{/if}
										{#each segments as segment (segment)}
											{#if name === 'display_flights'}
												<div class="flex flex-col gap-0.5 text-xs leading-tight font-medium">
													{#if segment.carrier}
														<span>{segment.carrier}</span>
													{/if}
													<span class="whitespace-nowrap">{segment.number}</span>
												</div>
											{:else}
												<p class="text-xs leading-tight font-medium">{segment.number}</p>
											{/if}
										{/each}
										{#if name === 'display_trains' && direct && first.seat_class}
											<p class="text-[11px] text-muted-foreground">{first.seat_class}</p>
										{/if}
									</div>
									{@render schedule(
										first.departure_station,
										first.departure_at,
										last.arrival_station,
										last.arrival_at,
										first.departure_terminal,
										last.arrival_terminal,
										transferStations
									)}
								{/each}
								<div class="col-start-3 min-w-0" style:grid-row={`1 / span ${journeys.length}`}>
									{@render quote(item)}
								</div>
							</div>
						{/snippet}
						{#if interactive}
							<div
								role="button"
								tabindex={isLockedOut ? -1 : 0}
								aria-label={`选择 ${label}`}
								aria-pressed={isTarget}
								aria-disabled={isLockedOut || undefined}
								onclick={() => toggleItem(item.item_id)}
								onkeydown={(event) => {
									if (isLockedOut) return;
									if (event.key === 'Enter' || event.key === ' ') {
										event.preventDefault();
										toggleItem(item.item_id);
									}
								}}
								class={[
									'm-1 flex items-center rounded-lg border-[1.5px] px-2 py-1.5 transition-colors focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-ring @lg:mx-1.5 @lg:px-2.5',
									isTarget
										? targetSelected
											? 'border-solid border-primary/90'
											: 'border-dashed border-primary/90'
										: 'border-transparent',
									isLockedOut ? 'cursor-not-allowed' : 'cursor-pointer hover:bg-muted/35'
								]}
							>
								{@render row()}
							</div>
						{:else}
							<div class="flex items-center px-3 py-2 @lg:px-4">
								{@render row()}
							</div>
						{/if}
					</li>
				{/each}
			</ul>
		</Card.Content>
		{#if interactive}
			<RecommendationFooter
				selected={targetSelected}
				hasTarget={Boolean(targetItemId)}
				purchaseUrl={targetPurchaseUrl}
				{busy}
				{error}
				ontoggle={applySelection}
			/>
		{/if}
	</Card.Root>
</section>

<style>
	.duration-arrow {
		position: relative;
		display: flex;
		align-items: center;
		width: 100%;
		min-width: 0.75rem;
		min-height: 0.75rem;
	}

	.duration-arrow::before,
	.duration-arrow::after {
		flex: 1 0 0.3rem;
		content: '';
		border-top: 1px solid currentColor;
	}

	.arrow-tip {
		position: absolute;
		top: calc(50% - 0.5px);
		right: 0;
		width: 0.375rem;
		border-top: 1px solid currentColor;
		transform: rotate(35deg);
		transform-origin: right center;
	}
</style>
