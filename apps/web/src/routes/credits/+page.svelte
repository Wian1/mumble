<script lang="ts">
  import { resolve } from '$app/paths';
  import { onMount } from 'svelte';
  import { getLearner } from '$lib/app';
  import type { DeckFile } from '$lib/learner';

  let deck = $state.raw<Omit<DeckFile, 'items'> | null>(null);

  onMount(async () => {
    deck = (await getLearner()).deck;
  });
</script>

<svelte:head><title>Credits · Mumble</title></svelte:head>

<main>
  <h1>Credits</h1>
  {#if deck}
    <p>
      {deck.name}, version {deck.deck_version}. Every sentence, translation, word frequency and
      recording in this deck comes from these openly licensed sources:
    </p>
    <ul>
      {#each deck.credits ?? [] as c (c.what)}
        <li>
          <strong>{c.what}</strong>:
          {#if c.url}<a href={c.url} rel="external noopener" target="_blank">{c.source}</a
            >{:else}{c.source}{/if}, {c.license}.
        </li>
      {/each}
    </ul>
    <p class="note">
      Frequency ranks and bands derived from Lexique are shared under the same licence (CC BY-SA
      4.0).
    </p>
  {:else}
    <p>Loading…</p>
  {/if}
  <a href={resolve('/')}>Back</a>
</main>

<style>
  main {
    max-width: 40rem;
    margin: 0 auto;
    padding: 1.5rem 1rem;
    line-height: 1.5;
  }
  li {
    margin-bottom: 0.5rem;
  }
  .note {
    opacity: 0.75;
    font-size: 0.9rem;
  }
</style>
