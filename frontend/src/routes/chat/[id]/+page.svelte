<script lang="ts">
	import ChatStack from './ChatStack.svelte';
	import type { PageProps } from './$types';
	let { data }: PageProps = $props();
</script>

{#key data.loaded.detail.summary.id}
	<ChatStack loaded={data.loaded} />
{/key}
