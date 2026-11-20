<script lang="ts">
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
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
	const selected = $state<(number | undefined)[]>([]);
	let answer = $derived(
		questions
			.flatMap(({ prompt, answer_label, options }, i) => {
				const option = selected[i];
				if (option === undefined) return [];
				const label =
					answer_label?.trim() ||
					prompt
						.trim()
						.replace(/[？?]+$/, '')
						.trimEnd();
				return `${label}：${options[option]}`;
			})
			.join('\n')
	);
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
		{#each questions as question, i}
			<Field.Set class="min-w-0 gap-2" disabled={busy}>
				<Field.Legend variant="label" class="mb-2 max-w-full leading-7 font-semibold wrap-anywhere"
					>{question.prompt}</Field.Legend
				>
				<Field.Group class="flex-row flex-wrap gap-x-2 gap-y-1.5">
					{#each question.options as option, j}
						<label
							class="relative flex min-h-11 max-w-full cursor-pointer items-center rounded-full bg-secondary/55 px-3 py-2 text-sm leading-snug transition-colors not-has-disabled:hover:bg-accent/70 has-checked:bg-accent has-checked:text-primary has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring has-disabled:cursor-default forced-colors:outline"
						>
							<input
								type="radio"
								name={`${id}-${i}`}
								value={j}
								bind:group={selected[i]}
								onclick={() => {
									if (selected[i] === j) selected[i] = undefined;
								}}
								class="absolute inset-0 size-full cursor-[inherit] opacity-0"
							/>
							<span class="min-w-0 wrap-anywhere">{option}</span>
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
