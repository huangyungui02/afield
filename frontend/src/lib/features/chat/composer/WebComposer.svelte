<script lang="ts">
	import { ArrowUp, Square, LoaderCircle } from '@lucide/svelte';
	import { Button } from '#lib/components/ui/button/index.js';
	import { Textarea } from '#lib/components/ui/textarea/index.js';
	import { cn } from '#lib/utils.js';
	let {
		text = $bindable(''),
		form = $bindable(),
		busy,
		placeholder,
		nativeReady,
		nativeHeight,
		onsend,
		onstop
	}: {
		text: string;
		form: HTMLFormElement | undefined;
		busy: boolean;
		placeholder: string;
		nativeReady: boolean;
		nativeHeight: number;
		onsend: (text: string) => void;
		onstop?: () => void;
	} = $props();
	let canSend = $derived(Boolean(text.trim()));
	function submit(event: SubmitEvent) {
		event.preventDefault();
		onsend(text);
	}
</script>

<form
	bind:this={form}
	onsubmit={submit}
	class={cn(
		'liquid-glass pointer-events-auto mx-auto flex max-w-(--content-width) items-center gap-2 rounded-[2rem] p-2 pl-5 transition-[border-color,box-shadow] focus-within:border-ring',
		nativeReady && 'invisible'
	)}
	style:height={nativeReady && nativeHeight ? `${nativeHeight}px` : undefined}
>
	<Textarea
		aria-label="旅行需求"
		{placeholder}
		rows={1}
		bind:value={text}
		onkeydown={(event) => {
			if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
				event.preventDefault();
				event.currentTarget.form?.requestSubmit();
			}
		}}
		class="max-h-32 min-h-9 flex-1 resize-none border-0 bg-transparent py-2 leading-5 shadow-none focus-visible:border-transparent focus-visible:ring-0"
	/>
	{#if busy && onstop}
		<Button
			type="button"
			size="icon"
			class="size-9 shrink-0 self-end rounded-full"
			onclick={onstop}
			aria-label="停止"><Square class="size-3.5 fill-current" /></Button
		>
	{:else}
		<Button
			type="submit"
			size="icon"
			class="size-9 shrink-0 self-end rounded-full"
			disabled={!canSend || busy}
			aria-label="发送"
		>
			{#if busy}<LoaderCircle class="animate-spin" />{:else}<ArrowUp />{/if}
		</Button>
	{/if}
</form>
