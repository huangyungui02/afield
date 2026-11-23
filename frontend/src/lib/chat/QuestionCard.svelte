<script lang="ts">
	import { Check, Plus, X } from '@lucide/svelte';
	import { tick } from 'svelte';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
	import { Input } from '#lib/components/ui/input/index.js';
	import type { Question } from './questions.js';

	let {
		questions,
		busy,
		onanswer
	}: {
		questions: Question[];
		busy: boolean;
		onanswer: (text: string) => void;
	} = $props();

	const id = $props.id();
	const selected = $state<(number | string | undefined)[]>([]);
	const customOptions = $state<string[][]>([]);
	let editing = $state<number>();
	let draft = $state('');
	let input = $state<HTMLInputElement | null>(null);
	let addButton: HTMLElement;
	let optionsByQuestion = $derived(
		questions.map(({ options }, i) => [
			...(customOptions[i] ?? []).map((text) => ({ text, value: text })),
			...options.map((text, value) => ({ text, value }))
		])
	);
	let answer = $derived(
		questions
			.flatMap(({ prompt, answer_label }, i) => {
				const option = optionsByQuestion[i].find(({ value }) => value === selected[i]);
				if (option === undefined) return [];
				const label =
					answer_label?.trim() ||
					prompt
						.trim()
						.replace(/[？?]+$/, '')
						.trimEnd();
				return `${label}：${option.text}`;
			})
			.join('\n')
	);

	async function openEditor(i: number, button: HTMLElement) {
		if (editing !== i) draft = '';
		editing = i;
		addButton = button;
		await tick();
		input?.focus();
	}

	function closeEditor() {
		editing = undefined;
		draft = '';
		addButton.focus();
	}

	function saveOption(i: number) {
		const option = draft.trim();
		if (!option) return;
		const existing = optionsByQuestion[i].find(({ text }) => text === option);
		if (!existing) customOptions[i] = [option, ...(customOptions[i] ?? [])];
		selected[i] = existing?.value ?? option;
		closeEditor();
	}
</script>

<form
	aria-label="旅行问题"
	class="mt-3 min-w-0 border-t border-dashed border-primary/25 pt-5"
	onsubmit={(event) => {
		event.preventDefault();
		if (!busy && answer) onanswer(answer);
	}}
>
	<Field.Group class="gap-5">
		{#each questions as question, i (question)}
			<Field.Set class="min-w-0 gap-2" disabled={busy} aria-labelledby={`${id}-prompt-${i}`}>
				<Field.Legend variant="label" class="mb-2 max-w-full leading-7 font-semibold wrap-anywhere">
					<span id={`${id}-prompt-${i}`}>{question.prompt}</span>
					<Button
						type="button"
						variant="ghost"
						size="icon-xs"
						class="ml-0.5 size-7 rounded-full align-middle hover:bg-transparent"
						aria-label="添加选项"
						aria-expanded={editing === i}
						aria-controls={editing === i ? `${id}-editor-${i}` : undefined}
						disabled={busy}
						onclick={(event) => openEditor(i, event.currentTarget)}
					>
						<span
							class="inline-flex size-4.5 items-center justify-center rounded-full border border-primary/20 bg-accent/55 text-primary transition-colors group-hover/button:border-primary/40 group-hover/button:bg-accent"
						>
							<Plus aria-hidden="true" />
						</span>
					</Button>
				</Field.Legend>
				{#if editing === i}
					<Field.Field
						id={`${id}-editor-${i}`}
						orientation="horizontal"
						class="mb-1 max-w-sm gap-1.5"
					>
						<Input
							type="text"
							aria-label="输入回答"
							placeholder="输入回答"
							class="flex-1 rounded-full px-3"
							bind:ref={input}
							bind:value={draft}
							onkeydown={(event) => {
								if (event.isComposing) return;
								if (event.key === 'Enter') {
									event.preventDefault();
									saveOption(i);
								} else if (event.key === 'Escape') {
									event.preventDefault();
									closeEditor();
								}
							}}
						/>
						<Button
							size="icon-sm"
							class="rounded-full"
							aria-label="确认添加"
							disabled={!draft.trim()}
							onclick={() => saveOption(i)}
						>
							<Check aria-hidden="true" />
						</Button>
						<Button
							variant="ghost"
							size="icon-sm"
							class="rounded-full"
							aria-label="取消添加"
							onclick={closeEditor}
						>
							<X aria-hidden="true" />
						</Button>
					</Field.Field>
				{/if}
				<Field.Group class="flex-row flex-wrap gap-x-2 gap-y-1.5">
					{#each optionsByQuestion[i] as { text, value } (value)}
						<label
							class="relative flex min-h-11 max-w-full cursor-pointer items-center rounded-full bg-secondary/55 px-3 py-2 text-sm leading-snug transition-colors not-has-disabled:hover:bg-accent/70 has-checked:bg-accent has-checked:text-primary has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring has-disabled:cursor-default forced-colors:outline"
						>
							<input
								type="radio"
								name={`${id}-${i}`}
								{value}
								bind:group={selected[i]}
								onclick={() => {
									if (selected[i] === value) selected[i] = undefined;
								}}
								class="absolute inset-0 size-full cursor-[inherit] opacity-0"
							/>
							<span class="min-w-0 wrap-anywhere">{text}</span>
						</label>
					{/each}
				</Field.Group>
			</Field.Set>
		{/each}
		<Button type="submit" class="min-h-11 self-start rounded-full px-4" disabled={busy || !answer}>
			提交回答
		</Button>
	</Field.Group>
</form>
