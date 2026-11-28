<script lang="ts">
	import { page } from '$app/state';
	import AuthForm from '#lib/auth/AuthForm.svelte';
</script>

<AuthForm mode="register" invite={page.url.searchParams.get('invite') ?? ''} />
