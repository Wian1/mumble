<script lang="ts">
  import { DEFAULTS } from '@mumble/core';
</script>

<svelte:head>
  <title>Mumble</title>
</svelte:head>

<main>
  <h1>Mumble</h1>
  <p>Scaffold is running. Nothing to review yet.</p>
  <p class="meta">New items per day (default): {DEFAULTS.NEW_PER_DAY}</p>
</main>

<style>
  main {
    max-width: 40rem;
    margin: 0 auto;
    padding: 2rem 1rem;
  }
  h1 {
    color: var(--accent);
  }
  .meta {
    opacity: 0.7;
    font-size: 0.9rem;
  }
</style>
