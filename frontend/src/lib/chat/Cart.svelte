<script lang="ts">
	import { MediaQuery } from 'svelte/reactivity';
	import { ShoppingBag } from '@lucide/svelte';
	import { buttonVariants } from '#lib/components/ui/button/index.js';
	import * as Sheet from '#lib/components/ui/sheet/index.js';

	const desktop = new MediaQuery('(min-width: 768px)');
</script>

<Sheet.Root>
	<Sheet.Trigger
		class={buttonVariants({
			variant: 'ghost',
			size: 'icon',
			class: 'liquid-glass absolute top-4 right-4 z-10 size-11 rounded-full'
		})}
		aria-label="打开购物车"
	>
		<ShoppingBag />
	</Sheet.Trigger>
	<Sheet.Content
		side={desktop.current ? 'right' : 'bottom'}
		class="max-h-[85dvh] rounded-t-2xl pb-[env(safe-area-inset-bottom)] md:max-h-none md:w-full md:rounded-none md:pt-[env(safe-area-inset-top)] md:data-[side=right]:max-w-xl"
	>
		<Sheet.Header class="pr-12">
			<Sheet.Title>购物车</Sheet.Title>
			<Sheet.Description>购物车暂无商品。</Sheet.Description>
		</Sheet.Header>
	</Sheet.Content>
</Sheet.Root>
