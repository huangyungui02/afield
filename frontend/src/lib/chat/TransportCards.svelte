<script lang="ts" module>
	type Ticket = {
		recommended: boolean;
		price?: number | null;
		purchase_url?: string | null;
	};
	type Train = Ticket & {
		train_number: string;
		departure_station: string;
		arrival_station: string;
		departure_at: string;
		arrival_at: string;
		seat_class?: string | null;
	};
	type Flight = Ticket & {
		flight_number: string;
		airline: string;
		departure_airport: string;
		departure_terminal?: string | null;
		arrival_airport: string;
		arrival_terminal?: string | null;
		departure_at: string;
		arrival_at: string;
		cabin_class?: string | null;
	};
	export type TransportCards = {
		departure_city: string;
		arrival_city: string;
		departure_date: string;
		options: (Train | Flight)[];
	};
</script>

<script lang="ts">
	import { ArrowRight, Plane, TrainFront } from '@lucide/svelte';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Card from '#lib/components/ui/card/index.js';

	const modes = {
		display_trains: { title: '火车', Icon: TrainFront, departure: '出发', arrival: '到达' },
		display_flights: { title: '航班', Icon: Plane, departure: '起飞', arrival: '抵达' }
	};
	const rowLayout =
		'grid grid-cols-[minmax(3rem,1fr)_minmax(0,2.65fr)_minmax(3.25rem,0.8fr)] items-center gap-x-2 px-3 @lg:gap-x-4 @lg:px-4';
	const fareFormat = new Intl.NumberFormat('zh-CN', {
		style: 'currency',
		currency: 'CNY',
		minimumFractionDigits: 0,
		maximumFractionDigits: 2
	});

	let { name, transport }: { name: keyof typeof modes; transport: TransportCards } = $props();
	let mode = $derived(modes[name]);

	function beijingTimestamp(value: string) {
		return Date.parse(/(?:Z|[+-]\d{2}:\d{2})$/.test(value) ? value : `${value}+08:00`);
	}

	function formatDuration(departure: string, arrival: string) {
		const elapsed = beijingTimestamp(arrival) - beijingTimestamp(departure);
		if (!Number.isFinite(elapsed) || elapsed < 0) return '';
		const minutes = Math.round(elapsed / 60_000);
		const hours = Math.floor(minutes / 60);
		const remainder = minutes % 60;
		if (hours === 0) return `${remainder}m`;
		return remainder ? `${hours}h${remainder}m` : `${hours}h`;
	}
</script>

{#snippet stop(label: string, place: string, when: string, terminal?: string | null)}
	{@const [date, clock] = when.split('T')}
	<div class="flex min-w-0 flex-col items-center gap-0.5 text-center">
		<span class="sr-only">{label}</span>
		<time datetime={when} class="flex flex-wrap items-baseline justify-center gap-x-1 tabular-nums">
			<span class="text-sm leading-4 font-semibold">{clock.slice(0, 5)}</span>
			{#if date !== transport.departure_date}
				<span class="text-xs leading-tight text-muted-foreground">{date}</span>
			{/if}
		</time>
		<p class="text-xs leading-tight break-words text-muted-foreground">{place}</p>
		{#if terminal}<p class="text-xs text-muted-foreground">{terminal}</p>{/if}
	</div>
{/snippet}

<section
	aria-label={`${mode.title} ${transport.departure_city} 到 ${transport.arrival_city}`}
	class="@container my-2 min-w-0"
>
	<Card.Root size="sm" class="gap-0 py-0">
		<Card.Header
			class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-border/70 bg-muted/20 px-3 py-2 @lg:px-4"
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
				{#each transport.options.slice(0, 3) as option (option)}
					{@const duration = formatDuration(option.departure_at, option.arrival_at)}
					<li class={[rowLayout, 'py-2']}>
						<div class="flex min-w-0 flex-col gap-0.5">
							<div class="flex flex-wrap items-center gap-x-1 gap-y-0.5">
								<span class="min-w-0 leading-tight font-semibold break-words">
									{#if 'train_number' in option}
										{option.train_number}
									{:else}
										{option.airline} {option.flight_number}
									{/if}
								</span>
								{#if option.recommended}<span
										role="img"
										aria-label="推荐"
										class="text-xs leading-none">⭐</span
									>{/if}
							</div>
							{#if 'train_number' in option && option.seat_class}
								<p class="text-xs text-muted-foreground">{option.seat_class}</p>
							{:else if 'flight_number' in option && option.cabin_class}
								<p class="text-xs text-muted-foreground">{option.cabin_class}</p>
							{/if}
						</div>

						<div
							class="grid min-w-0 grid-cols-[minmax(0,1fr)_minmax(max-content,0.7fr)_minmax(0,1fr)] items-start gap-1 @lg:gap-2"
						>
							{#if 'train_number' in option}
								{@render stop(mode.departure, option.departure_station, option.departure_at)}
							{:else}
								{@render stop(
									mode.departure,
									option.departure_airport,
									option.departure_at,
									option.departure_terminal
								)}
							{/if}
							<div
								class="flex flex-col items-center gap-0.5 self-center text-[11px] leading-tight whitespace-nowrap text-muted-foreground tabular-nums"
							>
								{#if duration}<span><span class="sr-only">耗时</span>{duration}</span>{/if}
								<span aria-hidden="true" class="duration-arrow"></span>
							</div>
							{#if 'train_number' in option}
								{@render stop(mode.arrival, option.arrival_station, option.arrival_at)}
							{:else}
								{@render stop(
									mode.arrival,
									option.arrival_airport,
									option.arrival_at,
									option.arrival_terminal
								)}
							{/if}
						</div>

						{#if option.price != null || option.purchase_url}
							<div class="flex min-w-0 flex-col items-end text-right">
								{#if option.price != null}
									<p
										class="text-sm leading-tight font-medium break-words text-primary tabular-nums"
									>
										{fareFormat.format(option.price)}
									</p>
								{/if}
								{#if option.purchase_url}
									<Button
										href={option.purchase_url}
										target="_blank"
										rel="noopener noreferrer"
										variant="link"
										size="sm"
										class="px-0 text-xs underline"
									>
										点击购票
									</Button>
								{/if}
							</div>
						{/if}
					</li>
				{/each}
			</ul>
		</Card.Content>
	</Card.Root>
</section>

<style>
	.duration-arrow {
		position: relative;
		width: 100%;
		min-width: 0.75rem;
		height: 0.75rem;
	}

	.duration-arrow::before,
	.duration-arrow::after {
		position: absolute;
		top: 50%;
		content: '';
	}

	.duration-arrow::before {
		inset-inline: 0 1px;
		border-top: 1px solid currentColor;
	}

	.duration-arrow::after {
		right: 1px;
		width: 0.375rem;
		height: 0.375rem;
		border-top: 1px solid currentColor;
		border-right: 1px solid currentColor;
		transform: translateY(calc(-50% + 0.5px)) rotate(45deg);
	}
</style>
