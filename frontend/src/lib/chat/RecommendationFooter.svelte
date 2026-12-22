<script lang="ts">
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Card from '#lib/components/ui/card/index.js';

	let {
		selected,
		hasTarget,
		busy = false,
		error,
		showDetail = false,
		detailHref,
		purchaseUrl,
		ontoggle
	}: {
		selected: boolean;
		hasTarget: boolean;
		busy?: boolean;
		error?: string;
		showDetail?: boolean;
		detailHref?: string;
		purchaseUrl?: string;
		ontoggle: (selected: boolean) => void;
	} = $props();
</script>

<Card.Footer
	class="flex-col items-stretch gap-1 border-t border-border/50 px-3 py-2 [--card-spacing:--spacing(2)] @lg:px-4"
>
	<div class="flex flex-wrap items-center justify-between gap-2">
		<div class="flex min-w-0 items-center">
			{#if selected}
				<span class="inline-flex min-w-0 flex-wrap items-center text-xs font-medium text-primary">
					<span>已加入行程</span>{#if purchaseUrl}<span>，</span><Button
							href={purchaseUrl}
							target="_blank"
							rel="noopener noreferrer"
							variant="link"
							size="sm"
							class="h-auto p-0 text-xs font-medium text-primary underline decoration-primary/50 underline-offset-2 hover:decoration-primary"
							>点击购买</Button
						>{/if}
				</span>
			{:else if hasTarget}
				{#if purchaseUrl}
					<Button
						href={purchaseUrl}
						target="_blank"
						rel="noopener noreferrer"
						variant="link"
						size="sm"
						class="h-auto p-0 text-xs text-muted-foreground underline decoration-border underline-offset-2 hover:text-primary hover:decoration-primary"
					>
						点击购买
					</Button>
				{/if}
			{:else}
				<span class="text-xs text-muted-foreground/65">轻点一项以操作</span>
			{/if}
		</div>
		<div class="flex items-center gap-1.5">
			{#if showDetail}
				{#if detailHref}
					<Button
						href={detailHref}
						variant="ghost"
						size="sm"
						class="h-7 rounded-full px-2.5 text-xs text-muted-foreground hover:bg-muted/50 hover:text-foreground"
					>
						查看详情
					</Button>
				{:else}
					<Button
						type="button"
						variant="ghost"
						size="sm"
						disabled
						class="h-7 rounded-full px-2.5 text-xs text-muted-foreground/65 disabled:opacity-100"
					>
						查看详情
					</Button>
				{/if}
			{/if}
			{#if selected}
				<Button
					type="button"
					variant="ghost"
					size="sm"
					disabled={busy}
					class="h-7 rounded-full px-2.5 text-xs text-muted-foreground hover:bg-muted/50 hover:text-foreground"
					onclick={() => ontoggle(false)}
				>
					取消加入
				</Button>
			{:else}
				<Button
					type="button"
					variant="ghost"
					size="sm"
					disabled={!hasTarget || busy}
					class="h-7 rounded-full bg-primary/12 px-3 text-xs font-medium text-primary hover:bg-primary/20 disabled:bg-transparent disabled:font-normal disabled:text-muted-foreground/65 disabled:opacity-100"
					onclick={() => ontoggle(true)}
				>
					加入行程
				</Button>
			{/if}
		</div>
	</div>
	{#if error}
		<p role="alert" class="text-right text-xs text-destructive">{error}</p>
	{/if}
</Card.Footer>
