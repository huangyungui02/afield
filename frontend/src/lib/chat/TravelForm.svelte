<script lang="ts">
	import * as Card from '#lib/components/ui/card/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
	import { Input } from '#lib/components/ui/input/index.js';
	import { Checkbox } from '#lib/components/ui/checkbox/index.js';
	import * as ToggleGroup from '#lib/components/ui/toggle-group/index.js';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import BusFront from '@lucide/svelte/icons/bus-front';
	import CarFront from '@lucide/svelte/icons/car-front';
	import Plane from '@lucide/svelte/icons/plane';
	import TrainFront from '@lucide/svelte/icons/train-front';
	import DateField from './DateField.svelte';

	const cities = [
		{ key: '出发城市', label: '出发地', placeholder: '从哪里出发' },
		{ key: '目的城市', label: '目的地', placeholder: '想去哪里' }
	];
	const transportModes = [
		{ label: '飞机', icon: Plane },
		{ label: '火车', icon: TrainFront },
		{ label: '自驾', icon: CarFront },
		{ label: '大巴', icon: BusFront }
	];
	const fieldInput =
		'h-11 border-0 bg-transparent px-0 shadow-none focus:ring-0 forced-colors:focus:outline-2';
	const numberInput =
		'[appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none';

	let { values = $bindable<Record<string, string>>({}) }: { values?: Record<string, string> } =
		$props();
	function departure(value: string) {
		values['出发日期'] = value;
		if (value && values['返回日期'] < value) values['返回日期'] = '';
	}
</script>

<Card.Root
	role="region"
	aria-label="旅行基本信息"
	class="gap-6 rounded-3xl bg-background bg-linear-to-br from-card/80 to-secondary/30 py-6 ring-border/80 [--card-spacing:--spacing(5)] sm:gap-8 sm:py-9 sm:[--card-spacing:--spacing(9)]"
>
	<Card.Header class="gap-2">
		<Card.Title
			role="heading"
			aria-level={2}
			class="font-serif text-3xl leading-tight text-primary sm:text-4xl"
			>这次，想去哪里？</Card.Title
		>
		<Card.Description class="text-sm leading-relaxed"
			>填下已知的安排，其余可以在对话里补充。</Card.Description
		>
	</Card.Header>
	<Card.Content>
		<Field.Group class="gap-5 sm:gap-6">
			<div
				class="grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-end gap-x-3 rounded-2xl bg-secondary/55 px-3.5 py-4 sm:gap-x-5 sm:px-5"
			>
				{#each cities as item (item.key)}
					{#if item.key === '目的城市'}
						<ArrowRight aria-hidden="true" class="mb-3.5 size-4 text-muted-foreground" />
					{/if}
					<Field.Field class="min-w-0 gap-0">
						<Field.Label for={item.key} class="text-xs text-muted-foreground"
							>{item.label}</Field.Label
						>
						<Input
							id={item.key}
							bind:value={values[item.key]}
							placeholder={item.placeholder}
							class={[
								fieldInput,
								'font-serif text-lg text-primary placeholder:text-muted-foreground md:text-xl'
							]}
						/>
					</Field.Field>
				{/each}
			</div>
			<div class="grid grid-cols-2 gap-4">
				<DateField label="出发日期" bind:value={() => values['出发日期'] ?? '', departure} />
				<DateField
					label="返回日期"
					bind:value={() => values['返回日期'] ?? '', (v) => (values['返回日期'] = v)}
					earliest={values['出发日期']}
				/>
			</div>
			<Field.Set>
				<Field.Legend
					variant="label"
					class="leading-snug text-muted-foreground data-[variant=label]:text-xs"
				>
					交通偏好
				</Field.Legend>
				<ToggleGroup.Root
					type="single"
					spacing={2}
					class="grid w-full grid-cols-4 gap-1.5 sm:gap-2.5"
					bind:value={() => values['交通偏好'] ?? '', (value) => (values['交通偏好'] = value)}
				>
					{#each transportModes as { label, icon: Icon } (label)}
						<ToggleGroup.Item
							value={label}
							class="h-11 min-w-0 gap-1 rounded-full bg-secondary/60 px-1 text-xs font-normal text-muted-foreground transition-none data-[state=on]:bg-primary data-[state=on]:text-primary-foreground data-[state=on]:hover:text-primary-foreground sm:gap-2 sm:text-sm"
						>
							<Icon aria-hidden="true" />
							{label}
						</ToggleGroup.Item>
					{/each}
				</ToggleGroup.Root>
			</Field.Set>
			<div class="grid grid-cols-2 gap-4 sm:gap-6">
				<div class="flex min-w-0 flex-col gap-1.5">
					<Field.Field class="gap-0">
						<Field.Label for="travelers" class="text-xs text-muted-foreground">同行人数</Field.Label
						>
						<Input
							id="travelers"
							aria-label="同行人数"
							type="number"
							class={[fieldInput, numberInput]}
							min="1"
							step="1"
							placeholder="几个人"
							bind:value={
								() => values['同行人数'] ?? '',
								(v) => (values['同行人数'] = v == null ? '' : String(v))
							}
						/>
					</Field.Field>
					<Field.Set>
						<Field.Legend class="sr-only">同行情况</Field.Legend>
						<div class="flex flex-wrap gap-x-2 gap-y-0.5 sm:gap-x-4">
							{#each ['老人', '小孩'] as label (label)}
								<label
									class="flex min-h-8 items-center gap-1.5 text-xs whitespace-nowrap text-muted-foreground"
									><Checkbox
										checked={values[`${label}同行`] === '有'}
										onCheckedChange={(checked) => (values[`${label}同行`] = checked ? '有' : '')}
									/>有{label}</label
								>
							{/each}
						</div>
					</Field.Set>
				</div>
				<div class="flex min-w-0 flex-col gap-1.5">
					<Field.Field class="gap-0">
						<Field.Label for="budget" class="text-xs text-muted-foreground">旅行预算</Field.Label>
						<Input
							id="budget"
							aria-label="预算"
							type="number"
							class={[fieldInput, numberInput]}
							min="0"
							placeholder={values['预算口径'] === '人均' ? '每人预算（元）' : '总预算（元）'}
							bind:value={
								() => values['预算金额'] ?? '',
								(v) => {
									values['预算金额'] = v == null ? '' : String(v);
									values['预算口径'] ||= '总共';
								}
							}
						/>
					</Field.Field>
					<label class="flex min-h-8 items-center gap-1.5 text-xs text-muted-foreground">
						<Checkbox
							checked={values['预算口径'] === '人均'}
							onCheckedChange={(checked) => (values['预算口径'] = checked ? '人均' : '总共')}
						/>人均预算
					</label>
				</div>
			</div>
		</Field.Group>
	</Card.Content>
</Card.Root>
