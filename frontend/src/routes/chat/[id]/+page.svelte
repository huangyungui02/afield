<script lang="ts">
	import { Capacitor } from '@capacitor/core';
	import Chat from '#lib/chat/Chat.svelte';
	import ChatStack from './ChatStack.svelte';
	import type { PageProps } from './$types';
	let { data }: PageProps = $props();
</script>

{#key data.loaded.detail.summary.id}
	{#if Capacitor.getPlatform() === 'ios'}
		<ChatStack loaded={data.loaded} />
	{:else}
		<Chat loaded={data.loaded} />
	{/if}
{/key}
