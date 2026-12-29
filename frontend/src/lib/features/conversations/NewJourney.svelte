<script lang="ts">
	import { resolve } from '$app/paths';
	import { goto, invalidate } from '$app/navigation';
	import { api, type Conversation } from '#lib/api.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import Composer from '#lib/features/chat/composer/Composer.svelte';

	let { replaceOnCreate = false }: { replaceOnCreate?: boolean } = $props();

	const inspirations = [
		'想找个安静的地方放空两天。',
		'想一个人去山里走走。',
		'想和朋友去个陌生的小城，看看当地人怎么生活。'
	];
	let draft = $state('');
	let creating = $state(false);
	let error = $state('');

	function addInspiration(prompt: string) {
		const current = draft.trim();
		if (current.split('\n').includes(prompt)) return;
		draft = current ? `${current}\n${prompt}` : prompt;
	}

	async function create(text: string) {
		creating = true;
		error = '';
		try {
			const conversation = await api<Conversation>('/conversations', { method: 'POST' });
			await goto(resolve('/chat/[id]', { id: conversation.id }), {
				state: { prompt: text },
				replaceState: replaceOnCreate
			});
			await invalidate('app:conversations');
		} catch (cause) {
			error = String(cause);
		} finally {
			creating = false;
		}
	}
</script>

<div class="min-h-0 flex-1 overflow-y-auto overscroll-contain px-6 sm:px-8">
	<section
		data-navigation-content
		aria-labelledby="journey-heading"
		class="mx-auto grid min-h-full max-w-md grid-rows-[minmax(0,0.55fr)_auto_auto_minmax(0,1fr)_auto] pt-20 md:max-w-2xl md:grid-rows-[1fr_auto_auto_auto_1.35fr] md:py-8 md:text-center"
	>
		<div class="row-start-2 min-w-0">
			<h1
				id="journey-heading"
				class="font-serif text-[clamp(1.75rem,8vw,2.25rem)] leading-tight text-primary md:text-[clamp(1.75rem,7vw,2.5rem)]"
			>
				这次，想怎样出走？
			</h1>
			<p
				class="mt-3 text-sm leading-relaxed text-pretty text-muted-foreground sm:text-base md:text-wrap"
			>
				说说你为什么想出发，或这次想体验什么。
			</p>
		</div>

		<Composer
			bind:text={draft}
			placeholder="聊聊你的旅行想法…"
			busy={creating}
			onsend={create}
			class="sticky row-start-5 px-0 sm:px-0 md:static md:row-start-3 md:pt-7 md:pb-0"
		/>

		<div class="row-start-3 mt-5 min-w-0 md:row-start-4 md:mt-4">
			{#if error}<p role="alert" class="mb-3 text-sm text-destructive">{error}</p>{/if}
			<ul
				aria-label="旅行想法示例"
				class="flex max-w-full flex-col items-start gap-2 md:mx-auto md:w-fit md:flex-row md:flex-wrap md:justify-center"
			>
				{#each inspirations as prompt (prompt)}
					<li class="max-w-full min-w-0">
						<Button
							variant="ghost"
							class="h-auto min-h-11 max-w-full justify-start rounded-xl bg-accent/50 px-4 py-2 text-left text-sm leading-relaxed font-normal whitespace-normal text-primary hover:bg-accent md:justify-center md:px-3 md:text-center md:text-xs"
							disabled={creating}
							onclick={() => addInspiration(prompt)}
						>
							{prompt}
						</Button>
					</li>
				{/each}
			</ul>
		</div>
	</section>
</div>
